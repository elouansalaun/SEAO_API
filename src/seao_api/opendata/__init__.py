"""SEAO's weekly open data (OCDS), stored in one local Parquet database."""

from .build import SCHEMA, build_or_update, init_db, read_opendata, update_db
from .feed import FEED_URL, FeedEntry, list_weekly_entries

__all__ = [
    "FEED_URL",
    "SCHEMA",
    "FeedEntry",
    "build_or_update",
    "init_db",
    "list_weekly_entries",
    "read_opendata",
    "update_db",
]
