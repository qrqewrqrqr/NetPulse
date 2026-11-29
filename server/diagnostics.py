"""Small, transparent rule-based diagnostics used by the NetPulse dashboard.

The diagnostic rules are intentionally explainable. The assignment's Agentic AI
requirement is addressed in docs/agentic_ai_worklog.md: AI is used as a
planning, implementation, review, and testing partner during development.
"""
from __future__ import annotations

from typing import Any


def analyze_metrics(metrics: dict[str, Any] | None, udp_loss_rate: float = 0.0) -> list[dict[str, str]]:
    """Return actionable findings for the most recent device measurements."""
    if not metrics:
        return [{
            "level": "info",
            "title": "데이터 대기 중",
            "message": "시뮬레이터가 UDP 측정값을 보내면 분석을 시작합니다.",
            "action": "가상 에이전트를 실행하고 UDP 포트 연결을 확인하세요.",
        }]

    findings: list[dict[str, str]] = []
    latency = float(metrics.get("latency_ms", 0))
    loss = float(metrics.get("packet_loss_pct", 0))
    cpu = float(metrics.get("cpu_pct", 0))

    if latency >= 200:
        findings.append({
            "level": "critical" if latency >= 400 else "warning",
            "title": "지연 시간 높음",
            "message": f"측정 지연 시간이 {latency:.1f}ms입니다.",
            "action": "라우팅 경로, 무선 신호, 서버 부하를 확인하세요.",
        })
    if loss >= 3 or udp_loss_rate >= 3:
        findings.append({
            "level": "warning",
            "title": "패킷 손실 감지",
            "message": f"측정 손실률 {loss:.1f}%, UDP 시퀀스 기반 추정 손실률 {udp_loss_rate:.1f}%입니다.",
            "action": "네트워크 혼잡 및 UDP 수신 구간을 확인하세요. UDP는 재전송을 보장하지 않습니다.",
        })
    if cpu >= 85:
        findings.append({
            "level": "warning",
            "title": "에이전트 CPU 사용량 높음",
            "message": f"에이전트 CPU 사용률이 {cpu:.1f}%입니다.",
            "action": "에이전트 프로세스와 호스트의 자원 사용량을 확인하세요.",
        })
    if not findings:
        findings.append({
            "level": "ok",
            "title": "네트워크 상태 양호",
            "message": "현재 측정값에서 설정된 임계치를 초과한 항목이 없습니다.",
            "action": "모니터링을 계속 진행하세요.",
        })
    return findings
