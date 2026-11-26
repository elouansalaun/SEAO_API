"""Build the opendata.parquet database from the weekly SEAO JSON files.

Each weekly file is an OCDS release package: {"publishedDate": ..., "releases": [...]}.
Every release becomes one row. A release is identified by (ocid, id). When the
same release appears in several files, the row from the most recently published
file is kept.

Columns:
    ocid, id, date, language, initiationType   strings, copied as is
    tag                                         list of strings
    parties, buyer, tender, bids, awards,
    contracts, relatedProcesses                 JSON text (nested OCDS objects)
    extra                                       JSON text of any other top-level key
    source_file, source_resource_id             the weekly file the row comes from
    source_published                            that file's publishedDate (UTC)
"""

import json
import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests

from .fetch import FeedEntry, download_entry, list_weekly_entries
from .folder import append_log

DB_NAME = "opendata.parquet"
LOG_NAME = "log.txt"

SCALAR_FIELDS = ("ocid", "id", "date", "language", "initiationType")
NESTED_FIELDS = ("parties", "buyer", "tender", "bids", "awards", "contracts", "relatedProcesses")
KNOWN_FIELDS = {*SCALAR_FIELDS, "tag", *NESTED_FIELDS}

SCHEMA = pa.schema(
    [(f, pa.string()) for f in SCALAR_FIELDS]
    + [("tag", pa.list_(pa.string()))]
    + [(f, pa.string()) for f in NESTED_FIELDS]
    + [
        ("extra", pa.string()),
        ("source_file", pa.string()),
        ("source_resource_id", pa.string()),
        ("source_published", pa.timestamp("us", tz="UTC")),
    ]
)
KEY = ["ocid", "id"]

# Errors that make one weekly file fail without stopping the run.
FILE_ERRORS = (requests.RequestException, OSError, ValueError, KeyError, TypeError, pa.ArrowException)


def _to_json(value) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False)


def _to_str(value) -> str | None:
    return None if value is None else str(value)


def releases_to_table(json_path: str | Path, entry: FeedEntry) -> pa.Table:
    """Read a weekly JSON file and return its releases as an Arrow table."""
    with open(json_path, encoding="utf-8") as f:
        package = json.load(f)
    releases = package.get("releases") or []

    published = package.get("publishedDate")
    published = pd.Timestamp(published) if published else None
    if published is not None:
        published = published.tz_localize("UTC") if published.tzinfo is None else published.tz_convert("UTC")

    cols: dict[str, list] = {f: [_to_str(r.get(f)) for r in releases] for f in SCALAR_FIELDS}
    cols["tag"] = [[str(t) for t in r["tag"]] if r.get("tag") else None for r in releases]
    for f in NESTED_FIELDS:
        cols[f] = [_to_json(r.get(f)) for r in releases]
    cols["extra"] = [
        _to_json({k: v for k, v in r.items() if k not in KNOWN_FIELDS} or None) for r in releases
    ]
    n = len(releases)
    cols["source_file"] = [entry.title] * n
    cols["source_resource_id"] = [entry.resource_id] * n
    cols["source_published"] = [published] * n
    return pa.table(cols, schema=SCHEMA)


