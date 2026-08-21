import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import jobs
from app.config import OUTPUTS_DIR, UPLOADS_DIR
from app.pipeline.runner import run_pipeline
from app.storage.calendar import list_entries

app = FastAPI(title="Content Automation Demo (Instagram)")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    ext = Path(file.filename or "video.mp4").suffix or ".mp4"
    video_id = uuid.uuid4().hex[:12]
    dest = UPLOADS_DIR / f"{video_id}{ext}"
    with open(dest, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)
    return {"video_id": video_id, "path": str(dest)}


@app.post("/api/generate")
async def generate(
    video_id: str = Form(...),
    topic: str = Form(...),
    voice_notes: str = Form(""),
    platform: str = Form("instagram"),
):
    matches = list(UPLOADS_DIR.glob(f"{video_id}.*"))
    if not matches:
        return JSONResponse({"error": "video_id not found, upload first"}, status_code=404)
    video_path = matches[0]

    job_id = jobs.create_job()
    thread = threading.Thread(
        target=run_pipeline,
        args=(job_id, video_path, topic, voice_notes, platform),
        daemon=True,
    )
    thread.start()
    return {"job_id": job_id}


@app.get("/api/status/{job_id}")
def status(job_id: str):
    job = jobs.get_job(job_id)
    if job is None:
        return JSONResponse({"error": "job not found"}, status_code=404)
    return job


@app.get("/api/calendar")
def calendar():
    return list_entries()


app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
