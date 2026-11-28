import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATABASE_PATH = "./"

OPEN_TENDER_DB_NAME = "open_tender.parquet"
CUSTOM_LOG_NAME = "log.txt"

# Detail sections stored as JSON text columns (see src/api/seao_avis_client.py).
AVIS_SECTIONS = (
    "identite", "consulter", "historique",
    "conclusion_contrat", "resultats_ouverture", "information_finale",
    "depenses_supplementaires",
)


def fetch_open_tenders(
    base_path: str | Path = DATABASE_PATH,
    max_workers: int = 4,
    requests_per_second: float = 2.0,
    suffix: str | None = None,
    **criteria: Any,
) -> Path:
    """Search SEAO for open tenders, fetch every notice's details, and write
    them to <base_path>/data/custom/open_tender.parquet.

    1. ``SEAOClient.open_tenders(**criteria)`` finds the notices. Criteria are
       the arguments of ``SEAOClient.search`` / ``open_tenders``, e.g.
       ``any_words=[...]``, ``search_in_documents=True``, ``regions=[6]``,
       ``categories=[21]``, ``buyer_ids=[...]``, ``open_on=""``. With no
       criteria every open tender is returned.
    2. ``SEAOAvisClient.get_avis_full(uuid)`` fetches the details of each
       notice (3 requests per notice), ``max_workers`` notices at a time.
       All workers share one limit of ``requests_per_second``: SEAO answers
       HTTP 429 when called too fast. A 429 is retried with backoff by the
       client. At 2 requests/s, every open tender (~1,630) takes ~40 min.
    3. The file is replaced on each run: it always holds the result of the
       latest search. One row per notice:
         - every field of the search result row (uuid, numero, titre,
           dateFermetureUtc, typeAvisId, regionIds, ...),
         - ``type_avis``, ``statut``, ``categorie``, ``regions``: labels,
         - one JSON text column per detail section (``identite``,
           ``consulter``, ``historique``, and the tab sections when SEAO
           shows them), null when absent,
         - ``fetched_at`` (UTC) and ``fetch_error`` (null when the details
           were fetched).
    4. One ``OPEN_SEARCH`` line is added to data/custom/log.txt with the
       criteria and the counts, plus one ``FAILED`` line per notice whose
       details could not be fetched.

    ``suffix`` writes to ``open_tender_<suffix>.parquet`` instead, so several
    searches can be kept side by side (each file is replaced only by a run
    with the same suffix).

    Returns the path of the Parquet file.
    """
    import pandas as pd

    from src.api.seao_avis_client import RateLimiter, SEAOAvisClient
    from src.api.seao_search_client import SEAOClient
    from src.api.seao_search_fields import SEAOFieldsClient
    from src.atom.folder import append_log, create_data_folders, init_log_files

    data_dir = create_data_folders(base_path)
    init_log_files(base_path)
    out_path = data_dir / "custom" / open_tender_file_name(suffix)
    log_path = data_dir / "custom" / CUSTOM_LOG_NAME

    # 1. Search
    with SEAOClient() as search_client:
        search = search_client.open_tenders(**criteria)
    rows: list[dict[str, Any]] = search.get("results") or []
    capped = bool(search.get("depassementLimitResultats"))

    with SEAOFieldsClient() as fields:
        types, statuses = fields.notice_types(), fields.all_statuses()
        categories, regions = fields.categories(), fields.regions()

    # 2. Details, in parallel. requests.Session is not guaranteed thread-safe,
    # so each worker thread gets its own client.
    local = threading.local()
    clients: list[SEAOAvisClient] = []
    clients_lock = threading.Lock()
    limiter = RateLimiter(requests_per_second)

    def fetch(uuid: str) -> dict[str, Any]:
        if not hasattr(local, "client"):
            local.client = SEAOAvisClient(rate_limiter=limiter)
            with clients_lock:
                clients.append(local.client)
        return local.client.get_avis_full(uuid)

    details: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(fetch, r["uuid"]): r["uuid"] for r in rows}
            for i, fut in enumerate(as_completed(futures), 1):
                uuid = futures[fut]
                try:
                    details[uuid] = fut.result()
                except Exception as exc:  # one notice failing must not stop the run
                    errors[uuid] = f"{type(exc).__name__}: {exc}"
                if i % 100 == 0 or i == len(futures):
                    print(f"details: {i}/{len(futures)}  (failed: {len(errors)})")
    finally:
        for c in clients:
            c.close()

    # 3. Parquet
    fetched_at = pd.Timestamp(datetime.now(tz=timezone.utc))
    records = []
    for r in rows:
        d = details.get(r["uuid"]) or {}
        records.append({
            **r,
            "type_avis": types.get(r.get("typeAvisId")),
            "statut": statuses.get(r.get("statutAvisId")),
            "categorie": categories.get(r.get("categorieId")),
            "regions": [regions.get(i, str(i)) for i in r.get("regionIds") or []],
            **{s: (json.dumps(d[s], ensure_ascii=False) if d.get(s) is not None else None)
               for s in AVIS_SECTIONS},
            "fetched_at": fetched_at,
            "fetch_error": errors.get(r["uuid"]),
        })
    df = pd.DataFrame.from_records(records)
    for col in df.columns:
        if col.endswith("Utc"):
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    tmp_path = out_path.with_suffix(".parquet.tmp")
    df.to_parquet(tmp_path, index=False, compression="zstd")
    tmp_path.replace(out_path)  # never leave a half-written file

    # 4. Log
    for uuid, err in errors.items():
        append_log(log_path, "FAILED", uuid, err)
    append_log(
        log_path, "OPEN_SEARCH",
        f"criteria={json.dumps(_jsonable(criteria), ensure_ascii=False, sort_keys=True)}",
        f"found={len(rows)}", f"fetched={len(details)}", f"failed={len(errors)}",
        f"capped={capped}", f"file={out_path.name}",
    )
    if capped:
        print("Warning: the search hit SEAO's 2,000-result limit; the result is incomplete. "
              "Narrow the criteria (e.g. date range).")
    print(f"{len(rows)} open tenders -> {out_path}  (details failed: {len(errors)})")
    return out_path


