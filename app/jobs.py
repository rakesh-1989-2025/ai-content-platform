"""In-memory background job tracking so the frontend can poll pipeline progress."""
import threading
import time
import uuid

_JOBS: dict[str, dict] = {}
_lock = threading.Lock()


def create_job() -> str:
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        _JOBS[job_id] = {
            "status": "running",
            "logs": [],
            "result": None,
            "error": None,
            "entry_id": None,
        }
    return job_id


def log(job_id: str, message: str) -> None:
    with _lock:
        job = _JOBS.get(job_id)
        if job is not None:
            timestamp = time.strftime("%H:%M:%S")
            job["logs"].append(f"[{timestamp}] {message}")


def set_status(job_id: str, status: str) -> None:
    with _lock:
        job = _JOBS.get(job_id)
        if job is not None:
            job["status"] = status


def set_entry_id(job_id: str, entry_id: str) -> None:
    with _lock:
        job = _JOBS.get(job_id)
        if job is not None:
            job["entry_id"] = entry_id


def set_result(job_id: str, result: dict) -> None:
    with _lock:
        job = _JOBS.get(job_id)
        if job is not None:
            job["result"] = result


def set_error(job_id: str, error: str) -> None:
    with _lock:
        job = _JOBS.get(job_id)
        if job is not None:
            job["error"] = error


def get_job(job_id: str) -> dict | None:
    with _lock:
        job = _JOBS.get(job_id)
        return dict(job) if job is not None else None
