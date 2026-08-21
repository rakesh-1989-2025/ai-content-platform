"""Orchestrates the full weekly-post pipeline for one uploaded video, end to end:
analyze -> script (OpenRouter) -> AI video segments (Pollinations + Ken Burns) -> voiceover + captions
-> save to calendar/drive folder -> host publicly (ngrok) -> publish (Instagram Graph API).
"""
import json
import shutil
from pathlib import Path

from app import jobs
from app.config import settings
from app.hosting.public_host import public_url_for_file
from app.pipeline.analyze_video import analyze_uploaded_video
from app.pipeline.assemble import concat_clips, extract_final_thumbnail, finalize_video, generate_voiceover
from app.pipeline.publish_instagram import publish_reel
from app.pipeline.script_gen import generate_script
from app.pipeline.video_gen import generate_segments
from app.storage.calendar import add_entry, update_entry
from app.storage.drive_folder import create_post_folder, next_optimal_time


def run_pipeline(job_id: str, video_path: Path, topic: str, voice_notes: str, platform: str = "instagram") -> None:
    entry_id = None
    try:
        jobs.log(job_id, "Creating drive folder + calendar entry...")
        folder = create_post_folder(platform)
        scheduled_at = next_optimal_time()
        entry = add_entry(platform, topic, folder, scheduled_at)
        entry_id = entry["id"]
        jobs.set_entry_id(job_id, entry_id)

        source_copy = folder / f"source_video{video_path.suffix}"
        shutil.copy2(video_path, source_copy)

        jobs.log(job_id, "Watching your uploaded video (transcribing + extracting seed frame)...")
        analysis = analyze_uploaded_video(video_path, folder)
        (folder / "transcript.txt").write_text(analysis.transcript, encoding="utf-8")

        jobs.log(job_id, f"Writing hook-heavy script on '{topic}' via OpenRouter ({settings.openrouter_model})...")
        script = generate_script(
            topic=topic,
            transcript=analysis.transcript,
            voice_notes=voice_notes,
            thumbnail_hint="a short vertical clip from the creator's own footage",
            num_segments=settings.num_video_segments,
            segment_seconds=settings.segment_duration,
        )
        (folder / "script.json").write_text(
            json.dumps(script.__dict__, indent=2), encoding="utf-8"
        )
        (folder / "caption.txt").write_text(script.instagram_caption, encoding="utf-8")
        (folder / "hashtags.txt").write_text(" ".join(script.hashtags), encoding="utf-8")

        jobs.log(job_id, f"Generating {settings.num_video_segments} AI video segments (free image gen + Ken Burns)...")
        segments_dir = folder / "segments"
        clip_paths = generate_segments(analysis.thumbnail_path, script.segment_prompts, segments_dir)

        jobs.log(job_id, "Generating voiceover narration...")
        voiceover_path = folder / "voiceover.mp3"
        generate_voiceover(script.voiceover_script, voiceover_path)

        jobs.log(job_id, "Concatenating video segments...")
        concatenated = folder / "concatenated.mp4"
        concat_clips(clip_paths, concatenated)

        jobs.log(job_id, "Burning in captions and muxing narration...")
        final_path = folder / "final.mp4"
        finalize_video(concatenated, voiceover_path, script.caption_lines, final_path)

        thumb_path = folder / "final_thumbnail.jpg"
        extract_final_thumbnail(final_path, thumb_path)

        update_entry(
            entry_id,
            status="ready",
            files={
                "source_video": str(source_copy),
                "transcript": str(folder / "transcript.txt"),
                "script_json": str(folder / "script.json"),
                "caption": str(folder / "caption.txt"),
                "hashtags": str(folder / "hashtags.txt"),
                "final_video": str(final_path),
                "thumbnail": str(thumb_path),
            },
        )
        jobs.log(job_id, "Final Reel ready in the drive folder.")

        if settings.skip_publish:
            jobs.log(job_id, "SKIP_PUBLISH is set - leaving the post ready but not publishing.")
            update_entry(entry_id, status="ready_not_published")
        else:
            jobs.log(job_id, "Hosting final video publicly via ngrok...")
            public_url = public_url_for_file(final_path)
            jobs.log(job_id, f"Public URL: {public_url}")

            update_entry(entry_id, status="publishing")
            jobs.log(job_id, "Publishing to Instagram via Graph API (this can take a minute)...")
            full_caption = script.instagram_caption + "\n\n" + " ".join(script.hashtags)
            result = publish_reel(public_url, full_caption)
            update_entry(entry_id, status="published", instagram=result)
            jobs.log(job_id, f"Published! Permalink: {result.get('permalink')}")

        jobs.set_result(job_id, {"entry_id": entry_id, "folder": str(folder)})
        jobs.set_status(job_id, "done")

    except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
        jobs.log(job_id, f"ERROR: {exc}")
        jobs.set_error(job_id, str(exc))
        jobs.set_status(job_id, "error")
        if entry_id:
            update_entry(entry_id, status="failed", error=str(exc))
