"""Creates the per-post "drive folder" of editable source files, and picks a
suggested optimal posting time (simple heuristic: next upcoming 11:00 or 19:00)."""
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from app.config import OUTPUTS_DIR

OPTIMAL_HOURS = (11, 19)


def next_optimal_time(now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    candidates = []
    for day_offset in (0, 1):
        day = now + timedelta(days=day_offset)
        for hour in OPTIMAL_HOURS:
            candidate = day.replace(hour=hour, minute=0, second=0, microsecond=0)
            if candidate > now:
                candidates.append(candidate)
    return min(candidates)


def create_post_folder(platform: str) -> Path:
    now = datetime.now()
    iso_year, iso_week, _ = now.isocalendar()
    slug = f"post_{now.strftime('%H%M%S')}_{uuid.uuid4().hex[:6]}"
    folder = OUTPUTS_DIR / f"{iso_year}-W{iso_week:02d}" / platform / slug
    folder.mkdir(parents=True, exist_ok=True)
    return folder
