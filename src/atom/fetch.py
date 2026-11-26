"""Download the weekly SEAO JSON files listed in the open.canada.ca Atom feed."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

FEED_URL = "https://open.canada.ca/data/en/feeds/dataset/d23b2e02-085d-43e5-9e6e-e1d558ebfdd5.atom"
NAMESPACE = {"atom": "http://www.w3.org/2005/Atom"}

# The feed uses both "week_YYYYMMDD_YYYYMMDD.json" and "weekly_YYYYMMDD_YYYYMMDD.json".
WEEKLY_TITLE = re.compile(r"^week(?:ly)?_(\d{8})_(\d{8})\.json$")
TIMEOUT = (10, 300)  # (connect, read) seconds


@dataclass(frozen=True)
class FeedEntry:
    """A weekly file listed in the feed.

    The same title can appear several times (a mid-week snapshot and a later,
    complete one), so `resource_id` is the unique identifier of a file.
    """

    title: str
    resource_id: str
    api_url: str
    week_start: date
    week_end: date


def _to_date(s: str) -> date:
    return datetime.strptime(s, "%Y%m%d").date()


def list_weekly_entries(session: requests.Session, feed_url: str = FEED_URL) -> list[FeedEntry]:
    """Return every weekly JSON file listed in the Atom feed, oldest week first."""
    resp = session.get(feed_url, timeout=TIMEOUT)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    entries = []
    for entry in root.findall("atom:entry", NAMESPACE):
        title = (entry.findtext("atom:title", default="", namespaces=NAMESPACE) or "").strip()
        match = WEEKLY_TITLE.match(title)
        link = entry.find("atom:link[@rel='enclosure']", NAMESPACE)
        if not match or link is None:
            continue
        api_url = link.get("href", "")
        resource_id = parse_qs(urlparse(api_url).query).get("id", [""])[0]
        if not resource_id:
            continue
        entries.append(FeedEntry(title, resource_id, api_url, _to_date(match[1]), _to_date(match[2])))

    entries.sort(key=lambda e: (e.week_start, e.week_end))
    return entries


def resolve_download_url(session: requests.Session, api_url: str) -> str:
    """Ask the CKAN resource API for the real download URL of a resource."""
    resp = session.get(api_url, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    url = data.get("result", {}).get("url") if data.get("success") else None
    if not url:
        raise ValueError(f"no download url in CKAN response for {api_url}")
    return url


def download_entry(session: requests.Session, entry: FeedEntry, dest_dir: str | Path) -> Path:
    """Download one weekly file into `dest_dir` and return its path.

    The file is saved as "<resource_id>.json" so duplicate titles don't collide.
    """
    url = resolve_download_url(session, entry.api_url)
    path = Path(dest_dir) / f"{entry.resource_id}.json"
    with session.get(url, stream=True, timeout=TIMEOUT) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
    return path
