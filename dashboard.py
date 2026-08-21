"""Simple Streamlit dashboard for the Instagram content-automation demo.

Run with:  .venv\\Scripts\\python.exe -m streamlit run dashboard.py

Single process, no separate API server needed -- this calls the pipeline
functions directly and runs each job in a background thread while the page
polls for progress.
"""
import threading
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from app import jobs
from app.config import UPLOADS_DIR, settings
from app.pipeline.runner import run_pipeline
from app.pipeline.trends import fetch_trending_topics
from app.storage.calendar import list_entries

GEO_OPTIONS = {
    "India": "IN",
    "United States": "US",
    "United Kingdom": "GB",
    "Canada": "CA",
    "Australia": "AU",
}

st.set_page_config(page_title="Content Automation Dashboard", page_icon="🎬", layout="wide")
st.title("🎬 Content Automation Dashboard — Instagram")
st.caption(
    "Upload one of your own clips, name this week's trending topic, and the pipeline "
    "writes a hook script in your voice, generates AI video, and publishes to Instagram."
)

if settings.mock_video_gen or settings.skip_publish:
    flags = []
    if settings.mock_video_gen:
        flags.append("MOCK_VIDEO_GEN (offline placeholder clips instead of real AI image generation)")
    if settings.skip_publish:
        flags.append("SKIP_PUBLISH (won't actually post to Instagram)")
    st.info("Safety switches currently ON: " + " · ".join(flags) + " — edit `.env` to turn off.")

st.subheader("🔥 Find a trending topic")
st.caption("Pulls real, currently-trending searches from Google Trends (free, no key) — pick one to use below.")

geo_col, fetch_col = st.columns([2, 1])
with geo_col:
    geo_label = st.selectbox("Region", list(GEO_OPTIONS.keys()), index=0)
with fetch_col:
    st.markdown("<div style='height:1.85rem'></div>", unsafe_allow_html=True)
    fetch_clicked = st.button("Fetch trending topics", use_container_width=True)

if fetch_clicked:
    with st.spinner(f"Fetching live trends for {geo_label}..."):
        try:
            st.session_state["trending_topics"] = fetch_trending_topics(geo=GEO_OPTIONS[geo_label])
        except Exception as exc:
            st.session_state["trending_topics"] = []
            st.error(f"Couldn't fetch trending topics: {exc}")

trending_topics = st.session_state.get("trending_topics", [])
if trending_topics:
    labels = [
        t.title + (f"  ·  {t.approx_traffic} searches" if t.approx_traffic else "")
        for t in trending_topics
    ]
    picked_idx = st.radio(
        "Live trending topics right now",
        options=range(len(trending_topics)),
        format_func=lambda i: labels[i],
        key="trend_radio",
    )
    picked = trending_topics[picked_idx]
    if picked.news_titles:
        st.caption("In the news: " + " · ".join(picked.news_titles[:2]))
    if st.button("Use this trend as my topic ↓", type="secondary"):
        st.session_state["topic_input"] = picked.title
        st.rerun()

st.divider()

with st.form("generate_form", clear_on_submit=False):
    uploaded = st.file_uploader("Upload your source video", type=["mp4", "mov", "m4v", "webm"])
    topic = st.text_input(
        "Current trending topic / angle",
        key="topic_input",
        placeholder="e.g. quiet luxury vs loud budgeting, or fetch one above",
    )
    voice_notes = st.text_area(
        "Extra tone/voice notes (optional)",
        placeholder="e.g. keep it upbeat, use my catchphrase 'no cap'",
    )
    submitted = st.form_submit_button("Generate & Publish to Instagram", type="primary")

if submitted:
    if not uploaded or not topic.strip():
        st.error("Please upload a video and enter a topic.")
    else:
        suffix = Path(uploaded.name).suffix or ".mp4"
        dest = UPLOADS_DIR / f"{uuid.uuid4().hex[:12]}{suffix}"
        with open(dest, "wb") as f:
            while chunk := uploaded.read(8 * 1024 * 1024):
                f.write(chunk)

        job_id = jobs.create_job()
        thread = threading.Thread(
            target=run_pipeline,
            args=(job_id, dest, topic.strip(), voice_notes.strip(), "instagram"),
            daemon=True,
        )
        thread.start()

        st.subheader("Pipeline log")
        log_box = st.empty()
        job = jobs.get_job(job_id)
        while job and job["status"] == "running":
            log_box.code("\n".join(job["logs"]) or "Starting...")
            time.sleep(1.5)
            job = jobs.get_job(job_id)
        log_box.code("\n".join(job["logs"]))

        if job["status"] == "done":
            st.success("Done!")
            entry_id = job["result"]["entry_id"]
            entry = next((e for e in list_entries() if e["id"] == entry_id), None)
            if entry:
                col1, col2 = st.columns([1, 1])
                with col1:
                    final_video = entry["files"].get("final_video")
                    if final_video and Path(final_video).exists():
                        st.video(final_video)
                with col2:
                    caption_path = entry["files"].get("caption")
                    if caption_path:
                        st.text_area("Caption", Path(caption_path).read_text(encoding="utf-8"), height=100)
                    hashtags_path = entry["files"].get("hashtags")
                    if hashtags_path:
                        st.text_area("Hashtags", Path(hashtags_path).read_text(encoding="utf-8"), height=80)
                    permalink = entry.get("instagram", {}).get("permalink")
                    if permalink:
                        st.link_button("View on Instagram", permalink)
                    else:
                        st.caption(f"Status: {entry['status']}")
        else:
            st.error(f"Failed: {job['error']}")

st.divider()
st.subheader("📅 Shared calendar")

top_col1, top_col2 = st.columns([1, 5])
with top_col1:
    if st.button("Refresh"):
        st.rerun()

entries = list(reversed(list_entries()))
if not entries:
    st.info("No posts yet — generate one above.")
else:
    df = pd.DataFrame(
        [
            {
                "Platform": e["platform"],
                "Topic": e["topic"],
                "Status": e["status"],
                "Scheduled": e["scheduled_at"],
                "Created": e["created_at"],
            }
            for e in entries
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

    labels = [f"{e['created_at']} — {e['topic']} ({e['status']})" for e in entries]
    selected_idx = st.selectbox("Preview a post", options=range(len(entries)), format_func=lambda i: labels[i])
    entry = entries[selected_idx]

    prev_col1, prev_col2 = st.columns([1, 1])
    with prev_col1:
        final_video = entry["files"].get("final_video")
        if final_video and Path(final_video).exists():
            st.video(final_video)
        else:
            st.caption("No final video for this entry yet.")
    with prev_col2:
        caption_path = entry["files"].get("caption")
        if caption_path and Path(caption_path).exists():
            st.text_area("Caption", Path(caption_path).read_text(encoding="utf-8"), height=100, key=f"cap_{entry['id']}")
        hashtags_path = entry["files"].get("hashtags")
        if hashtags_path and Path(hashtags_path).exists():
            st.text_area("Hashtags", Path(hashtags_path).read_text(encoding="utf-8"), height=80, key=f"tags_{entry['id']}")
        permalink = entry.get("instagram", {}).get("permalink")
        if permalink:
            st.link_button("View on Instagram", permalink)
        if entry.get("error"):
            st.error(entry["error"])
