"""Live SEAO data: open tenders and single notices.

Each task comes in two forms:

* ``fetch_*`` returns a :class:`pandas.DataFrame` and writes **nothing** to disk;
* ``save_*`` does the same work, then writes a Parquet file in the output
  folder (``./seao_data`` by default, see :mod:`seao_api.config`) and adds a
  line to its ``log.txt``. It returns the file path.

The detail sections of a notice are stored as JSON text columns (one column
per section); :func:`seao_api.decode_json` turns them back into Python objects.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from . import config
from ._http import RateLimiter, shared_rate_limiter
from ._utils import append_log, jsonable, suffixed_name, write_parquet_atomic
from .clients.avis import SEAOAvisClient, extract_uuid
from .clients.fields import SEAOFieldsClient
from .clients.search import MAX_RESULTS_PER_REQUEST, SEAOSearchClient
from .exceptions import ResultLimitWarning

logger = logging.getLogger(__name__)

OPEN_TENDER_DB_NAME = "open_tender.parquet"

#: Detail sections stored as JSON text columns.
AVIS_SECTIONS = (
    "identite", "consulter", "historique",
    "conclusion_contrat", "resultats_ouverture", "information_finale",
    "depenses_supplementaires",
)

#: Fields of ``identite`` copied as plain columns.
AVIS_IDENTITY_FIELDS = (
    "id", "numero", "titre", "typeAvisId", "statutAvisId",
    "nomOrganisation", "isArchive", "isContrat",
)


# ----------------------------------------------------------------- notices


def avis_record(uuid: str, avis: dict[str, Any], sections: Any = AVIS_SECTIONS) -> dict[str, Any]:
    """One table row from a :meth:`SEAOAvisClient.get_avis_full` result:
    ``uuid``, the main identity fields, the ``type_avis`` / ``statut``
    labels, and one JSON text column per section in ``sections`` (null when
    the notice has none)."""
    ident = avis.get("identite") or {}
    return {
        "uuid": uuid,
        **{k: ident.get(k) for k in AVIS_IDENTITY_FIELDS},
        "type_avis": (ident.get("type") or {}).get("descriptionFr"),
        "statut": (ident.get("statut") or {}).get("descriptionFr"),
        **{
            s: (json.dumps(avis[s], ensure_ascii=False) if avis.get(s) is not None else None)
            for s in sections
        },
    }


def fetch_avis(avis_id: str) -> pd.DataFrame:
    """Fetch every public section of one notice and return it as a one-row
    DataFrame. Nothing is written to disk.

    Args:
        avis_id: the notice UUID (``uuid`` column of a search result, or
            ``ItemId`` in the page URL), or the full notice URL. The numeric
            ``id`` and the ``numero`` are not accepted.

    Columns: ``uuid``; ``id``, ``numero``, ``titre``, ``typeAvisId``,
    ``statutAvisId``, ``nomOrganisation``, ``isArchive``, ``isContrat``;
    ``type_avis``, ``statut`` (French labels); one JSON text column per
    section SEAO shows for this notice (``identite``, ``consulter``,
    ``historique``, and the result tabs when they exist); ``fetched_at``.

    For the parsed payload as a dict instead, use
    ``SEAOAvisClient().get_avis_full(avis_id)``.

    Raises:
        ValueError: ``avis_id`` is not a UUID or a notice URL.
        AvisNotFoundError: SEAO does not know this UUID.
    """
    uuid = extract_uuid(avis_id)
    with SEAOAvisClient() as client:
        avis = client.get_avis_full(uuid)
    record = avis_record(uuid, avis, [k for k in avis if k != "uuid"])
    record["fetched_at"] = pd.Timestamp(datetime.now(tz=timezone.utc))
    return pd.DataFrame([record])


def save_avis(
    avis_id: str,
    *,
    suffix: str | None = None,
    output_dir: str | os.PathLike[str] | None = None,
) -> Path:
    """Fetch one notice like :func:`fetch_avis` and write it to
    ``<output_dir>/<uuid>[_<suffix>].parquet``.

    The file is replaced when the same notice is saved again with the same
    suffix; use a suffix to keep several versions (e.g. before and after an
    addendum). An ``AVIS`` line is added to ``<output_dir>/log.txt``; on
    failure a ``FAILED`` line is logged, the error is raised and no file is
    written. Returns the file path.
    """
    uuid = extract_uuid(avis_id)          # ValueError before any request
    out_name = suffixed_name(uuid, suffix)  # ValueError on a bad suffix
    out_dir = config.ensure_output_dir(output_dir)
    log_path = out_dir / config.LOG_NAME
    try:
        df = fetch_avis(uuid)
    except Exception as exc:
        append_log(log_path, "FAILED", uuid, f"{type(exc).__name__}: {exc}")
        raise
    out_path = write_parquet_atomic(df, out_dir / out_name)
    row = df.iloc[0]
    sections = [c for c in df.columns if c in AVIS_SECTIONS and row[c] is not None]
    append_log(
        log_path, "AVIS", uuid,
        f"numero={row['numero']}", f"sections={','.join(sections)}", f"file={out_path.name}",
    )
    logger.info("%s - %s -> %s", row["numero"], row["titre"], out_path)
    return out_path


# ------------------------------------------------------------ open tenders


def open_tender_file_name(suffix: str | None = None) -> str:
    """``open_tender.parquet``, or ``open_tender_<suffix>.parquet``."""
    stem, ext = OPEN_TENDER_DB_NAME.rsplit(".", 1)
    return suffixed_name(stem, suffix, ext)


def fetch_open_tenders(
    *,
    details: bool = True,
    max_workers: int = 4,
    requests_per_second: float | None = None,
    **criteria: Any,
) -> pd.DataFrame:
    """Search SEAO for open tenders and return them as a DataFrame (one row
    per notice). Nothing is written to disk.

    "Open" follows SEAO's home page: status *Publié*, the public notice
    types, and a closing date today or later. Criteria you pass are added
    to these, and can override them (``statuses=...``, ``types=...``,
    ``open_on="2026-12-01"``, ``open_on=""``, ``all_types=True``).

    Args:
        details: also fetch the full detail of each notice (3 or more
            requests per notice). ``False`` returns only the search rows:
            one request in total, much faster.
        max_workers: notices fetched in parallel.
        requests_per_second: request rate shared by the workers. ``None``
            uses the process-wide limit (2/s unless configured).
        **criteria: arguments of :meth:`SEAOSearchClient.search` /
            :meth:`~SEAOSearchClient.open_tenders`: ``any_words``,
            ``all_words``, ``no_words``, ``regions``, ``categories``,
            ``subcategories``, ``types``, ``statuses``, ``date_pub_from``,
            ``buyer_ids``, ``search_in_documents``, ``open_on``,
            ``all_types``, ``extra={...}``.

    Columns: every field of the search row (``uuid``, ``numero``,
    ``titre``, ``nomDonneurOuvrage``, ``dateFermetureUtc``, ...; ``*Utc``
    columns as UTC timestamps), the labels ``type_avis``, ``statut``,
    ``categorie``, ``regions``, and with ``details=True`` one JSON text
    column per detail section plus ``fetched_at`` and ``fetch_error``.

    A search returns at most 2,000 notices. When it hits that cap a
    :class:`~seao_api.exceptions.ResultLimitWarning` is emitted: narrow the
    criteria (region, category, date range).
    """
    df, meta = _collect_open_tenders(criteria, details, max_workers, requests_per_second)
    if meta["capped"]:
        _warn_capped(stacklevel=3)
    return df


def save_open_tenders(
    *,
    suffix: str | None = None,
    output_dir: str | os.PathLike[str] | None = None,
    details: bool = True,
    max_workers: int = 4,
    requests_per_second: float | None = None,
    **criteria: Any,
) -> Path:
    """Run :func:`fetch_open_tenders` and write the result to
    ``<output_dir>/open_tender[_<suffix>].parquet``.

    The file is **replaced** by the next run with the same suffix, so it
    always holds the latest result of that search; use suffixes to keep
    several searches side by side. An ``OPEN_SEARCH`` line (criteria and
    counts) is added to ``<output_dir>/log.txt``, plus one ``FAILED`` line
    per notice whose details could not be fetched. Returns the file path.
    """
    out_name = open_tender_file_name(suffix)  # ValueError before any request
    df, meta = _collect_open_tenders(criteria, details, max_workers, requests_per_second)
    out_dir = config.ensure_output_dir(output_dir)
    out_path = write_parquet_atomic(df, out_dir / out_name)

    log_path = out_dir / config.LOG_NAME
    for uuid, err in meta["errors"].items():
        append_log(log_path, "FAILED", uuid, err)
    append_log(
        log_path, "OPEN_SEARCH",
        f"criteria={json.dumps(jsonable(criteria), ensure_ascii=False, sort_keys=True)}",
        f"found={meta['found']}", f"fetched={meta['fetched']}", f"failed={len(meta['errors'])}",
        f"capped={meta['capped']}", f"file={out_path.name}",
    )
    if meta["capped"]:
        _warn_capped(stacklevel=2)
    logger.info(
        "%d open tenders -> %s (details failed: %d)", meta["found"], out_path, len(meta["errors"])
    )
    return out_path


def _collect_open_tenders(
    criteria: dict[str, Any],
    details: bool,
    max_workers: int,
    requests_per_second: float | None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    limiter = RateLimiter(requests_per_second) if requests_per_second else shared_rate_limiter()

    # 1. Search
    with SEAOSearchClient(rate_limiter=limiter) as search_client:
        search = search_client.open_tenders(**criteria)
    rows: list[dict[str, Any]] = search.get("results") or []
    capped = bool(search.get("depassementLimitResultats"))
    logger.info("Search: %d open tenders%s", len(rows), " (capped)" if capped else "")

    with SEAOFieldsClient(rate_limiter=limiter) as fields:
        types, statuses = fields.notice_types(), fields.all_statuses()
        categories, regions = fields.categories(), fields.regions()

    # 2. Details, in parallel. requests.Session is not guaranteed to be
    #    thread-safe, so each worker thread gets its own client; all of them
    #    share one rate limiter.
    detail_by_uuid: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    if details and rows:
        local = threading.local()
        clients: list[SEAOAvisClient] = []
        clients_lock = threading.Lock()

        def fetch(uuid: str) -> dict[str, Any]:
            if not hasattr(local, "client"):
                local.client = SEAOAvisClient(rate_limiter=limiter)
                with clients_lock:
                    clients.append(local.client)
            return local.client.get_avis_full(uuid)

        try:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = {pool.submit(fetch, r["uuid"]): r["uuid"] for r in rows}
                for i, fut in enumerate(as_completed(futures), 1):
                    uuid = futures[fut]
                    try:
                        detail_by_uuid[uuid] = fut.result()
                    except Exception as exc:  # one notice failing must not stop the run
                        errors[uuid] = f"{type(exc).__name__}: {exc}"
                    if i % 50 == 0 or i == len(futures):
                        logger.info("Details: %d/%d (failed: %d)", i, len(futures), len(errors))
        finally:
            for c in clients:
                c.close()

    # 3. Table
    fetched_at = pd.Timestamp(datetime.now(tz=timezone.utc))
    records = []
    for r in rows:
        record = {
            **r,
            "type_avis": types.get(r.get("typeAvisId")),
            "statut": statuses.get(r.get("statutAvisId")),
            "categorie": categories.get(r.get("categorieId")),
            "regions": [regions.get(i, str(i)) for i in r.get("regionIds") or []],
        }
        if details:
            d = detail_by_uuid.get(r["uuid"]) or {}
            record.update({
                s: (json.dumps(d[s], ensure_ascii=False) if d.get(s) is not None else None)
                for s in AVIS_SECTIONS
            })
            record["fetched_at"] = fetched_at
            record["fetch_error"] = errors.get(r["uuid"])
        records.append(record)
    df = pd.DataFrame.from_records(records)
    for col in df.columns:
        if col.endswith("Utc"):
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    meta = {"found": len(rows), "fetched": len(detail_by_uuid), "errors": errors, "capped": capped}
    return df, meta


def _warn_capped(stacklevel: int) -> None:
    warnings.warn(
        f"The search hit SEAO's {MAX_RESULTS_PER_REQUEST:,}-result limit: the result is "
        "incomplete. Narrow the criteria (region, category, date range).",
        ResultLimitWarning,
        stacklevel=stacklevel + 1,
    )
