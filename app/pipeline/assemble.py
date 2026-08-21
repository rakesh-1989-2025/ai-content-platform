"""Stitches AI-generated video clips + a TTS voiceover + burned-in captions into the final Reel.

Pipeline: concat normalized clips -> loop/trim to match voiceover length ->
burn in timed captions -> mux voiceover as the audio track -> extract a thumbnail.
"""
import asyncio
import math
from pathlib import Path

from app.config import settings
from app.pipeline.analyze_video import FFMPEG_EXE, probe_duration_seconds, run_ffmpeg

_FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def _font_file() -> str | None:
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def generate_voiceover(text: str, out_mp3: Path) -> Path:
    import edge_tts

    async def _run():
        communicate = edge_tts.Communicate(text, settings.tts_voice)
        await communicate.save(str(out_mp3))

    asyncio.run(_run())
    return out_mp3


def concat_clips(clip_paths: list[Path], out_path: Path, width: int | None = None, height: int | None = None, fps: int = 25) -> Path:
    if width is None or height is None:
        ratio_w, ratio_h = settings.video_ratio.split(":")
        width, height = int(ratio_w), int(ratio_h)
    inputs: list[str] = []
    for clip in clip_paths:
        inputs += ["-i", str(clip)]

    filter_parts = []
    for i in range(len(clip_paths)):
        filter_parts.append(f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                             f"crop={width}:{height},setsar=1,fps={fps}[v{i}]")
    concat_inputs = "".join(f"[v{i}]" for i in range(len(clip_paths)))
    filter_parts.append(f"{concat_inputs}concat=n={len(clip_paths)}:v=1:a=0[outv]")
    filter_complex = ";".join(filter_parts)

    cmd = [
        FFMPEG_EXE, "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-threads", "1",
        str(out_path),
    ]
    run_ffmpeg(cmd)
    return out_path


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\u2019")
        .replace(",", "\\,")
        .replace("%", "\\%")
    )


def _escape_filter_path(path: str) -> str:
    """ffmpeg's filter option parser treats ':' as a key=value separator, so a
    Windows absolute path's drive-letter colon (e.g. 'C:/Windows/...') has to be
    escaped as two literal backslashes + colon -- confirmed empirically; a single
    backslash is NOT enough and silently produces 'No option name near ...'."""
    return path.replace(":", "\\\\:")


def _build_caption_filter(caption_lines: list[dict]) -> str:
    font = _font_file()
    font_arg = f"fontfile={_escape_filter_path(font)}:" if font else ""
    parts = []
    for line in caption_lines:
        text = _escape_drawtext(str(line.get("text", "")))
        start = float(line.get("start", 0))
        end = float(line.get("end", start + 3))
        parts.append(
            f"drawtext={font_arg}text='{text}':fontcolor=white:fontsize=64:"
            f"borderw=3:bordercolor=black:x=(w-text_w)/2:y=h-h/4:"
            f"enable='between(t,{start},{end})'"
        )
    return ",".join(parts) if parts else "null"


def finalize_video(
    concatenated_video: Path,
    voiceover_path: Path,
    caption_lines: list[dict],
    out_path: Path,
) -> Path:
    video_duration = probe_duration_seconds(concatenated_video)
    voice_duration = probe_duration_seconds(voiceover_path)
    target_duration = max(voice_duration, 1.0)

    stream_loop = 0
    if video_duration > 0 and video_duration < target_duration:
        stream_loop = max(0, math.ceil(target_duration / video_duration) - 1)

    caption_filter = _build_caption_filter(caption_lines)

    cmd = [
        FFMPEG_EXE, "-y",
        "-stream_loop", str(stream_loop), "-i", str(concatenated_video),
        "-i", str(voiceover_path),
        "-filter_complex", f"[0:v]{caption_filter}[vout]",
        "-map", "[vout]", "-map", "1:a",
        "-t", f"{target_duration:.2f}",
        "-c:v", "libx264", "-c:a", "aac", "-pix_fmt", "yuv420p",
        "-shortest",
        "-threads", "1",
        str(out_path),
    ]
    run_ffmpeg(cmd)
    return out_path


def extract_final_thumbnail(final_video: Path, out_jpg: Path) -> Path:
    run_ffmpeg([
        FFMPEG_EXE, "-y", "-ss", "0.2", "-i", str(final_video),
        "-frames:v", "1", "-q:v", "2",
        str(out_jpg),
    ])
    return out_jpg
