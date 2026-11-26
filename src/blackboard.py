import time
from datetime import datetime, timezone
import requests


def to_float(val, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def extract_items(payload) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("items", "positions", "data", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def is_recent_close(closed_at: str | None, max_age_sec: int = 600) -> bool:
    """종료 시각이 최근 10분 이내인지 확인해 과거 동일 종목 종료 내역 오매칭 방지"""
    if not closed_at:
        return False
    try:
        dt = datetime.fromisoformat(closed_at.replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        return -60 <= age <= max_age_sec
    except ValueError:
        return False


class BlackboardClient:
    def __init__(self, profile_id: str):
        self.base_url = f"https://api.blackboard.exchange/api/profiles/{profile_id}"
        self.session = requests.Session()
        self.session.headers.update(
            {
                "accept": "application/json",
                "origin": "https://app.blackboard.fi",
                "referer": "https://app.blackboard.fi/",
                "user-agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/157.0.0.0 Safari/537.36"
                ),
            }
        )

    def _get(self, path: str) -> dict | list:
        res = self.session.get(f"{self.base_url}{path}", timeout=10)
        res.raise_for_status()
        return res.json()

    def get_open_positions(self) -> tuple[dict[str, dict], dict[str, str]]:
        """보유 포지션 딕셔너리와 거래소(venue)별 상태 딕셔너리를 함께 반환"""
        data = self._get("/positions")

        venues_raw = data.get("venues", {}) if isinstance(data, dict) else {}
        venue_statuses = {
            v: str(info.get("status", "")).lower()
            for v, info in venues_raw.items()
            if isinstance(info, dict)
        }

        positions: dict[str, dict] = {}
        for item in extract_items(data):
            symbol = item.get("displayName") or item.get("symbol", "UNKNOWN")
            raw_side = str(item.get("side", "")).lower()
            side_kr = "롱" if raw_side == "long" else "숏" if raw_side == "short" else raw_side
            venue = item.get("venue", "")
            pos_key = f"{venue}:{symbol}:{raw_side}"

            positions[pos_key] = {
                "key": pos_key,
                "symbol": symbol,
                "raw_symbol": item.get("symbol", symbol),
                "side": side_kr,
                "raw_side": raw_side,
                "venue": venue,
                "entry": to_float(item.get("entryPrice")),
                "notional": to_float(item.get("notionalUsd")),
                "leverage": item.get("leverage", "-"),
            }
        return positions, venue_statuses

    def get_latest_closed(
        self,
        venue: str,
        symbol: str,
        raw_side: str,
        retries: int = 3,
        delay: float = 2.5,
    ) -> dict | None:
        """API 반영 지연을 대비해 최대 retries회 재시도하며 최근 종료 내역 매칭"""
        for attempt in range(retries):
            if attempt > 0:
                time.sleep(delay)
            try:
                data = self._get("/closed-positions?limit=10&venue=all&page=1")
                for item in extract_items(data):
                    item_sym = item.get("displayName") or item.get("symbol")
                    item_side = str(item.get("side", "")).lower()
                    item_venue = item.get("venue", "")
                    if (
                        item_venue == venue
                        and item_sym == symbol
                        and item_side == raw_side
                        and is_recent_close(item.get("closedAt"))
                    ):
                        return item
            except requests.RequestException:
                pass
        return None

    def get_theses(self) -> list[dict]:
        data = self._get("/theses")
        results = []
        for item in extract_items(data):
            raw_side = str(item.get("side", "")).lower()
            side_kr = "롱" if raw_side == "long" else "숏" if raw_side == "short" else raw_side
            results.append(
                {
                    "id": item.get("id"),
                    "venue": item.get("venue", ""),
                    "symbol": item.get("symbol", "UNKNOWN"),
                    "side": side_kr,
                    "content": item.get("content", ""),
                    "posted_px": item.get("postedPx", "-"),
                    "leverage": item.get("postedLeverage", "-"),
                    "notional": to_float(item.get("postedNotionalUsd")),
                    "created_at": item.get("createdAt", ""),
                }
            )
        return results