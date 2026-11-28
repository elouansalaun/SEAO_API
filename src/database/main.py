"""Build a Parquet database of SEAO notice details from a filter on the
open-data database.

    filter_tenders(opendata.parquet)  ->  notice uuids  ->  SEAOAvisClient.get_avis_full
                                      ->  data/custom/filtered_avis[_<suffix>].parquet

The notice uuid of an open-data row is the ``ItemId`` of its notice URL, in
``tender.documents[].url``
(``https://www.seao.ca/OpportunityPublication/avisconsultes.aspx?ItemId=<uuid>``).
It is not ``source_resource_id``: that is the id of the weekly open-data
file the row came from, shared by thousands of rows, and unknown to the
avis API.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .filter import filter_tenders

DATABASE_PATH = "./"
OPENDATA_REL_PATH = Path("data") / "opendata" / "opendata.parquet"
FILTERED_AVIS_DB_NAME = "filtered_avis.parquet"
CUSTOM_LOG_NAME = "log.txt"

# Rough time one notice takes (3 to 5 requests), used for the first estimate
# before any notice has been fetched. Measured on 2026-11-27: ~1.4 s.
_FIRST_GUESS_SECONDS_PER_AVIS = 1.5

_ITEM_ID_RE = re.compile(r"[?&]ItemId=([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})")


def avis_uuids(df: pd.DataFrame) -> dict[str, list[str]]:
    """Notice uuids of the open-data rows in ``df``, in order of first
    appearance: ``{uuid: [ocid, ...]}``. A notice that appears in several
    releases (rows) is listed once, with every ocid it was found in.

    Rows whose ``tender.documents`` hold no SEAO notice URL are skipped."""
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
    from src.api.main import suffixed_name

    stem, ext = FILTERED_AVIS_DB_NAME.rsplit(".", 1)
    return suffixed_name(stem, suffix, ext)


def fetch_filtered_avis(
    df: pd.DataFrame | str | Path | None = None,
    filters: dict[str, Any] | None = None,
    *,
    match: str = "all",
    base_path: str | Path = DATABASE_PATH,
    suffix: str | None = None,
    delay: float = 1.0,
    **filter_kwargs: Any,
) -> Path:
    """Filter the open-data database, fetch the details of every matching
    notice from the avis API, and write them to
    ``<base_path>/data/custom/filtered_avis[_<suffix>].parquet``.

    Args:
        df: the open-data DataFrame, or the path of a Parquet file. ``None``
            reads ``<base_path>/data/opendata/opendata.parquet``. With no
            filters, ``df`` is used as is, so a DataFrame already filtered
            with ``filter_tenders`` works too.
        filters, match, **filter_kwargs: passed to ``filter_tenders``
            (e.g. ``title_contains=[...]``, ``buyer_contains="montreal"``).
        suffix: writes ``filtered_avis_<suffix>.parquet``, so several
            databases can be kept side by side. A file is replaced only by
            a run with the same suffix.
        delay: seconds to wait between two notices (1 s by default, so the
            API is not called too fast). Each notice takes 3 to 5 requests,
            and the client retries HTTP 429 with backoff.

    Notices are fetched one at a time. Progress is printed after each
    notice, with the elapsed time and an estimate of the time left (the
    average time per notice so far times the notices left).

    The file has one row per notice:
      - ``uuid``, ``ocid`` (the open-data ocid(s), comma-separated),
      - the identity fields (``id``, ``numero``, ``titre``, ``typeAvisId``,
        ``statutAvisId``, ``nomOrganisation``, ``isArchive``,
        ``isContrat``) and the ``type_avis`` / ``statut`` labels,
      - one JSON text column per detail section (``identite``,
        ``consulter``, ``historique``, ``conclusion_contrat``,
        ``resultats_ouverture``, ``information_finale``,
        ``depenses_supplementaires``), null when absent,
      - ``fetched_at`` (UTC) and ``fetch_error`` (null when fetched).

    Ctrl+C stops the run: the notices fetched so far are still written, and
    the log line says ``interrupted=True``.

    Logging, in data/custom/log.txt:
        FAILED        <uuid>  <error>    (one per notice that could not be fetched)
        FILTER_AVIS   filters=<json>  match=...  rows=N  avis=N  fetched=N
                      failed=N  interrupted=...  duration=...  file=<name>

    Returns the path of the Parquet file.
    """
    from src.api.main import AVIS_SECTIONS, avis_record
    from src.api.seao_avis_client import SEAOAvisClient
    from src.atom.folder import append_log, create_data_folders, init_log_files

    out_name = filtered_avis_file_name(suffix)  # ValueError on a bad suffix, before any work
    if delay < 0:
        raise ValueError("delay must be >= 0")

    # 1. Filter
    if df is None:
        df = Path(base_path) / OPENDATA_REL_PATH
    if isinstance(df, (str, Path)):
        print(f"Reading {df} ...")
        df = pd.read_parquet(df)
    if filters or filter_kwargs:
        df = filter_tenders(df, filters, match=match, **filter_kwargs)
    uuids = avis_uuids(df)
    total = len(uuids)

    data_dir = create_data_folders(base_path)
    init_log_files(base_path)
    out_path = data_dir / "custom" / out_name
    log_path = data_dir / "custom" / CUSTOM_LOG_NAME

    first_guess = total * (_FIRST_GUESS_SECONDS_PER_AVIS + delay)
    print(
        f"{len(df)} open-data rows match -> {total} unique notices to fetch "
        f"(delay {delay:g} s). Estimated duration: ~{_fmt_duration(first_guess)}"
        + (f", done around {_clock(first_guess)}" if total else "")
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
                print(
                    f"[{i}/{total} {i / total:6.1%}] elapsed {_fmt_duration(elapsed)}"
                    f" | left ~{_fmt_duration(left)} (done ~{_clock(left)})"
                    f" | {uuid} {_shorten(status, 70)}"
                )
    except KeyboardInterrupt:
        interrupted = True
        print(f"\nInterrupted: writing the {len(records)} notices fetched so far.")
    duration = time.monotonic() - start

    # 3. Parquet, with the same columns whatever the notices hold
    columns = [
        "uuid", "ocid", "id", "numero", "titre", "typeAvisId", "statutAvisId",
        "nomOrganisation", "isArchive", "isContrat", "type_avis", "statut",
        *AVIS_SECTIONS, "fetched_at", "fetch_error",
    ]
    out = pd.DataFrame.from_records(records, columns=columns)
    for col in ("id", "typeAvisId", "statutAvisId"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
    for col in ("isArchive", "isContrat"):
        out[col] = out[col].astype("boolean")
    out["fetched_at"] = pd.to_datetime(out["fetched_at"], utc=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")
    out.to_parquet(tmp_path, index=False, compression="zstd")
    tmp_path.replace(out_path)  # never leave a half-written file

    # 4. Log
    from src.api.main import _jsonable

    for uuid, err in errors.items():
        append_log(log_path, "FAILED", uuid, err)
    append_log(
        log_path, "FILTER_AVIS",
        f"filters={json.dumps(_jsonable({**(filters or {}), **filter_kwargs}), ensure_ascii=False, sort_keys=True)}",
        f"match={match}", f"rows={len(df)}", f"avis={total}",
        f"fetched={len(records) - len(errors)}", f"failed={len(errors)}",
        f"interrupted={interrupted}", f"duration={_fmt_duration(duration)}",
        f"file={out_path.name}",
    )
    print(
        f"{len(records) - len(errors)}/{total} notices fetched in {_fmt_duration(duration)}"
        f" (failed: {len(errors)}) -> {out_path}"
    )
    return out_path


# ---------------------------------------------------------------- CLI parsing

_RUN_OPTS = {"suffix": str, "delay": float, "match": str, "source": str}


def parse_filter_cli(args: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Turn ``key=value`` command-line arguments into
    ``(filter_kwargs, run_options)`` for ``fetch_filtered_avis``.

    Filter keys are the ``filter_tenders`` keyword names (``title_contains``,
    ``buyer_contains``, ``procurement_method``, ``award_amount_min``, ...).
    A dotted path is accepted too: ``tender.items.classification.id_startswith=7612``.
    Values are comma-separated lists, except for ``*_regex`` keys, whose
    value is kept whole (a regex may hold commas); repeat a ``_regex`` key to
    give several patterns. ``*_min`` / ``*_max`` values that are numbers
    become numbers (dates stay strings), ``*_exists`` values become booleans.

    Run options: ``suffix=...``, ``delay=1``, ``match=all|any``, and
    ``source=<path>`` (open-data Parquet file to filter instead of
    data/opendata/opendata.parquet).
    """
    filters: dict[str, Any] = {}
    opts: dict[str, Any] = {}
    for arg in args:
        if "=" not in arg:
            raise ValueError(f"expected key=value, got {arg!r}")
        key, value = (s.strip() for s in arg.split("=", 1))
        if key in _RUN_OPTS:
            opts[key] = _RUN_OPTS[key](value)
            continue
        key = key.replace(".", "__")
        if key.endswith("_regex"):
            try:
                re.compile(value)
            except re.error as exc:
                raise ValueError(
                    f"Invalid regex for {key}: {exc}\n  received: {value}\n"
                    "  If characters are missing (e.g. '!'), the shell changed it: "
                    "put the whole key=value in single quotes, not double quotes."
                ) from None
            filters.setdefault(key, []).append(value)
            continue
        values = [v.strip() for v in value.split(",") if v.strip()]
        if key.endswith("_exists"):
            filters[key] = value.lower() in ("1", "true", "yes", "y", "oui")
        elif key.endswith(("_min", "_max")):
            filters[key] = _number_or_str(value)
        else:
            previous = filters.get(key, [])
            filters[key] = [*previous, *values]
    # A single value is the same as a list of one for filter_tenders; keep it readable in the log.
    filters = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in filters.items()}
    return filters, opts


# ------------------------------------------------------------------- helpers

def _number_or_str(value: str) -> Any:
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


def _fmt_duration(seconds: float) -> str:
    """``1:02:03`` / ``4:05`` style duration."""
    seconds = int(round(max(seconds, 0)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _clock(seconds_from_now: float) -> str:
    """Local wall-clock time in ``seconds_from_now``, e.g. ``21:45``."""
    return (datetime.now() + timedelta(seconds=seconds_from_now)).strftime("%H:%M")


def _shorten(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"
