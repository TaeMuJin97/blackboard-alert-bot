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


class BlackboardClient:
    def __init__(self, profile_id: str):
        self.base_url = f"https://api.blackboard.exchange/api/profiles/{profile_id}"
        self.headers = {
            "accept": "application/json",
            "origin": "https://app.blackboard.fi",
            "referer": "https://app.blackboard.fi/",
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/157.0.0.0 Safari/537.36"
            ),
        }

    def _get(self, path: str) -> dict | list:
        res = requests.get(f"{self.base_url}{path}", headers=self.headers, timeout=10)
        res.raise_for_status()
        return res.json()

    def get_open_positions(self) -> dict[str, dict]:
        data = self._get("/positions")
        positions: dict[str, dict] = {}

        for item in extract_items(data):
            symbol = item.get("displayName") or item.get("symbol", "UNKNOWN")
            raw_side = str(item.get("side", "")).lower()
            side_kr = "롱" if raw_side == "long" else "숏" if raw_side == "short" else raw_side
            venue = item.get("venue", "")
            pos_key = item.get("key") or f"{venue}:{symbol}:{raw_side}"

            positions[pos_key] = {
                "key": pos_key,
                "symbol": symbol,
                "raw_symbol": item.get("symbol", symbol),
                "side": side_kr,
                "raw_side": raw_side,
                "venue": venue,
                "entry": to_float(item.get("entryPrice") or item.get("entryPx")),
                "notional": to_float(item.get("notionalUsd") or item.get("sizeUsd")),
                "size": to_float(item.get("size") or item.get("quantity")),
                "leverage": item.get("leverage", "-"),
            }
        return positions

    def get_latest_closed(self, pos_key: str, symbol: str, raw_side: str) -> dict | None:
        try:
            data = self._get("/closed-positions?limit=10&venue=all&page=1")
            items = extract_items(data)

            # 1순위: 고유 key 일치
            for item in items:
                if item.get("key") == pos_key:
                    return item

            # 2순위: 종목 + 방향 일치 (가장 최근 건)
            for item in items:
                item_sym = item.get("displayName") or item.get("symbol")
                if item_sym == symbol and str(item.get("side", "")).lower() == raw_side:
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