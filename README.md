# NetPulse — TCP + UDP 실시간 네트워크 모니터링

**Assignment No. 4 | Agentic AI 활용 프로젝트**

NetPulse는 한 애플리케이션의 백엔드에서 **TCP와 UDP를 동시에 사용하는** 실시간 네트워크 모니터링 데모입니다.

- **UDP (9102):** 가상 디바이스가 지연 시간, 패킷 손실률, 대역폭, CPU 측정값을 주기적으로 전송합니다.
- **TCP (9101):** 대시보드에서 에이전트의 측정 주기를 변경하는 명령을 전송하고, 에이전트의 ACK를 확인합니다.
- **HTTP (8080):** 브라우저 대시보드가 백엔드 API에서 측정값과 프로토콜 카운터를 가져옵니다.

이 프로젝트의 핵심 시연은 “UDP로 실시간 데이터를 수집하는 동안 TCP로 원격 설정을 변경하고 ACK까지 확인하는 것”입니다.

## 화면 미리보기

대시보드에는 실시간 KPI, 지연 시간 추이, 자동 진단, TCP/UDP 상태, TCP 원격 제어가 표시됩니다.

## 1. 실행 환경

- Python 3.10 이상 권장
- 로컬 PC에서 실행 가능
- 별도 데이터베이스나 API 키 불필요

## 2. 설치 및 실행

프로젝트 폴더에서 아래 명령을 실행합니다.

```bash
# 가상 환경 생성(선택)
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# 의존성 설치
pip install -r requirements.txt
```

### 터미널 1 — 백엔드 실행

```bash
python -m uvicorn server.app:app --host 127.0.0.1 --port 8080
```

실행 로그에서 다음 두 줄을 확인합니다.

```text
[NetPulse] TCP control listening on 0.0.0.0:9101
[NetPulse] UDP telemetry listening on 0.0.0.0:9102
```

### 터미널 2 — 가상 에이전트 실행

```bash
python -m agent.simulator --host 127.0.0.1
```

기본 에이전트 ID는 `sim-agent-01`이며 UDP 데이터그램을 약 1초마다 보내고 TCP 제어 연결을 유지합니다. 기본 3% 확률로 UDP 패킷을 보내지 않는 데모 손실도 포함되어 있습니다.

### 브라우저

`http://127.0.0.1:8080` 을 엽니다. (기본 설정은 로컬 PC에서만 접속 가능하도록 되어 있습니다.)

## 3. 필수 시연 시나리오 (2~3분)

1. 백엔드와 가상 에이전트를 실행합니다.
2. 대시보드에서 지연 시간, 패킷 손실률, 대역폭, CPU 값이 갱신되는 것을 보여줍니다. 이는 **UDP 9102**로 들어온 데이터입니다.
3. 프로토콜 상태에서 TCP 연결됨, UDP 수신 데이터그램 수가 증가하는 것을 보여줍니다.
4. 에이전트 제어에서 측정 간격을 `0.5초`로 선택하고 **TCP 명령 전송**을 누릅니다.
5. `ACK 수신 완료`가 나타나고, 에이전트 터미널에도 TCP 명령 적용 로그가 표시되는 것을 보여줍니다.
6. 에이전트 측정 주기가 빨라져 UDP 수신 데이터그램 증가 속도도 빨라지는 것을 확인합니다.

## 4. UDP 손실 데모

에이전트를 중지한 후 다음과 같이 실행하면 손실 가능성을 높일 수 있습니다.

```bash
python -m agent.simulator --host 127.0.0.1 --drop-rate 0.15
```

전송 시퀀스 번호는 계속 증가하지만 일부 데이터그램은 전송하지 않습니다. 서버는 수신된 시퀀스 사이의 간격을 이용해 누락 개수를 추정합니다. UDP는 자체적으로 재전송이나 순서 보장을 하지 않으므로 이 값은 **sequence 기반 추정치**입니다.

## 5. 테스트

프로젝트 루트에서 실행합니다.

```bash
python -m unittest discover -s tests -v
```

## 6. 네트워크 포트 요약

| 포트 | 프로토콜 | 역할 |
|---|---|---|
| 8080 | HTTP | 대시보드 및 JSON API |
| 9101 | TCP | 에이전트 등록, 설정 변경 명령, ACK |
| 9102 | UDP | 주기적 실시간 측정 데이터그램 |

포트가 이미 사용 중이면 환경 변수 `NETPULSE_TCP_PORT`, `NETPULSE_UDP_PORT`로 서버 포트를 변경할 수 있습니다. 이 경우 에이전트 실행 시에도 `--tcp-port`, `--udp-port` 값을 동일하게 맞춰야 합니다. HTTP 포트는 uvicorn의 `--port`로 변경합니다.

## 7. 프로젝트 구조

```text
netpulse/
├── server/
│   ├── app.py              # HTTP API + TCP 서버 + UDP 수신기
│   └── diagnostics.py      # 설명 가능한 규칙 기반 진단
├── agent/
│   └── simulator.py        # UDP 텔레메트리 + TCP 명령 처리 에이전트
├── web/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tests/
│   └── test_diagnostics.py
├── docs/
│   ├── architecture.md
│   └── agentic_ai_worklog.md
└── requirements.txt
```

## 8. Agentic AI 개발 활용

개발 과정에서 Agentic AI를 요구사항 분석, TCP/UDP 아키텍처 설계, 코드 구현, 테스트 설계, 디버깅, 문서화에 활용했습니다. 사용 사례와 프롬프트 예시는 [`docs/agentic_ai_worklog.md`](docs/agentic_ai_worklog.md)에, 통신 흐름은 [`docs/architecture.md`](docs/architecture.md)에 정리했습니다.

현재 런타임 진단은 규칙 기반이며 LLM API를 호출하지 않습니다. 따라서 발표에서는 **AI를 개발 과정에서 활용한 부분**과 **앱 안에서 실행되는 규칙 기반 진단 기능**을 구분해 설명합니다.

## 9. 한계 및 다음 개선 방향

- 현재 측정값은 실제 네트워크 장비의 계측값이 아닌 시뮬레이터 데이터입니다.
- 실제 배포용 인증, TLS, 사용자 권한, 데이터베이스, 다중 사용자 관리 기능은 포함하지 않았습니다.
- 다음 버전에서는 실제 호스트의 ping/시스템 지표 수집, 장치 인증, 장기 데이터 저장, LLM 도구 호출 기반 진단 에이전트를 추가할 수 있습니다.

## 발표 핵심 문장

“NetPulse는 UDP로 실시간 텔레메트리를 수집하는 동시에 TCP로 원격 제어 명령을 안정적으로 전달하고 ACK를 확인합니다. 하나의 백엔드에서 두 전송 프로토콜의 목적과 동작 차이를 실제로 시연할 수 있습니다.”
