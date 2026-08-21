# Content Automation Demo — Instagram

End-to-end pipeline: upload one of your own clips + a trending topic -> the AI
"watches" your video (transcribes it, grabs a seed frame), writes a new
hook-heavy script in your voice via an LLM (through **OpenRouter**), generates
new AI video segments for free via **Pollinations.ai** image generation (no
key, no signup, no credits to run out of) animated with a local Ken Burns
zoom/pan, adds a narrated voiceover + burned-in captions, saves everything
into a shared calendar + per-post drive folder, hosts the final video publicly
via **ngrok**, and publishes it to **Instagram** as a Reel via the Meta Graph API.

This demo covers **Instagram only**, as scoped. Twitter/Facebook/YouTube were
intentionally left out of this pass — the pipeline is structured so each is a
new `publish_<platform>.py` module plus a platform loop in `runner.py`, reusing
everything upstream of publishing.

## 1. Setup

```powershell
# from D:\free-1
.venv\Scripts\Activate.ps1        # or: .venv\Scripts\activate.bat in cmd.exe
pip install -r requirements.txt   # already done if you're continuing this session
```

The dependencies live in a project-local `.venv/` — never installed into your
global Python/Anaconda environment, so nothing else on this machine is affected.

## 2. Configure `.env`

Copy `.env.example` to `.env` if you don't already have one, then fill in:

| Variable | Where to get it |
|---|---|
| `OPENROUTER_API_KEY` | https://openrouter.ai/keys — already set for this demo |
| `OPENROUTER_MODEL` | any OpenRouter model id, default `meta-llama/llama-3.3-70b-instruct` |
| `IG_BUSINESS_ACCOUNT_ID` / `IG_ACCESS_TOKEN` | your Meta Developer app + IG Business account (already set up per your setup) |
| `NGROK_AUTHTOKEN` | https://dashboard.ngrok.com/get-started/your-authtoken (free account is fine; without it ngrok still works but sessions are more limited) |

Video generation needs **no key at all** — it calls Pollinations.ai's free,
unlimited Flux image endpoint directly.

`WHISPER_MODEL_SIZE` (optional, default `base`) controls the faster-whisper
model used for transcription. On a memory-constrained host (e.g. Render's
free/starter 512MB web service tier), set this to `tiny` — the model is now
loaded, used, and released before the video-generation step runs (rather than
kept resident for the whole process), but `base` alone can still be enough to
tip a 512MB instance into an OOM kill once ffmpeg + image downloads for video
segments start layering on top of it. An OOM kill on Render shows up as the
logs stopping abruptly with no Python traceback, followed by a 502 from the
proxy — if you see that, this is the first thing to try, together with
bumping the instance size if `tiny` still isn't enough headroom.

Two safety switches at the bottom of `.env`:

- `MOCK_VIDEO_GEN=false` (default) — calls the real free Pollinations API for
  each segment image. Set to `true` for a fully offline smoke test (solid-color
  placeholder clips, zero network calls).
- `SKIP_PUBLISH=true` (default) — builds the final video and calendar entry
  but does not call the Instagram Graph API. Flip to `false` once
  `IG_BUSINESS_ACCOUNT_ID`/`IG_ACCESS_TOKEN` are filled in and you're ready to
  actually publish.

## 3. Run it

```powershell
.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Streamlit opens http://localhost:8501 automatically — upload a video, type a
trending topic (and optional voice notes), click **Generate & Publish to
Instagram**, and watch the live pipeline log on the page (it runs in a
background thread and polls for progress, so the browser tab stays responsive
during the multi-minute run). The **shared calendar** table below it lists
every post ever generated, with a video preview and a link to the live
Instagram post once published — pick any past entry from the dropdown to
re-preview it.

This is a single process: `dashboard.py` calls the pipeline functions
directly, no separate API server needed. (An earlier FastAPI + plain-HTML
version still exists at `app/main.py` / `frontend/index.html` if you ever want
a REST API instead, but the Streamlit dashboard is the primary UI now.)

## 4. What each run produces

`outputs/<ISO-year>-W<week>/instagram/post_<time>_<id>/`:

- `source_video.*` — your original upload, kept for reference
- `transcript.txt` — Whisper transcript of your upload (the "voice sample")
- `script.json` — hook, full voiceover script, timed caption lines, IG caption,
  hashtags, and the per-segment visual prompts
- `segments/segment_00_source.jpg` etc. — the AI-generated still per beat
- `segments/segment_00.mp4`, `01`, `02` — Ken Burns clips animated from those stills
- `voiceover.mp3` — TTS narration of the script
- `concatenated.mp4` — segments stitched together
- `final.mp4` — captions burned in + narration muxed in (the actual Reel)
- `final_thumbnail.jpg` — cover frame
- `caption.txt`, `hashtags.txt` — editable source text for the IG post

`calendar.json` at the project root is the shared calendar: one entry per
post with topic, suggested optimal posting time, status (`generating` ->
`ready` -> `publishing` -> `published`/`failed`), file paths, and (once live)
the Instagram media id + permalink.

## 5. Known limitations of this demo pass

- **No true image-to-video / seeded continuity**: since this now uses free
  text-to-image generation (Pollinations) + a local Ken Burns pan/zoom instead
  of a paid image-to-video model, each segment is a fresh AI image driven by
  its text prompt alone — it no longer visually resembles your actual uploaded
  footage the way a real image-to-video model would. A ~25s Reel is built from
  `NUM_VIDEO_SEGMENTS` (default 3) still-image clips stitched together, not
  continuous AI-generated motion.
- **Pollinations.ai** is a free public community service with no SLA — it can
  be slower or rate-limit under heavy load; `generate_image()` retries a few
  times before failing.
- **Trend input is manual** (per your choice) — there's no live trend-scraping
  yet; you type the topic/angle each run.
- **ngrok hosting** only stays public while this machine and the `uvicorn`
  process are running; the free tier also reuses one random URL per session
  (starts fresh — and the public URL changes — every time the app restarts).
- **edge-tts** (the free TTS used for narration) is an unofficial wrapper
  around Microsoft's consumer Edge voices; it occasionally breaks when
  Microsoft rotates its auth token (seen once during this build, fixed by
  upgrading the package) — not a paid, SLA-backed API.
- **faster-whisper** uses the `base` model on CPU for transcription — good
  enough to capture your tone/vocabulary, not studio-grade accuracy.
- The bundled static ffmpeg (via `imageio-ffmpeg`) is portable and needs no
  separate install, but is a slightly older build (4.2.2).
- This demo is single-user/single-process: job state and the local file
  server are in-memory/in-process, fine for one person testing, not for
  concurrent multi-user production use.

## 6. Extending to Twitter / Facebook / YouTube later

Everything through `finalize_video()` in `runner.py` is platform-agnostic.
To add another platform: write a `publish_<platform>.py` mirroring
`publish_instagram.py`'s shape (create -> wait/process -> publish -> fetch
permalink, using that platform's API), then branch on `platform` in
`run_pipeline()` right before the Instagram-specific block.
