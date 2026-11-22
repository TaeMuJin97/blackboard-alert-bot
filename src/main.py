import os
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from blackboard import BlackboardClient, to_float
from notifier import TelegramNotifier

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
PROFILE_ID = os.getenv("BLACKBOARD_PROFILE_ID", "")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))

KST = timezone(timedelta(hours=9))


def now_kst() -> str:
    return datetime.now(KST).strftime("%y. %m. %d. %H:%M")


def is_position_added(old: dict, curr: dict) -> bool:
    """단순 시세 변동이 아닌 실제 추가 진입 여부 판별"""
    # 1) 수량(size) 필드가 존재하면 수량 증가로 정확히 판별
    if old["size"] > 0 and curr["size"] > old["size"] * 1.01:
        return True
    # 2) 수량이 없을 때는 평단가 변동 + 규모 5% 이상 증가 동시 충족 시 판별
    entry_changed = abs(curr["entry"] - old["entry"]) > 1e-6
    notional_jumped = old["notional"] > 0 and curr["notional"] > old["notional"] * 1.05
    return entry_changed and notional_jumped


def main():
    if not BOT_TOKEN or not CHAT_ID or not PROFILE_ID:
        raise ValueError(".env 파일의 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, BLACKBOARD_PROFILE_ID를 확인하세요.")

    client = BlackboardClient(PROFILE_ID)
    notifier = TelegramNotifier(BOT_TOKEN, CHAT_ID)

    # 초기 스냅샷 저장 (시작 시 과거 콜/포지션 중복 알림 방지)
    prev_positions = client.get_open_positions()
    seen_theses = {t["id"] for t in client.get_theses() if t.get("id")}

    start_msg = (
        f"✅ buylowchallenge 개인 알림 봇 시작\n"
        f"• 현재 보유 포지션: {len(prev_positions)}개\n"
        f"• 추적 중인 기존 콜: {len(seen_theses)}건\n"
        f"• 확인 주기: {POLL_INTERVAL}초 ({now_kst()})"
    )
    print(start_msg)
    notifier.send(start_msg)

    while True:
        time.sleep(POLL_INTERVAL)
        ts = now_kst()

        try:
            # 1. 포지션 변동 체크
            curr_positions = client.get_open_positions()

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

            # (2) 포지션 종료
            for key, old in prev_positions.items():
                if key not in curr_positions:
                    closed = client.get_latest_closed(key, old["symbol"], old["raw_side"])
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
            for t in reversed(curr_theses):  # 오래된 신규 건부터 순서대로 발송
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

            print(f"[{ts}] 정상 확인 완료 (보유 포지션 {len(curr_positions)}개)")

        except Exception as e:
            print(f"[{ts}] 루프 에러 (다음 주기에 재시도): {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n봇을 안전하게 종료했습니다.")