def merge_parquet(db_path: Path, staged: list[Path], work_dir: Path) -> int:
    """Merge staged parquet files into the database (created if missing).

    For each (ocid, id) the row with the latest source_published wins; on a tie,
    the staged file listed last wins over earlier ones and over the database.
    The merge streams batches, so the database is never fully loaded in memory.
    The new database replaces the old one atomically. Returns its row count.
    """
    inputs = ([db_path] if db_path.exists() else []) + list(staged)

    # 1. Decide which row of which input wins for each key (key columns only).
    keys = []
    for src, path in enumerate(inputs):
        df = pq.read_table(path, columns=[*KEY, "source_published"]).to_pandas()
        df["_src"] = src
        df["_row"] = np.arange(len(df))
        keys.append(df)
    keys = pd.concat(keys, ignore_index=True)
    keys = keys.sort_values(["source_published", "_src", "_row"], kind="stable", na_position="first")
    winners = keys.drop_duplicates(KEY, keep="last")

    # 2. Stream every input and keep only the winning rows.
    tmp_path = work_dir / f".{DB_NAME}.tmp"
    total = 0
    with pq.ParquetWriter(tmp_path, SCHEMA, compression="zstd") as writer:
        for src, path in enumerate(inputs):
            pf = pq.ParquetFile(path)
            keep = np.zeros(pf.metadata.num_rows, dtype=bool)
            keep[winners.loc[winners["_src"] == src, "_row"].to_numpy()] = True
            offset = 0
            for batch in pf.iter_batches(batch_size=50_000):
                mask = keep[offset : offset + batch.num_rows]
                offset += batch.num_rows
                if mask.any():
                    writer.write_batch(batch.filter(pa.array(mask)))
                    total += int(mask.sum())

    os.replace(tmp_path, db_path)
    return total


def process_entries(
    entries: list[FeedEntry],
    db_path: Path,
    log_path: Path,
    session: requests.Session,
    batch_size: int = 20,
) -> tuple[int, int]:
    """Download, convert and merge `entries` into the database, batch by batch.

    Each JSON file is deleted as soon as it is converted. After each batch the
    database is rewritten and the batch's files are logged as PROCESSED, so an
    interrupted run keeps everything committed so far. A file that fails is
    logged as FAILED and retried on the next run.

    Returns (number processed, number failed).
    """
    n_ok = n_failed = 0
    with tempfile.TemporaryDirectory(dir=db_path.parent, prefix=".staging_") as tmp:
        work_dir = Path(tmp)
        for start in range(0, len(entries), batch_size):
            batch = entries[start : start + batch_size]
            staged: list[Path] = []
            done: list[tuple[FeedEntry, int]] = []

            for entry in batch:
                try:
                    json_path = download_entry(session, entry, work_dir)
                    table = releases_to_table(json_path, entry)
                    json_path.unlink()
                    parquet_path = work_dir / f"{entry.resource_id}.parquet"
                    pq.write_table(table, parquet_path, compression="zstd")
                except FILE_ERRORS as exc:  # keep going; the file is retried next run
                    n_failed += 1
                    append_log(log_path, "FAILED", entry.resource_id, entry.title, repr(exc))
                    print(f"  FAILED {entry.title} ({entry.resource_id}): {exc}")
                    continue
                staged.append(parquet_path)
                done.append((entry, table.num_rows))
                print(f"  {entry.title}: {table.num_rows} releases")

            if not staged:
                continue
            rows = merge_parquet(db_path, staged, work_dir)
            for entry, n in done:
                append_log(log_path, "PROCESSED", entry.resource_id, entry.title, n)
            for p in staged:
                p.unlink()
            n_ok += len(done)
            print(f"Merged {start + len(batch)}/{len(entries)} files -> {rows} rows in {db_path.name}")
    return n_ok, n_failed


def init_db(data_dir: str | Path, batch_size: int = 20) -> Path:
    """Build data/opendata/opendata.parquet from every weekly file in the feed.

    Writes a RESET line to the log first, so files processed into an earlier
    (deleted) database are processed again.
    """
    opendata_dir = Path(data_dir) / "opendata"
    db_path = opendata_dir / DB_NAME
    log_path = opendata_dir / LOG_NAME
    if db_path.exists():
        raise FileExistsError(f"{db_path} already exists; use update_db instead")

    with requests.Session() as session:
        entries = list_weekly_entries(session)
        print(f"Initialising {db_path} from {len(entries)} weekly files")
        append_log(log_path, "RESET", "database rebuilt from scratch")
        n_ok, n_failed = process_entries(entries, db_path, log_path, session, batch_size)

    rows = pq.ParquetFile(db_path).metadata.num_rows if db_path.exists() else 0
    append_log(log_path, "DONE", "mode=init", f"processed={n_ok}", f"failed={n_failed}", f"rows={rows}")
    return db_path
