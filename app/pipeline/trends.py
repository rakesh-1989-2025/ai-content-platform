"""Fetches real, currently-trending search topics from Google Trends' public RSS
feed -- free, no API key, no signup. Used so the creator can pick a live trending
topic instead of typing one in by hand.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import httpx

TRENDS_RSS_URL = "https://trends.google.com/trending/rss"
NS = {"ht": "https://trends.google.com/trending/rss"}


@dataclass
class TrendingTopic:
    title: str
    approx_traffic: str = ""
    news_titles: list = field(default_factory=list)


def fetch_trending_topics(geo: str = "US", limit: int = 15) -> list[TrendingTopic]:
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(
            TRENDS_RSS_URL,
            params={"geo": geo},
            headers={"User-Agent": "Mozilla/5.0"},
        )
    if not resp.is_success:
        raise RuntimeError(f"Google Trends RSS error ({resp.status_code}): {resp.text[:200]}")

    root = ET.fromstring(resp.text)
    topics: list[TrendingTopic] = []
    for item in root.findall(".//item")[:limit]:
        title_el = item.find("title")
        traffic_el = item.find("ht:approx_traffic", NS)
        news_titles = [
            el.text for el in item.findall("ht:news_item/ht:news_item_title", NS) if el.text
        ]
        topics.append(
            TrendingTopic(
                title=(title_el.text or "").strip() if title_el is not None else "",
                approx_traffic=(traffic_el.text or "").strip() if traffic_el is not None else "",
                news_titles=news_titles[:3],
            )
        )
    return [t for t in topics if t.title]
