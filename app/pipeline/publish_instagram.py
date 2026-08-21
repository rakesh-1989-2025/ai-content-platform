"""Publishes a finished Reel to Instagram via the Meta Graph API.

Flow: create a media container (REELS + public video_url + caption) -> poll until
Instagram finishes downloading/processing it -> publish the container -> fetch the
permalink. Requires IG_BUSINESS_ACCOUNT_ID + IG_ACCESS_TOKEN in .env, and the video
must already be reachable at a public HTTPS URL (see app/hosting/public_host.py).
"""
import time

import httpx

from app.config import settings


def _graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.graph_api_version}/{path}"


def _raise_with_body(resp: httpx.Response) -> None:
    """Meta puts the actually-useful error message in the JSON body; httpx's
    default raise_for_status() discards it in favor of a generic HTTP status message."""
    if resp.is_success:
        return
    try:
        detail = resp.json().get("error", {}).get("message", resp.text)
    except Exception:
        detail = resp.text
    raise RuntimeError(f"Instagram Graph API error ({resp.status_code}): {detail}")


def create_media_container(video_url: str, caption: str) -> str:
    if not settings.ig_business_account_id or not settings.ig_access_token:
        raise RuntimeError(
            "IG_BUSINESS_ACCOUNT_ID / IG_ACCESS_TOKEN are not set. Add them to your .env file."
        )
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": settings.ig_access_token,
    }
    with httpx.Client(timeout=60) as client:
        resp = client.post(_graph_url(f"{settings.ig_business_account_id}/media"), data=payload)
        _raise_with_body(resp)
        return resp.json()["id"]


def wait_until_ready(container_id: str, timeout_seconds: int = 600, interval_seconds: int = 5) -> None:
    deadline = time.time() + timeout_seconds
    with httpx.Client(timeout=60) as client:
        while time.time() < deadline:
            resp = client.get(
                _graph_url(container_id),
                params={"fields": "status_code", "access_token": settings.ig_access_token},
            )
            _raise_with_body(resp)
            status_code = resp.json().get("status_code")
            if status_code == "FINISHED":
                return
            if status_code == "ERROR":
                raise RuntimeError(f"Instagram failed to process media container {container_id}")
            time.sleep(interval_seconds)
    raise TimeoutError(f"Instagram media container {container_id} not ready within {timeout_seconds}s")


def publish_container(container_id: str) -> str:
    with httpx.Client(timeout=60) as client:
        resp = client.post(
            _graph_url(f"{settings.ig_business_account_id}/media_publish"),
            data={"creation_id": container_id, "access_token": settings.ig_access_token},
        )
        _raise_with_body(resp)
        return resp.json()["id"]


def get_permalink(media_id: str) -> str:
    with httpx.Client(timeout=60) as client:
        resp = client.get(
            _graph_url(media_id),
            params={"fields": "permalink", "access_token": settings.ig_access_token},
        )
        _raise_with_body(resp)
        return resp.json().get("permalink", "")


def publish_reel(video_url: str, caption: str) -> dict:
    container_id = create_media_container(video_url, caption)
    wait_until_ready(container_id)
    media_id = publish_container(container_id)
    permalink = get_permalink(media_id)
    return {"media_id": media_id, "permalink": permalink}
