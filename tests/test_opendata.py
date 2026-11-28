import json
from datetime import date

import pyarrow.parquet as pq
import pytest

import seao_api
from seao_api.exceptions import DatabaseNotFoundError, DataLocationWarning
from seao_api.opendata import build as build_mod
from seao_api.opendata.feed import FeedEntry, parse_feed

FEED = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry><title>weekly_20250106_20250112.json</title>
    <link rel="enclosure" href="https://open.canada.ca/data/api/action/resource_show?id=r2"/></entry>
  <entry><title>week_20241230_20250105.json</title>
    <link rel="enclosure" href="https://open.canada.ca/data/api/action/resource_show?id=r1"/></entry>
  <entry><title>readme.txt</title>
    <link rel="enclosure" href="https://open.canada.ca/data/api/action/resource_show?id=r0"/></entry>
  <entry><title>week_20250113_20250119.json</title></entry>
</feed>"""


def entry(rid, title="week_20250101_20250107.json"):
    return FeedEntry(title, rid, f"https://x/?id={rid}", date(2025, 1, 1), date(2025, 1, 7))


def test_parse_feed_keeps_weekly_files_oldest_first():
    entries = parse_feed(FEED)
    assert [e.resource_id for e in entries] == ["r1", "r2"]
    assert entries[0].week_start == date(2024, 12, 30)


def test_package_to_table(releases):
    table = build_mod.package_to_table(
        {"publishedDate": "2025-01-20T00:00:00Z", "releases": releases}, entry("r1"))
    assert table.schema == build_mod.SCHEMA
    assert table.num_rows == len(releases)
    row = table.slice(0, 1).to_pylist()[0]
    assert json.loads(row["tender"])["title"] == "Achat de véhicules électriques"
    assert row["source_resource_id"] == "r1"
    assert row["extra"] is None


def test_merge_keeps_latest_published(tmp_path, releases):
    old = build_mod.package_to_table({"publishedDate": "2025-01-01T00:00:00Z", "releases": releases},
                                     entry("old"))
    changed = [dict(releases[0], date="2099-01-01")]
    new = build_mod.package_to_table({"publishedDate": "2025-02-01T00:00:00Z", "releases": changed},
                                     entry("new"))
    pq.write_table(old, tmp_path / "old.parquet")
    pq.write_table(new, tmp_path / "new.parquet")
    db = tmp_path / "opendata.parquet"

    assert build_mod.merge_parquet(db, [tmp_path / "old.parquet"], tmp_path) == 4
    assert build_mod.merge_parquet(db, [tmp_path / "new.parquet"], tmp_path) == 4
    df = pq.read_table(db).to_pandas()
    row = df[(df.ocid == "ocds-ec9k95-1") & (df.id == "1")].iloc[0]
    assert row["date"] == "2099-01-01"
    assert row["source_resource_id"] == "new"


def test_build_then_update(tmp_path, monkeypatch, releases):
    """Full pipeline with the network replaced by local files."""
    feed = [entry("r1", "week_20250101_20250107.json"), entry("r2", "week_20250108_20250114.json")]
    packages = {
        "r1": {"publishedDate": "2025-01-08T00:00:00Z", "releases": releases[:2]},
        "r2": {"publishedDate": "2025-01-15T00:00:00Z", "releases": releases[2:]},
    }
    monkeypatch.setattr(build_mod, "list_weekly_entries", lambda session: list(feed))

    def fake_download(session, e, dest):
        path = dest / f"{e.resource_id}.json"
        path.write_text(json.dumps(packages[e.resource_id]))
        return path

    monkeypatch.setattr(build_mod, "download_entry", fake_download)
    folder = tmp_path / "od"

    feed_first = feed[:1]
    monkeypatch.setattr(build_mod, "list_weekly_entries", lambda session: list(feed_first))
    db = seao_api.build_or_update(folder)
    assert pq.ParquetFile(db).metadata.num_rows == 2

    monkeypatch.setattr(build_mod, "list_weekly_entries", lambda session: list(feed))
    seao_api.build_or_update(folder)
    assert pq.ParquetFile(db).metadata.num_rows == 4
    log = (folder / "log.txt").read_text()
    assert log.count("\tPROCESSED\t") == 2
    assert "mode=init" in log and "mode=update" in log

    df = seao_api.read_opendata(["ocid", "tender"], opendata_dir=folder)
    assert list(df.columns) == ["ocid", "tender"]


def test_build_in_default_location_warns(monkeypatch):
    monkeypatch.setattr(build_mod, "list_weekly_entries", lambda session: [])
    with pytest.warns(DataLocationWarning):
        seao_api.build_or_update()


def test_read_opendata_missing(tmp_path):
    with pytest.raises(DatabaseNotFoundError, match="build_or_update"):
        seao_api.read_opendata(opendata_dir=tmp_path / "nothing")


def test_update_requires_database(tmp_path):
    with pytest.raises(DatabaseNotFoundError):
        build_mod.update_db(tmp_path)
