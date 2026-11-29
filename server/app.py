from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .diagnostics import analyze_metrics

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
HOST = os.getenv("NETPULSE_BIND_HOST", "127.0.0.1")
TCP_PORT = int(os.getenv("NETPULSE_TCP_PORT", "9101"))
UDP_PORT = int(os.getenv("NETPULSE_UDP_PORT", "9102"))


class CommandRequest(BaseModel):
    device_id: str = Field(default="sim-agent-01", min_length=1, max_length=80)
    action: str = Field(default="set_interval")
    value: float = Field(default=1.0, ge=0.25, le=5.0)


class NetPulseState:
    def __init__(self) -> None:
        self.history: deque[dict[str, Any]] = deque(maxlen=180)
        self.latest: dict[str, dict[str, Any]] = {}
        self.tcp_writers: dict[str, asyncio.StreamWriter] = {}
        self.tcp_locks: dict[str, asyncio.Lock] = {}
        self.pending_acks: dict[str, asyncio.Future] = {}
        self.last_seq: dict[str, int] = {}
        self.stats: dict[str, int] = {
            "udp_datagrams_received": 0,
            "udp_bytes_received": 0,
            "udp_malformed": 0,
            "udp_estimated_lost": 0,
            "tcp_sessions_total": 0,
            "tcp_commands_sent": 0,
            "tcp_commands_acked": 0,
            "tcp_command_timeouts": 0,
            "tcp_bytes_received": 0,
        }
        self.started_at = time.time()
        self.tcp_server: asyncio.AbstractServer | None = None
        self.udp_transport: asyncio.DatagramTransport | None = None

    @property
    def connected_devices(self) -> list[str]:
        return list(self.tcp_writers.keys())

    def process_udp(self, data: bytes, addr: tuple[str, int]) -> None:
        self.stats["udp_bytes_received"] += len(data)
        try:
            payload = json.loads(data.decode("utf-8"))
            if payload.get("type") != "telemetry":
                raise ValueError("unexpected packet type")
            device_id = str(payload["device_id"])
            seq = int(payload["seq"])
            values = {
                "latency_ms": float(payload["latency_ms"]),
                "packet_loss_pct": float(payload["packet_loss_pct"]),
                "bandwidth_mbps": float(payload["bandwidth_mbps"]),
                "cpu_pct": float(payload["cpu_pct"]),
            }
            if not device_id or len(device_id) > 80:
                raise ValueError("invalid device_id")
            if seq < 0 or any(value < 0 for value in values.values()):
                raise ValueError("negative metric or sequence")
            if values["packet_loss_pct"] > 100 or values["cpu_pct"] > 100:
                raise ValueError("percentage out of range")
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            self.stats["udp_malformed"] += 1
            return

        previous = self.last_seq.get(device_id)
        if previous is not None and seq > previous + 1:
            self.stats["udp_estimated_lost"] += seq - previous - 1
        # A repeated/out-of-order datagram is counted but does not move the high-water mark.
        if previous is None or seq > previous:
            self.last_seq[device_id] = seq

        self.stats["udp_datagrams_received"] += 1
        item = {
            "device_id": device_id,
            "seq": seq,
            "timestamp": float(payload.get("timestamp", time.time())),
            "received_at": time.time(),
            "source": f"{addr[0]}:{addr[1]}",
            **values,
        }
        self.latest[device_id] = item
        self.history.append(item)

    async def handle_tcp(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        device_id: str | None = None
        self.stats["tcp_sessions_total"] += 1
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                self.stats["tcp_bytes_received"] += len(line)
                if len(line) > 65536:
                    break
                try:
                    message = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    await self._write_tcp(writer, {"type": "error", "message": "invalid JSON line"})
                    continue

                msg_type = message.get("type")
                if msg_type == "hello":
                    candidate = str(message.get("device_id", ""))
                    if not candidate or len(candidate) > 80:
                        await self._write_tcp(writer, {"type": "error", "message": "invalid device_id"})
                        break
                    device_id = candidate
                    old_writer = self.tcp_writers.get(device_id)
                    if old_writer and old_writer is not writer:
                        old_writer.close()
                    self.tcp_writers[device_id] = writer
                    self.tcp_locks.setdefault(device_id, asyncio.Lock())
                    await self._write_tcp(writer, {
                        "type": "welcome",
                        "device_id": device_id,
                        "message": "TCP control channel connected",
                    })
                elif msg_type == "ack":
                    command_id = str(message.get("command_id", ""))
                    future = self.pending_acks.pop(command_id, None)
                    if future and not future.done():
                        self.stats["tcp_commands_acked"] += 1
                        future.set_result(message)
                elif msg_type == "status":
                    # Reserved for future reliable status/control messages.
                    await self._write_tcp(writer, {"type": "status_ack", "received": True})
                else:
                    await self._write_tcp(writer, {"type": "error", "message": "unsupported message type"})
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            if device_id and self.tcp_writers.get(device_id) is writer:
                self.tcp_writers.pop(device_id, None)
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass

    async def _write_tcp(self, writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
        writer.write((json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8"))
        await writer.drain()

    async def send_command(self, device_id: str, action: str, value: float) -> dict[str, Any]:
        writer = self.tcp_writers.get(device_id)
        if not writer or writer.is_closing():
            raise RuntimeError(f"{device_id} is not connected over TCP")
        command_id = str(uuid.uuid4())
        future = asyncio.get_running_loop().create_future()
        self.pending_acks[command_id] = future
        lock = self.tcp_locks.setdefault(device_id, asyncio.Lock())
        try:
            async with lock:
                await self._write_tcp(writer, {
                    "type": "command",
                    "command_id": command_id,
                    "action": action,
                    "value": value,
                    "issued_at": time.time(),
                })
            self.stats["tcp_commands_sent"] += 1
            result = await asyncio.wait_for(future, timeout=5.0)
            return result
        except asyncio.TimeoutError as exc:
            self.stats["tcp_command_timeouts"] += 1
            raise RuntimeError("TCP 명령 응답 시간 초과(5초)") from exc
        finally:
            self.pending_acks.pop(command_id, None)

    def status(self) -> dict[str, Any]:
        latest = max(self.latest.values(), key=lambda x: x["received_at"], default=None)
        seq_total = self.stats["udp_datagrams_received"] + self.stats["udp_estimated_lost"]
        estimated_loss_rate = (
            100.0 * self.stats["udp_estimated_lost"] / seq_total if seq_total else 0.0
        )
        return {
            "name": "NetPulse",
            "uptime_seconds": round(time.time() - self.started_at, 1),
            "protocols": {
                "tcp": {
                    "port": TCP_PORT,
                    "connected_devices": self.connected_devices,
                    "connected_count": len(self.tcp_writers),
                    "sessions_total": self.stats["tcp_sessions_total"],
                    "commands_sent": self.stats["tcp_commands_sent"],
                    "commands_acked": self.stats["tcp_commands_acked"],
                    "command_timeouts": self.stats["tcp_command_timeouts"],
                    "bytes_received": self.stats["tcp_bytes_received"],
                },
                "udp": {
                    "port": UDP_PORT,
                    "datagrams_received": self.stats["udp_datagrams_received"],
                    "bytes_received": self.stats["udp_bytes_received"],
                    "malformed": self.stats["udp_malformed"],
                    "estimated_lost": self.stats["udp_estimated_lost"],
                    "estimated_loss_rate_pct": round(estimated_loss_rate, 2),
                },
            },
            "latest": latest,
            "history": list(self.history),
            "devices": list(self.latest.values()),
        }


state = NetPulseState()


class UdpTelemetryProtocol(asyncio.DatagramProtocol):
    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        state.process_udp(data, addr)


@asynccontextmanager
async def lifespan(_: FastAPI):
    state.tcp_server = await asyncio.start_server(state.handle_tcp, HOST, TCP_PORT, limit=65536)
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        UdpTelemetryProtocol,
        local_addr=(HOST, UDP_PORT),
    )
    state.udp_transport = transport
    print(f"[NetPulse] TCP control listening on {HOST}:{TCP_PORT}")
    print(f"[NetPulse] UDP telemetry listening on {HOST}:{UDP_PORT}")
    try:
        yield
    finally:
        state.tcp_server.close()
        await state.tcp_server.wait_closed()
        state.udp_transport.close()
        for writer in list(state.tcp_writers.values()):
            writer.close()


app = FastAPI(title="NetPulse", description="TCP + UDP 실시간 네트워크 모니터링", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/status")
async def get_status() -> dict[str, Any]:
    return state.status()


@app.get("/api/diagnostics")
async def get_diagnostics() -> dict[str, Any]:
    current = state.status()
    latest = current["latest"]
    loss_rate = current["protocols"]["udp"]["estimated_loss_rate_pct"]
    return {"findings": analyze_metrics(latest, loss_rate), "generated_at": time.time()}


@app.post("/api/commands")
async def post_command(request: CommandRequest) -> dict[str, Any]:
    if request.action != "set_interval":
        raise HTTPException(status_code=400, detail="지원하지 않는 명령입니다.")
    try:
        ack = await state.send_command(request.device_id, request.action, request.value)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": bool(ack.get("status") == "ok"), "ack": ack, "protocol": "TCP"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "NetPulse"}
