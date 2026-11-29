"""Simulated device: UDP telemetry stream + persistent TCP control connection."""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import socket
import time
from dataclasses import dataclass


@dataclass
class AgentConfig:
    interval: float = 1.0


async def tcp_control(host: str, port: int, device_id: str, config: AgentConfig) -> None:
    while True:
        try:
            print(f"[agent] TCP {host}:{port} 연결 시도...")
            reader, writer = await asyncio.open_connection(host, port)
            writer.write((json.dumps({"type": "hello", "device_id": device_id}) + "\n").encode())
            await writer.drain()
            print("[agent] TCP 제어 채널 연결 완료")
            while True:
                line = await reader.readline()
                if not line:
                    raise ConnectionError("TCP 서버 연결 종료")
                message = json.loads(line.decode())
                if message.get("type") == "welcome":
                    print(f"[agent] 서버 응답: {message.get('message')}")
                elif message.get("type") == "command":
                    action = message.get("action")
                    status, detail = "ok", "명령 적용 완료"
                    if action == "set_interval":
                        new_interval = float(message.get("value", config.interval))
                        if 0.25 <= new_interval <= 5.0:
                            config.interval = new_interval
                            detail = f"UDP 전송 간격을 {new_interval:.2f}초로 변경"
                        else:
                            status, detail = "error", "허용 범위는 0.25~5.0초입니다."
                    else:
                        status, detail = "error", "알 수 없는 명령입니다."
                    ack = {
                        "type": "ack",
                        "command_id": message.get("command_id"),
                        "status": status,
                        "message": detail,
                        "applied_at": time.time(),
                    }
                    writer.write((json.dumps(ack) + "\n").encode())
                    await writer.drain()
                    print(f"[agent] TCP 명령 처리: {detail}")
        except (OSError, ConnectionError, asyncio.IncompleteReadError, json.JSONDecodeError) as exc:
            print(f"[agent] TCP 연결 재시도 예정: {exc}")
            await asyncio.sleep(2)
        finally:
            if "writer" in locals():
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass
                del writer


async def udp_telemetry(
    host: str,
    port: int,
    device_id: str,
    config: AgentConfig,
    drop_rate: float,
) -> None:
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    seq = 0
    started = time.monotonic()
    print(f"[agent] UDP telemetry 전송 대상 {host}:{port} (drop-rate={drop_rate:.0%})")
    try:
        while True:
            elapsed = time.monotonic() - started
            # Every 25 seconds, create a short latency/loss spike for the demo.
            incident = int(elapsed) % 25 in range(12, 17)
            latency = random.uniform(220, 340) if incident else random.uniform(12, 55)
            loss = random.uniform(4, 8) if incident else random.uniform(0, 0.8)
            packet = {
                "type": "telemetry",
                "device_id": device_id,
                "seq": seq,
                "timestamp": time.time(),
                "latency_ms": round(latency, 2),
                "packet_loss_pct": round(loss, 2),
                "bandwidth_mbps": round(random.uniform(35, 180), 2),
                "cpu_pct": round(random.uniform(25, 96) if incident else random.uniform(8, 58), 2),
            }
            encoded = json.dumps(packet, separators=(",", ":")).encode()
            if random.random() >= drop_rate:
                await loop.sock_sendto(sock, encoded, (host, port))
            else:
                print(f"[agent] UDP 패킷 {seq} 데모 손실 시뮬레이션")
            seq += 1
            await asyncio.sleep(config.interval)
    finally:
        sock.close()


async def main() -> None:
    parser = argparse.ArgumentParser(description="NetPulse 가상 네트워크 에이전트")
    parser.add_argument("--host", default="127.0.0.1", help="NetPulse 서버 주소")
    parser.add_argument("--tcp-port", type=int, default=9101)
    parser.add_argument("--udp-port", type=int, default=9102)
    parser.add_argument("--device-id", default="sim-agent-01")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--drop-rate", type=float, default=0.03, help="UDP 패킷 손실 시뮬레이션 비율(0~1)")
    args = parser.parse_args()
    if not 0 <= args.drop_rate <= 1:
        parser.error("--drop-rate는 0~1 사이여야 합니다.")
    config = AgentConfig(interval=max(0.25, min(5.0, args.interval)))
    await asyncio.gather(
        tcp_control(args.host, args.tcp_port, args.device_id, config),
        udp_telemetry(args.host, args.udp_port, args.device_id, config, args.drop_rate),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[agent] 종료")
