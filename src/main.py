import os
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from blackboard import BlackboardClient, to_float
from notifier import TelegramNotifier
from storage import StateStore

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
PROFILE_ID = os.getenv("BLACKBOARD_PROFILE_ID", "")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))
MAX_CONSECUTIVE_ERRORS = int(os.getenv("MAX_CONSECUTIVE_ERRORS", "5"))

KST = timezone(timedelta(hours=9))


def now_kst() -> str:
    return datetime.now(KST).strftime("%y. %m. %d. %H:%M")


def is_position_added(old: dict, curr: dict) -> bool:
    """단순 시세 변동이 아닌 실제 추가 진입 여부 판별 (진입 평단가 변동 + 규모 증가)"""
    if old["entry"] <= 0 or old["notional"] <= 0:
        return False
    entry_changed = abs(curr["entry"] - old["entry"]) / old["entry"] > 1e-5
    notional_increased = curr["notional"] > old["notional"] * 1.02
    return entry_changed and notional_increased


def main():
    if not BOT_TOKEN or not CHAT_ID or not PROFILE_ID:
        raise ValueError(".env 파일의 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, BLACKBOARD_PROFILE_ID를 확인하세요.")

    client = BlackboardClient(PROFILE_ID)
    notifier = TelegramNotifier(BOT_TOKEN, CHAT_ID)
    store = StateStore()

    # 저장된 상태가 있으면 복구, 없으면 초기 스냅샷 생성
    loaded = store.load()
    if loaded is not None:
        prev_positions, seen_theses = loaded
        init_mode = "저장된 상태 복구"
    else:
        prev_positions, _ = client.get_open_positions()
        seen_theses = {t["id"] for t in client.get_theses() if t.get("id")}
        store.save(prev_positions, seen_theses)
        init_mode = "신규 스냅샷 생성"

    start_msg = (
        f"✅ buylowchallenge 개인 알림 봇 시작 ({init_mode})\n"
        f"• 추적 중인 포지션: {len(prev_positions)}개\n"
        f"• 추적 중인 기존 콜: {len(seen_theses)}건\n"
        f"• 확인 주기: {POLL_INTERVAL}초 ({now_kst()})"
    )
    print(start_msg)
    notifier.send(start_msg)

    consecutive_errors = 0
    error_alert_sent = False

    while True:
        time.sleep(POLL_INTERVAL)
        ts = now_kst()

        try:
            # 1. 포지션 변동 체크
            curr_positions, venue_statuses = client.get_open_positions()

            # (1) 신규 진입 & 추가 진입
            for key, p in curr_positions.items():
                if key not in prev_positions:
                    notifier.send(
                        f"🟢 신규 포지션 진입\n"
                        f"{p['symbol']} {p['side']} ({p['leverage']}x)\n"
                        f"진입가: {p['entry']} · 규모: ${p['notional']:,.0f}\n"
                        f"감지: {ts}"
                    )
                else:
                    old = prev_positions[key]
                    if is_position_added(old, p):
                        notifier.send(
                            f"🔵 추가 진입 추정\n"
                            f"{p['symbol']} {p['side']} ({p['leverage']}x)\n"
                            f"평단: {old['entry']} → {p['entry']}\n"
                            f"규모: ${old['notional']:,.0f} → ${p['notional']:,.0f}\n"
                            f"감지: {ts}"
                        )

            # (2) 포지션 종료 (해당 거래소 상태가 정상일 때만 종료 처리)
            for key, old in prev_positions.items():
                if key not in curr_positions:
                    venue = old.get("venue", "")
                    if venue in venue_statuses and venue_statuses[venue] != "ok":
                        print(f"[{ts}] {venue} 상태 불안정({venue_statuses[venue]})으로 종료 감지 보류: {old['symbol']}")
                        curr_positions[key] = old
                        continue

                    closed = client.get_latest_closed(venue, old["symbol"], old["raw_side"])
                    if closed:
                        exit_px = closed.get("exitPrice", "-")
                        pnl = to_float(closed.get("pnlUsd"))
                        roi = closed.get("roiPct", "-")
                        reason = closed.get("closeReason", "CLOSED")
                        notifier.send(
                            f"🔴 포지션 종료 ({reason})\n"
                            f"{old['symbol']} {old['side']}\n"
                            f"진입가: {old['entry']} → 종료가: {exit_px}\n"
                            f"손익: ${pnl:+,.2f} ({roi}%)\n"
                            f"감지: {ts}"
                        )
                    else:
                        notifier.send(
                            f"🔴 포지션 종료\n"
                            f"{old['symbol']} {old['side']} · 진입가: {old['entry']}\n"
                            f"감지: {ts}"
                        )

            prev_positions = curr_positions

            # 2. 신규 콜(theses) 체크
            curr_theses = client.get_theses()
            for t in reversed(curr_theses):
                tid = t.get("id")
                if tid and tid not in seen_theses:
                    notifier.send(
                        f"📢 신규 콜 등록\n"
                        f"{t['symbol']} {t['side']} ({t['leverage']}x)\n"
                        f"내용: {t['content']}\n"
                        f"등록가: {t['posted_px']} · 규모: ${t['notional']:,.0f}\n"
                        f"감지: {ts}"
                    )
                    seen_theses.add(tid)

            # 3. 최신 상태 디스크 저장 및 장애 복구 알림 처리
            store.save(prev_positions, seen_theses)

            if error_alert_sent:
                notifier.send(f"✅ 블랙보드 API 연결이 정상 복구되었습니다. ({ts})")
                error_alert_sent = False
            consecutive_errors = 0

            print(f"[{ts}] 정상 확인 완료 (보유 포지션 {len(curr_positions)}개)")

        except Exception as e:
            consecutive_errors += 1
            print(f"[{ts}] 루프 에러 ({consecutive_errors}회 연속): {e}")

            if consecutive_errors >= MAX_CONSECUTIVE_ERRORS and not error_alert_sent:
                notifier.send(
                    f"⚠️ 봇 API 호출 {consecutive_errors}회 연속 실패\n"
                    f"원인: {e}\n"
                    f"시각: {ts}"
                )
                error_alert_sent = True


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n봇을 안전하게 종료했습니다.")