def suffixed_name(stem: str, suffix: str | None = None, ext: str = "parquet") -> str:
    """``<stem>.<ext>``, or ``<stem>_<suffix>.<ext>`` when a suffix is given."""
    if not suffix:
        return f"{stem}.{ext}"
    suffix = suffix.strip().strip("_")
    if not suffix or any(c in suffix for c in '/\\:') or suffix.startswith("."):
        raise ValueError(f"invalid suffix {suffix!r}: it must be a plain file-name part")
    return f"{stem}_{suffix}.{ext}"


def open_tender_file_name(suffix: str | None = None) -> str:
    """``open_tender.parquet``, or ``open_tender_<suffix>.parquet``."""
    stem, ext = OPEN_TENDER_DB_NAME.rsplit(".", 1)
    return suffixed_name(stem, suffix, ext)


# --------------------------------------------------------------- CLI parsing

# SEAO query-string name -> SEAOClient.search / open_tenders argument.
_API_TO_KWARG = {
    "flTxtAnyWrds": "any_words", "flTxtAllWrds": "all_words", "flTxtNoWrds": "no_words",
    "statIds": "statuses", "catIds": "categories", "unIds": "subcategories",
    "tpIds": "types", "regIds": "regions",
    "dtePubFrm": "date_pub_from", "dtePubTo": "date_pub_to",
    "dteFermFrm": "date_ferm_from", "dteFermTo": "date_ferm_to",
    "searchDoc": "search_in_documents",
    "selDoIds": "buyer_ids", "selContIds": "contractor_ids",
}
_INT_LISTS = {"statuses", "categories", "subcategories", "types", "regions"}
_STR_LISTS = {"any_words", "all_words", "no_words", "buyer_ids", "contractor_ids"}
_BOOLS = {"search_in_documents", "all_types"}
_STRS = {"date_pub_from", "date_pub_to", "date_ferm_from", "date_ferm_to", "open_on"}
_RUN_OPTS = {"max_workers": int, "requests_per_second": float, "suffix": str}


def parse_cli_criteria(args: list[str]) -> dict[str, Any]:
    """Turn ``key=value`` command-line arguments into keyword arguments for
    ``fetch_open_tenders``.

    Keys are either SEAO query-string names (``regIds``, ``catIds``,
    ``flTxtAnyWrds``, ``dteFermFrm``, ...) or the Python argument names
    (``regions``, ``categories``, ``any_words``, ``open_on``, ``all_types``,
    ``max_workers``, ``requests_per_second``, ``suffix``, ...). Any other key is sent to
    the API as is (``extra``).

    List values are comma-separated: ``regIds=6,13``. Arguments may also be
    joined with ``&`` like a query string (quote it in the shell), and a part
    without ``=`` adds a value to the previous key, so ``"regIds=6&13"`` is
    the same as ``regIds=6,13``.
    """
    raw: dict[str, list[str]] = {}
    last: str | None = None
    for arg in args:
        for part in filter(None, arg.split("&")):
            if "=" in part:
                key, value = part.split("=", 1)
                key = key.strip()
                last = key
                raw.setdefault(key, []).extend(v.strip() for v in value.split(","))
            elif last is not None:
                raw[last].extend(v.strip() for v in part.split(","))
            else:
                raise ValueError(f"expected key=value, got {part!r}")

    criteria: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for key, values in raw.items():
        values = [v for v in values if v != ""] or [""]
        name = _API_TO_KWARG.get(key, key)
        if name in _INT_LISTS:
            criteria[name] = [int(v) for v in values]
        elif name in _STR_LISTS:
            criteria[name] = values
        elif name in _BOOLS:
            criteria[name] = values[-1].lower() in ("1", "true", "yes", "y", "oui")
        elif name in _STRS:
            criteria[name] = values[-1]
        elif name in _RUN_OPTS:
            criteria[name] = _RUN_OPTS[name](values[-1])
        else:
            extra[key] = values if len(values) > 1 else values[0]
    if extra:
        criteria["extra"] = extra
    return criteria


