"""A lightweight JSON "shared calendar" standing in for a real shared calendar/drive.

Each post gets one entry here, plus its own folder under outputs/ containing every
editable source file (transcript, script, caption, hashtags, final video, thumbnail)
so the whole batch can be reviewed or hand-edited before/after publishing.
"""
import json
import uuid
from datetime import datetime
from pathlib import Path
from threading import Lock

from app.config import CALENDAR_FILE, OUTPUTS_DIR

_lock = Lock()


def _load() -> list[dict]:
    if not CALENDAR_FILE.exists():
        return []
    with open(CALENDAR_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save(entries: list[dict]) -> None:
    with open(CALENDAR_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, default=str)


def list_entries() -> list[dict]:
    with _lock:
        return _load()


def add_entry(platform: str, topic: str, folder: Path, scheduled_at: datetime) -> dict:
    entry = {
        "id": uuid.uuid4().hex[:12],
        "platform": platform,
        "topic": topic,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "scheduled_at": scheduled_at.isoformat(timespec="seconds"),
        "status": "generating",
        "folder": str(folder),
        "folder_rel": Path(folder).resolve().relative_to(OUTPUTS_DIR.resolve()).as_posix(),
        "files": {},
        "instagram": {},
        "error": None,
    }
    with _lock:
        entries = _load()
        entries.append(entry)
        _save(entries)
    return entry


def update_entry(entry_id: str, **fields) -> dict | None:
    with _lock:
        entries = _load()
        for entry in entries:
            if entry["id"] == entry_id:
                for key, value in fields.items():
                    if isinstance(value, dict) and isinstance(entry.get(key), dict):
                        entry[key].update(value)
                    else:
                        entry[key] = value
                _save(entries)
                return entry
    return None


def get_entry(entry_id: str) -> dict | None:
    for entry in list_entries():
        if entry["id"] == entry_id:
            return entry
    return None
