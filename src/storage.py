import json
from pathlib import Path


class StateStore:
    def __init__(self, path: str = "data/state.json"):
        self.path = Path(path)

    def load(self) -> tuple[dict[str, dict], set[str]] | None:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            positions = raw.get("positions", {})
            seen_theses = set(raw.get("seen_theses", []))
            return positions, seen_theses
        except (json.JSONDecodeError, OSError) as e:
            print(f"[상태 로드 실패 - 신규 스냅샷으로 초기화] {e}")
            return None

    def save(self, positions: dict[str, dict], seen_theses: set[str]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "positions": positions,
                "seen_theses": sorted(seen_theses),
            }
            tmp_path = self.path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.path)
        except OSError as e:
            print(f"[상태 저장 실패] {e}")