def _jsonable(value: Any) -> Any:
    """Turn criteria into JSON-friendly values for the log (tuples/sets -> lists)."""
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return value

AVIS_IDENTITY_FIELDS = (
    "id", "numero", "titre", "typeAvisId", "statutAvisId",
    "nomOrganisation", "isArchive", "isContrat",
)


def avis_record(uuid: str, avis: dict[str, Any], sections: Any = AVIS_SECTIONS) -> dict[str, Any]:
    """One Parquet row from a ``get_avis_full`` result: ``uuid``, the main
    identity fields, ``type_avis`` / ``statut`` labels, and one JSON text
    column per section in ``sections`` (null when the notice has none)."""
    ident = avis.get("identite") or {}
    return {
        "uuid": uuid,
        **{k: ident.get(k) for k in AVIS_IDENTITY_FIELDS},
        "type_avis": (ident.get("type") or {}).get("descriptionFr"),
        "statut": (ident.get("statut") or {}).get("descriptionFr"),
        **{s: (json.dumps(avis[s], ensure_ascii=False) if avis.get(s) is not None else None)
           for s in sections},
    }


def fetch_avis(
    avis_id: str,
    base_path: str | Path = DATABASE_PATH,
    suffix: str | None = None,
) -> Path:
    """Fetch every detail section of one notice and write it to
    <base_path>/data/custom/<uuid>[_<suffix>].parquet.

    ``avis_id`` is the notice uuid (``uuid`` column of a search result, or
    ``ItemId`` in the page URL). The full consult URL is accepted too:
    ``https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>``.

    ``SEAOAvisClient.get_avis_full`` fetches ``identite``, ``consulter``,
    ``historique`` and every tab SEAO shows for this notice (conclusion de
    contrat, résultats d'ouverture, information finale, dépenses
    supplémentaires).

    The file holds one row:
      - ``uuid`` and the main identity fields (``id``, ``numero``,
        ``titre``, ``typeAvisId``, ``statutAvisId``, ``nomOrganisation``,
        ``isArchive``, ``isContrat``),
      - ``type_avis``, ``statut``: French labels,
      - one JSON text column per fetched section, named after the section,
      - ``fetched_at`` (UTC).
    It is replaced when the same notice is fetched again with the same
    suffix.

    Logging, in data/custom/log.txt:
        AVIS    <uuid>  numero=...  sections=...  file=...
        FAILED  <uuid>  <error>     (then the error is raised; no file is written)

    Returns the path of the Parquet file.
    """
    import pandas as pd

    from src.api.seao_avis_client import SEAOAvisClient
    from src.atom.folder import append_log, create_data_folders, init_log_files

    uuid = SEAOAvisClient.extract_uuid(avis_id)  # ValueError if it is not a uuid / consult URL
    out_name = suffixed_name(uuid, suffix)       # ValueError on a bad suffix, before any request

    data_dir = create_data_folders(base_path)
    init_log_files(base_path)
    out_path = data_dir / "custom" / out_name
    log_path = data_dir / "custom" / CUSTOM_LOG_NAME

    try:
        with SEAOAvisClient() as client:
            avis = client.get_avis_full(uuid)
    except Exception as exc:
        append_log(log_path, "FAILED", uuid, f"{type(exc).__name__}: {exc}")
        raise

    sections = [k for k in avis if k != "uuid"]
    record = avis_record(uuid, avis, sections)
    record["fetched_at"] = pd.Timestamp(datetime.now(tz=timezone.utc))

    df = pd.DataFrame([record])
    tmp_path = out_path.with_suffix(".parquet.tmp")
    df.to_parquet(tmp_path, index=False, compression="zstd")
    tmp_path.replace(out_path)  # never leave a half-written file

    append_log(
        log_path, "AVIS", uuid,
        f"numero={record['numero']}", f"sections={','.join(sections)}", f"file={out_path.name}",
    )
    print(f"{record['numero']} - {record['titre']} -> {out_path}")
    return out_path