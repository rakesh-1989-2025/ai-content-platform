"""Extracts audio + a seed thumbnail frame from an uploaded video, and transcribes it.

Used so the AI can "watch" the user's uploaded clip: the transcript gives it the
user's speaking voice/tone, and the thumbnail becomes the seed image handed to
the AI video generation step so the new video keeps a visual link to the original.
"""
import gc
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)")

WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")


def _load_whisper_model():
    from faster_whisper import WhisperModel

    return WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")


def run_ffmpeg(cmd: list[str]) -> None:
    """Runs an ffmpeg command, raising with the actual ffmpeg stderr on failure
    instead of just an exit code (which subprocess.CalledProcessError alone won't show)."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = "\n".join((result.stderr or "").strip().splitlines()[-20:])
        raise RuntimeError(f"ffmpeg failed (exit {result.returncode}):\n{tail}")


def probe_duration_seconds(video_path: Path) -> float:
    proc = subprocess.run(
        [FFMPEG_EXE, "-i", str(video_path)],
        capture_output=True,
        text=True,
    )
    match = _DURATION_RE.search(proc.stderr)
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def extract_audio(video_path: Path, out_wav: Path) -> Path:
    run_ffmpeg([
        FFMPEG_EXE, "-y", "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(out_wav),
    ])
    return out_wav


def extract_thumbnail(video_path: Path, out_jpg: Path, at_seconds: float = 1.0) -> Path:
    duration = probe_duration_seconds(video_path)
    timestamp = min(at_seconds, max(duration - 0.1, 0.0)) if duration else at_seconds
    run_ffmpeg([
        FFMPEG_EXE, "-y", "-ss", f"{timestamp:.2f}", "-i", str(video_path),
        "-frames:v", "1", "-q:v", "2",
        str(out_jpg),
    ])
    return out_jpg


def transcribe(audio_wav: Path) -> str:
    """Loads the Whisper model, transcribes, then frees it immediately.

    Kept non-persistent (rather than cached globally) because the pipeline's
    next steps (image generation + ffmpeg encoding) are the memory peak of the
    whole run, and holding a loaded model through that peak is what pushed a
    512MB Render instance into an OOM kill in practice.
    """
    model = _load_whisper_model()
    try:
        segments, _info = model.transcribe(str(audio_wav), beam_size=5)
        return " ".join(seg.text.strip() for seg in segments).strip()
    finally:
        del model
        gc.collect()


@dataclass
class VideoAnalysis:
    duration_seconds: float
    transcript: str
    thumbnail_path: Path
    audio_path: Path


def analyze_uploaded_video(video_path: Path, work_dir: Path) -> VideoAnalysis:
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = work_dir / "source_audio.wav"
    thumb_path = work_dir / "source_thumbnail.jpg"

    duration = probe_duration_seconds(video_path)
    extract_audio(video_path, audio_path)
    extract_thumbnail(video_path, thumb_path, at_seconds=min(1.0, duration / 4 or 1.0))

    transcript = ""
    try:
        transcript = transcribe(audio_path)
    except Exception:
        transcript = ""

    return VideoAnalysis(
        duration_seconds=duration,
        transcript=transcript,
        thumbnail_path=thumb_path,
        audio_path=audio_path,
    )
