"""Detailed databases: filter the open data, then fetch the full SEAO detail
of every matching notice.

    open-data rows --filter_tenders--> notice UUIDs --SEAOAvisClient--> one row per notice

The notice UUID of an open-data row is the ``ItemId`` of its notice URL in
``tender.documents[].url``. It is not ``source_resource_id``, which
identifies the weekly file the row came from.

As in :mod:`seao_api.live`, :func:`fetch_filtered_avis` returns a DataFrame
and writes nothing, while :func:`save_filtered_avis` also writes
``<output_dir>/filtered_avis[_<suffix>].parquet`` and a log line.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Union

import pandas as pd
import pyarrow.parquet as pq

from . import config
from ._utils import (
    append_log,
    clock,
    fmt_duration,
    jsonable,
    shorten,
    suffixed_name,
    write_parquet_atomic,
)
from .clients.avis import SEAOAvisClient
from .exceptions import DatabaseNotFoundError
from .filtering import columns_needed, filter_tenders
from .live import AVIS_IDENTITY_FIELDS, AVIS_SECTIONS, avis_record

logger = logging.getLogger(__name__)

FILTERED_AVIS_DB_NAME = "filtered_avis.parquet"

#: Rough time one notice takes (3 to 5 requests at the default rate), used
#: for the first estimate before any notice has been fetched.
_FIRST_GUESS_SECONDS_PER_AVIS = 2.0

_ITEM_ID_RE = re.compile(r"[?&]ItemId=([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})")

#: Columns of the detailed table, whatever the notices hold.
COLUMNS = [
    "uuid", "ocid", *AVIS_IDENTITY_FIELDS, "type_avis", "statut",
    *AVIS_SECTIONS, "fetched_at", "fetch_error",
]

Source = Union[pd.DataFrame, str, os.PathLike, None]


def avis_uuids(df: pd.DataFrame) -> dict[str, list[str]]:
    """Notice UUIDs of the open-data rows in ``df``, in order of first
    appearance, as ``{uuid: [ocid, ...]}``. A notice found in several
    releases (rows) is listed once, with every ocid it was found in.

    Rows whose ``tender.documents`` hold no SEAO notice URL are skipped.
    """
    out: dict[str, list[str]] = {}
    ocids = df["ocid"].to_numpy() if "ocid" in df.columns else [None] * len(df)
    for ocid, tender in zip(ocids, df["tender"].to_numpy()):
        if isinstance(tender, str):
            try:
                tender = json.loads(tender)
            except ValueError:
                continue
        if not isinstance(tender, dict):
            continue
        for doc in tender.get("documents") or []:
            match = _ITEM_ID_RE.search((doc or {}).get("url") or "")
            if match:
                found = out.setdefault(match.group(1).lower(), [])
                if ocid is not None and ocid not in found:
                    found.append(ocid)
    return out


def filtered_avis_file_name(suffix: str | None = None) -> str:
    """``filtered_avis.parquet``, or ``filtered_avis_<suffix>.parquet``."""
    stem, ext = FILTERED_AVIS_DB_NAME.rsplit(".", 1)
    return suffixed_name(stem, suffix, ext)


def fetch_filtered_avis(
    df: Source = None,
    filters: Mapping[str, Any] | None = None,
    *,
    match: str = "all",
    delay: float = 1.0,
    opendata_dir: str | os.PathLike[str] | None = None,
    **filter_kwargs: Any,
) -> pd.DataFrame:
    """Filter the open-data database and fetch the full detail of every
    matching notice. Returns one row per notice; nothing is written to disk.

    Args:
        df: the open-data rows to start from: a DataFrame (for instance one
            already filtered with :func:`filter_tenders`), the path of a
            Parquet file, or ``None`` for the local database (see
            ``opendata_dir``). When reading a file, only the columns the
            filters need are loaded.
        filters, match, **filter_kwargs: passed to :func:`filter_tenders`
            (e.g. ``title_contains=[...]``, ``buyer_contains="montreal"``).
            With no filter, ``df`` is used as is.
        delay: seconds to wait between two notices (1 by default), on top of
            the shared rate limit. Each notice takes 3 to 5 requests.
        opendata_dir: folder of the database when ``df`` is ``None``.

    Notices are fetched one at a time; progress (elapsed time, estimate of
    the time left) is logged at INFO level. A notice that fails does not
    stop the run: its row has only ``uuid``, ``ocid``, ``fetched_at`` and
    ``fetch_error``. Ctrl+C stops the run and returns the notices fetched so
    far.

    Columns: ``uuid``; ``ocid`` (the open-data ocid(s), comma-separated);
    ``id``, ``numero``, ``titre``, ``typeAvisId``, ``statutAvisId``,
    ``nomOrganisation``, ``isArchive``, ``isContrat``; ``type_avis``,
    ``statut``; one JSON text column per detail section (null when the
    notice has none); ``fetched_at``; ``fetch_error``.
    """
    out, _meta = _collect(df, filters, match, delay, opendata_dir, filter_kwargs)
    return out


def save_filtered_avis(
    df: Source = None,
    filters: Mapping[str, Any] | None = None,
    *,
    match: str = "all",
    delay: float = 1.0,
    suffix: str | None = None,
    output_dir: str | os.PathLike[str] | None = None,
    opendata_dir: str | os.PathLike[str] | None = None,
    **filter_kwargs: Any,
) -> Path:
    """Run :func:`fetch_filtered_avis` and write the result to
    ``<output_dir>/filtered_avis[_<suffix>].parquet``.

    The file is replaced by the next run with the same suffix. A
    ``FILTER_AVIS`` line (filters and counts) is added to
    ``<output_dir>/log.txt``, plus one ``FAILED`` line per notice that could
    not be fetched. Interrupted runs (Ctrl+C) still write what was fetched
    and log ``interrupted=True``. Returns the file path.
    """
    out_name = filtered_avis_file_name(suffix)  # ValueError before any work
    out, meta = _collect(df, filters, match, delay, opendata_dir, filter_kwargs)

    out_dir = config.ensure_output_dir(output_dir)
    out_path = write_parquet_atomic(out, out_dir / out_name)
    log_path = out_dir / config.LOG_NAME
    for uuid, err in meta["errors"].items():
        append_log(log_path, "FAILED", uuid, err)
    criteria = jsonable({**(filters or {}), **filter_kwargs})
    append_log(
        log_path, "FILTER_AVIS",
        f"filters={json.dumps(criteria, ensure_ascii=False, sort_keys=True)}",
        f"match={match}", f"rows={meta['rows']}", f"avis={meta['total']}",
        f"fetched={len(out) - len(meta['errors'])}", f"failed={len(meta['errors'])}",
        f"interrupted={meta['interrupted']}", f"duration={fmt_duration(meta['duration'])}",
        f"file={out_path.name}",
    )
    logger.info(
        "%d/%d notices fetched in %s (failed: %d) -> %s",
        len(out) - len(meta["errors"]), meta["total"], fmt_duration(meta["duration"]),
        len(meta["errors"]), out_path,
    )
    return out_path


# ------------------------------------------------------------------ internals


def _load_source(
    df: Source,
    filters: Mapping[str, Any] | None,
    filter_kwargs: dict[str, Any],
    opendata_dir: str | os.PathLike[str] | None,
) -> pd.DataFrame:
    if isinstance(df, pd.DataFrame):
        return df
    path = Path(df) if df is not None else config.opendata_path(opendata_dir)
    if not path.exists():
        raise DatabaseNotFoundError(
            f"No open-data database at {path}. Build it with `seao opendata` or "
            "seao_api.build_or_update(), or pass the path of an existing file."
        )
    schema_names = set(pq.read_schema(path).names)
    wanted = {"ocid", "tender"} | columns_needed(filters, **filter_kwargs)
    # Unknown columns are left out here; filter_tenders then names them in its error.
    columns = sorted(wanted & schema_names)
    logger.info("Reading %s (columns: %s) ...", path, ", ".join(columns))
    return pd.read_parquet(path, columns=columns)


def _collect(
    df: Source,
    filters: Mapping[str, Any] | None,
    match: str,
    delay: float,
    opendata_dir: str | os.PathLike[str] | None,
    filter_kwargs: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if delay < 0:
        raise ValueError("delay must be >= 0")
    if match not in ("all", "any"):
        raise ValueError("match must be 'all' or 'any'")

    # 1. Filter
    rows = _load_source(df, filters, filter_kwargs, opendata_dir)
    if filters or filter_kwargs:
        rows = filter_tenders(rows, filters, match=match, **filter_kwargs)
    uuids = avis_uuids(rows)
    total = len(uuids)
    first_guess = total * (_FIRST_GUESS_SECONDS_PER_AVIS + delay)
    logger.info(
        "%d open-data rows match -> %d unique notices to fetch (delay %g s). "
        "Estimated duration: ~%s%s",
        len(rows), total, delay, fmt_duration(first_guess),
        f", done around {clock(first_guess)}" if total else "",
    )

    # 2. Details, one notice at a time
    records: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    interrupted = False
    start = time.monotonic()
    try:
        with SEAOAvisClient() as client:
            for i, (uuid, ocids) in enumerate(uuids.items(), 1):
                if i > 1 and delay:
                    time.sleep(delay)
                try:
                    record = avis_record(uuid, client.get_avis_full(uuid))
                    status = f"{record['numero']} - {record['titre']}"
                except Exception as exc:  # one notice failing must not stop the run
                    errors[uuid] = f"{type(exc).__name__}: {exc}"
                    record = {"uuid": uuid}
                    status = f"FAILED {errors[uuid]}"
                record["ocid"] = ",".join(ocids) or None
                record["fetched_at"] = pd.Timestamp(datetime.now(tz=timezone.utc))
                record["fetch_error"] = errors.get(uuid)
                records.append(record)

                elapsed = time.monotonic() - start
                left = elapsed / i * (total - i)
                logger.info(
                    "[%d/%d %6.1f%%] elapsed %s | left ~%s (done ~%s) | %s %s",
                    i, total, 100 * i / total, fmt_duration(elapsed), fmt_duration(left),
                    clock(left), uuid, shorten(status, 70),
                )
    except KeyboardInterrupt:
        interrupted = True
        logger.warning("Interrupted: keeping the %d notices fetched so far.", len(records))
    duration = time.monotonic() - start

    # 3. Table, with the same columns whatever the notices hold
    out = pd.DataFrame.from_records(records, columns=COLUMNS)
    for col in ("id", "typeAvisId", "statutAvisId"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
    for col in ("isArchive", "isContrat"):
        out[col] = out[col].astype("boolean")
    out["fetched_at"] = pd.to_datetime(out["fetched_at"], utc=True)

    meta = {
        "rows": len(rows), "total": total, "errors": errors,
        "interrupted": interrupted, "duration": duration,
    }
    return out, meta
