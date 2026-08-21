"""Generates the hook script, captions, IG caption, hashtags, and video prompts
via an LLM called through OpenRouter (https://openrouter.ai) -- a single API that
routes to many underlying models (OpenAI, Anthropic, Meta, etc.) with one key.
"""
import json
import re
from dataclasses import dataclass, field

import httpx

from app.config import settings

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


SYSTEM_PROMPT = """You are a senior short-form social video scriptwriter and social \
media strategist. You write hook-heavy, conversational scripts for Instagram Reels \
that sound like a real person talking to a friend -- never robotic, never like an ad. \
You always study the creator's own speaking sample (transcript) and mimic their voice: \
their vocabulary, pacing, catchphrases, and energy level. You always return STRICT JSON \
only, matching the requested schema exactly, with no markdown fences and no commentary."""

USER_PROMPT_TEMPLATE = """CREATOR VOICE SAMPLE (transcript of a previous video, may be short or empty):
---
{transcript}
---

CREATOR'S EXTRA NOTES ON TONE/STYLE (may be empty):
---
{voice_notes}
---

TRENDING TOPIC TO COVER THIS WEEK:
---
{topic}
---

Write a new ~25-35 second Instagram Reel script on the trending topic above, in the \
creator's own voice (inferred from the sample). It must open with a scroll-stopping hook \
in the first 2 seconds, stay conversational and authentic (contractions, natural pauses, \
no corporate phrasing), and land a clear payoff/CTA at the end.

Also produce {num_segments} short visual-generation prompts (for an AI video model) that \
together storyboard the whole script into {num_segments} sequential ~{segment_seconds}-second \
beats. Each prompt should vividly describe the scene, subject, action, and mood in cinematic \
language, and should stay visually consistent with the seed photo described below (same \
subject/setting), just showing the next narrative beat.

SEED PHOTO DESCRIPTION (extracted from the creator's own upload, use as continuity anchor):
---
{thumbnail_hint}
---

Return STRICT JSON with exactly this shape:
{{
  "hook": "the first spoken line, <= 12 words",
  "voiceover_script": "the full spoken script as one natural paragraph, ~25-35 seconds when read aloud",
  "caption_lines": [
    {{"text": "short on-screen caption chunk (<=8 words)", "start": 0.0, "end": 3.0}}
  ],
  "instagram_caption": "the IG post caption (2-4 sentences, conversational, ends with a soft question or CTA)",
  "hashtags": ["#example", "... 10-15 relevant niche + reach hashtags, no spaces, lowercase"],
  "segment_prompts": ["visual prompt for beat 1", "... exactly {num_segments} items"]
}}
"""


@dataclass
class GeneratedScript:
    hook: str
    voiceover_script: str
    caption_lines: list = field(default_factory=list)
    instagram_caption: str = ""
    hashtags: list = field(default_factory=list)
    segment_prompts: list = field(default_factory=list)


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text.strip(), flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text.strip()).strip()
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        text = match.group(0)
    return json.loads(text)


def generate_script(
    topic: str,
    transcript: str,
    voice_notes: str,
    thumbnail_hint: str,
    num_segments: int,
    segment_seconds: int,
) -> GeneratedScript:
    if not settings.openrouter_api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set. Add it to your .env file.")

    user_prompt = USER_PROMPT_TEMPLATE.format(
        transcript=transcript or "(no speech detected in the uploaded video)",
        voice_notes=voice_notes or "(none provided)",
        topic=topic,
        thumbnail_hint=thumbnail_hint or "a short vertical video clip",
        num_segments=num_segments,
        segment_seconds=segment_seconds,
    )

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": settings.openrouter_site_url,
        "X-Title": settings.openrouter_app_name,
    }
    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.9,
        "response_format": {"type": "json_object"},
    }

    with httpx.Client(timeout=120) as client:
        resp = client.post(OPENROUTER_URL, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    parsed = _extract_json(content)

    segment_prompts = parsed.get("segment_prompts") or []
    if len(segment_prompts) < num_segments:
        segment_prompts += [parsed.get("hook", topic)] * (num_segments - len(segment_prompts))
    segment_prompts = segment_prompts[:num_segments]

    return GeneratedScript(
        hook=parsed.get("hook", ""),
        voiceover_script=parsed.get("voiceover_script", ""),
        caption_lines=parsed.get("caption_lines", []),
        instagram_caption=parsed.get("instagram_caption", ""),
        hashtags=parsed.get("hashtags", []),
        segment_prompts=segment_prompts,
    )
