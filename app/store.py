"""Save analysis records as JSON under instance/analyses. PDFs are not stored."""
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

_ID = re.compile(r"[0-9a-f]{12}")


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, analysis_id):
        if not _ID.fullmatch(analysis_id or ""):
            return None
        return self.root / f"{analysis_id}.json"

    def save(self, record: dict) -> str:
        analysis_id = uuid.uuid4().hex[:12]
        record = {"id": analysis_id,
                  "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  **record}
        self._path(analysis_id).write_text(json.dumps(record, indent=2), encoding="utf-8")
        return analysis_id

    def load(self, analysis_id):
        path = self._path(analysis_id)
        if path is None or not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, analysis_id) -> bool:
        path = self._path(analysis_id)
        if path is None or not path.exists():
            return False
        path.unlink()
        return True

    def list(self):
        records = [json.loads(p.read_text(encoding="utf-8")) for p in self.root.glob("*.json")]
        records.sort(key=lambda r: r["created"], reverse=True)
        return [{"id": r["id"], "created": r["created"], "files": [f["name"] for f in r["files"]],
                 "top_risk": r["result"]["risks"][0]["title"]} for r in records]
