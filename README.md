# Blackboard Position & Call Alert Bot

[Blackboard](https://app.blackboard.fi) 트레이더의 실시간 포지션 변동과 신규 콜을 감지하는 텔레그램 알림 봇입니다.

<p align="left">
  <img src="docs/alert-sample.png" width="360" alt="텔레그램 알림 예시" />
</p>

[Blackboard](https://app.blackboard.fi) 트레이더의 실시간 포지션 변동(신규 진입·추가 진입·종료)과 신규 콜(Theses)을 1분 주기로 감지해 개인 텔레그램으로 전송하는 24시간 자동 알림 봇입니다.

## 프로젝트 배경

Blackboard 기본 알림은 *"브라우저 탭이 열려 있는 동안"*에만 동작해 모바일 환경이나 부재중에 실시간 대응이 어렵다는 한계가 있었습니다. 이를 해결하기 위해 크롬 DevTools로 공개 API 엔드포인트를 분석하고, 별도 인증 없이 24시간 안정적으로 동작하는 Python 기반 폴링 봇을 구축했습니다.

## 주요 기능 (v1.0)

- **실시간 포지션 변동 감지 (1분 주기)**
  - **신규 진입:** 종목, 방향(롱/숏), 레버리지, 진입가, 포지션 규모 알림
  - **추가 진입 추정:** 단순 시세 변동 오탐을 줄이기 위해 진입 평단가(`entryPrice`) 변동과 규모(`notionalUsd`) 증가를 동시 판별
  - **포지션 종료 보강:** 종료 감지 시 `/closed-positions` API를 교차 조회해 종료가, 실현 손익(`pnlUsd`), 수익률(`roiPct`), 종료 사유(`closeReason`) 함께 전송
- **신규 콜(관점 글) 감지:** `/theses` 엔드포인트를 추적해 신규 등록된 트레이더 관점 알림 발송
- **거래소 일시 장애 방어:** API 응답의 `venues.*.status`가 `ok`가 아닐 때 포지션 종료 알림을 보류해 가짜 종료·재진입 오탐 방지
- **24시간 클라우드 배포:** `Procfile` 기반 Railway 백그라운드 워커 연동

## 기술 스택

- **Language:** Python 3.13
- **Libraries:** `requests`, `python-dotenv`
- **Infra / Tools:** GitHub, Railway (Worker), Telegram Bot API

## 프로젝트 구조

```text
blackboard-alert-bot/
├── .env.example          # 환경변수 설정 템플릿
├── .gitignore            # 민감정보(.env) 및 가상환경(.venv) 제외
├── Procfile              # Railway 워커 실행 설정 (python -u src/main.py)
├── README.md
├── requirements.txt      # 의존성 패키지 목록
└── src/
    ├── notifier.py       # 텔레그램 메시지 발송 전담 (채널 확장 대비 분리)
    ├── blackboard.py     # Blackboard 공개 API 호출 및 JSON 파싱
    └── main.py           # 폴링 루프 및 상태 비교(Diff) 메인 로직
```

## 트러블슈팅 및 설계 포인트

1. **HTTP 304 캐시 응답 회피:** DevTools cURL에 포함되는 `if-none-match` 헤더를 제거해 매 폴링 주기마다 최신 JSON 응답을 수신하도록 구성했습니다.
2. **실데이터 검증 기반 파싱 보완:** 실제 포지션 보유 계정의 `/positions` 응답을 검증해 `size` 필드가 없음을 확인하고, 소수점 단가 종목까지 대응할 수 있도록 평단가 상대 변동률 기반으로 추가 진입 로직을 보정했습니다.
3. **모듈 단위 책임 분리:** API 조회(`blackboard.py`), 알림 발송(`notifier.py`), 상태 비교 루프(`main.py`)를 분리해 추후 다중 트레이더 추적이나 Slack/Discord 채널 확장이 쉽도록 설계했습니다.

## 실행 방법 (Local)

```bash
# 1. 저장소 클론 및 이동
git clone [https://github.com/](https://github.com/)TaeMuJin97/blackboard-alert-bot.git
cd blackboard-alert-bot

# 2. 가상환경 생성 및 활성화 (Git Bash 기준)
python -m venv .venv
source .venv/Scripts/activate

# 3. 패키지 설치
pip install -r requirements.txt

# 4. 환경변수 설정
cp .env.example .env
# .env 파일을 열어 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, BLACKBOARD_PROFILE_ID 입력

# 5. 실행
python src/main.py
```

## 로드맵

### v1.0 (완료)
- [x] Blackboard 공개 API 분석 및 파싱 모듈 구현
- [x] 포지션(신규·추가·종료) 및 콜(Theses) 텔레그램 알림 구현
- [x] 실데이터 응답 검증 및 거래소 장애 오탐 방어 적용
- [x] Railway 백그라운드 워커 24시간 배포

### v2.0 (예정)
- [ ] 코드 안정성 고도화 (`requests.Session`, 연속 에러 자가 알림, 종료 조회 재시도, 상태 영속화)
- [ ] 다중 트레이더 동시 추적 및 동일 종목·방향 합의 시그널 알림
- [ ] 텔레그램 양방향 명령어(`/status`, `/traders` 등) 구현
- [ ] 알림 채널 확장 (Slack / Discord Webhook)