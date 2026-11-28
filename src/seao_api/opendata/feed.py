"""List and download the weekly SEAO open-data files of the open.canada.ca Atom feed.

SEAO publishes one JSON file per week (an OCDS release package). The files
are listed in an Atom feed. Some details of the feed shape this code:

* titles use two forms, ``week_YYYYMMDD_YYYYMMDD.json`` and
  ``weekly_YYYYMMDD_YYYYMMDD.json``; other entries are ignored;
* the same title can appear more than once (a mid-week snapshot then a
  complete one), so a file is identified by its CKAN **resource id**;
* the feed links to the CKAN resource API, not to the file: the download URL
  is read from the API response.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

FEED_URL = "https://open.canada.ca/data/en/feeds/dataset/d23b2e02-085d-43e5-9e6e-e1d558ebfdd5.atom"
NAMESPACE = {"atom": "http://www.w3.org/2005/Atom"}

WEEKLY_TITLE = re.compile(r"^week(?:ly)?_(\d{8})_(\d{8})\.json$")
TIMEOUT = (10, 300)  # (connect, read) seconds: weekly files can be large


@dataclass(frozen=True)
class FeedEntry:
    """A weekly file listed in the feed. ``resource_id`` is its unique id."""

    title: str
    resource_id: str
    api_url: str
    week_start: date
    week_end: date


def _to_date(s: str) -> date:
    return datetime.strptime(s, "%Y%m%d").date()


def parse_feed(xml: bytes | str) -> list[FeedEntry]:
    """Parse the Atom feed and return its weekly files, oldest week first."""
    root = ET.fromstring(xml)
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


def list_weekly_entries(session: requests.Session, feed_url: str = FEED_URL) -> list[FeedEntry]:
    """Download the Atom feed and return its weekly files, oldest week first."""
    resp = session.get(feed_url, timeout=TIMEOUT)
    resp.raise_for_status()
    return parse_feed(resp.content)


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
    """Download one weekly file into ``dest_dir`` as ``<resource_id>.json``."""
    url = resolve_download_url(session, entry.api_url)
    path = Path(dest_dir) / f"{entry.resource_id}.json"
    with session.get(url, stream=True, timeout=TIMEOUT) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
    return path
