"""AI video segments generated entirely for free: Pollinations.ai's Flux model
(no API key, no signup, unlimited) generates one still image per script beat,
which is then animated into a short clip with a slow Ken Burns zoom/pan via
local ffmpeg. No paid video-generation API involved.

Trade-off vs. a real image-to-video model: each segment is a freshly generated
AI image driven purely by its text prompt, not visually seeded from the
creator's own uploaded footage -- so there's less visual continuity with the
source video than a true image-to-video model would give, in exchange for
being completely free and never rate-limited by a credit balance.
"""
import subprocess
import time
import urllib.parse
from pathlib import Path

import httpx

from app.config import settings
from app.pipeline.analyze_video import FFMPEG_EXE

POLLINATIONS_URL = "https://image.pollinations.ai/prompt/{prompt}"


def _parse_ratio() -> tuple[int, int]:
    width, height = settings.video_ratio.split(":")
    return int(width), int(height)


def generate_image(prompt: str, width: int, height: int, seed: int, out_path: Path) -> Path:
    encoded = urllib.parse.quote(prompt[:800])
    url = POLLINATIONS_URL.format(prompt=encoded)
    params = {"width": width, "height": height, "seed": seed, "nologo": "true", "model": "flux"}

    last_error = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=90, follow_redirects=True) as client:
                resp = client.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"})
            if resp.is_success and resp.headers.get("content-type", "").startswith("image/"):
                out_path.write_bytes(resp.content)
                return out_path
            last_error = f"{resp.status_code}: {resp.text[:300]}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(3 * (attempt + 1))

    raise RuntimeError(f"Pollinations image generation failed after retries: {last_error}")


def image_to_clip(image_path: Path, out_path: Path, duration: int, width: int, height: int, fps: int = 25) -> Path:
    """Turns a still image into a short clip with a slow zoom/pan (Ken Burns effect)."""
    total_frames = duration * fps
    upscale_w, upscale_h = width * 2, height * 2
    zoompan = f"zoompan=z='min(zoom+0.0018,1.3)':d={total_frames}:s={width}x{height}:fps={fps}"
    subprocess.run(
        [
            FFMPEG_EXE, "-y", "-loop", "1", "-i", str(image_path),
            "-vf", f"scale={upscale_w}:{upscale_h}:force_original_aspect_ratio=increase,"
                   f"crop={upscale_w}:{upscale_h},{zoompan}",
            "-t", str(duration),
            "-pix_fmt", "yuv420p",
            str(out_path),
        ],
        capture_output=True,
        check=True,
    )
    return out_path


def _mock_generate_clip(prompt_text: str, out_path: Path, duration: int, width: int, height: int) -> Path:
    """Fully offline placeholder clip (no network calls at all) for fast pipeline smoke tests."""
    safe_text = prompt_text.replace("'", "").replace(":", "-")[:80]
    subprocess.run(
        [
            FFMPEG_EXE, "-y",
            "-f", "lavfi",
            "-i", f"color=c=0x334455:s={width}x{height}:d={duration}",
            "-vf", f"drawtext=text='{safe_text}':fontcolor=white:fontsize=36:"
                   f"x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.5:boxborderw=10",
            "-pix_fmt", "yuv420p",
            str(out_path),
        ],
        capture_output=True,
        check=True,
    )
    return out_path


def generate_segments(thumbnail_path: Path, segment_prompts: list[str], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = _parse_ratio()
    clip_paths: list[Path] = []

    if settings.mock_video_gen:
        for i, prompt in enumerate(segment_prompts):
            clip_path = out_dir / f"segment_{i:02d}.mp4"
            _mock_generate_clip(prompt, clip_path, settings.segment_duration, width, height)
            clip_paths.append(clip_path)
        return clip_paths

    for i, prompt in enumerate(segment_prompts):
        image_path = out_dir / f"segment_{i:02d}_source.jpg"
        clip_path = out_dir / f"segment_{i:02d}.mp4"
        generate_image(prompt, width, height, seed=1000 + i, out_path=image_path)
        image_to_clip(image_path, clip_path, settings.segment_duration, width, height)
        clip_paths.append(clip_path)
    return clip_paths
