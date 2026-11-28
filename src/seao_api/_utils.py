"""Small helpers: run logs, file names, atomic Parquet writes, durations."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd


# ------------------------------------------------------------------ run logs
#
# Each data folder has a ``log.txt``: a ``Created: <timestamp>`` header, then
# one tab-separated event per line, ``<utc timestamp>\t<EVENT>\t<field>...``.
#
# opendata/log.txt (written by seao_api.opendata):
#   PROCESSED  <resource_id>  <file title>  <n releases>
#   FAILED     <resource_id>  <file title>  <error>
#   RESET      database rebuilt from scratch
#   DONE       mode=init|update  processed=N  failed=N  rows=N
# A RESET line forgets every PROCESSED line written before it.
#
# <output_dir>/log.txt (written by the save_* functions):
#   OPEN_SEARCH  criteria=<json>  found=N  fetched=N  failed=N  capped=...  file=<name>
#   AVIS         <uuid>  numero=...  sections=<a,b,...>  file=<name>
#   FILTER_AVIS  filters=<json>  match=...  rows=N  avis=N  fetched=N  failed=N
#                interrupted=...  duration=...  file=<name>
#   FAILED       <uuid>  <error>


def now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def append_log(log_path: str | os.PathLike[str], *fields: object) -> None:
    """Append one timestamped, tab-separated event line to ``log_path``
    (created with a ``Created:`` header if missing or empty)."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    clean = [str(f).replace("\t", " ").replace("\n", " ") for f in fields]
    with open(log_path, "a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write(f"Created: {now_iso()}\n")
        f.write("\t".join([now_iso(), *clean]) + "\n")


def read_processed(log_path: str | os.PathLike[str]) -> set[str]:
    """Resource ids marked ``PROCESSED`` since the last ``RESET``."""
    log_path = Path(log_path)
    processed: set[str] = set()
    if not log_path.exists():
        return processed
    for line in log_path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        if parts[1] == "RESET":
            processed.clear()
        elif parts[1] == "PROCESSED" and len(parts) >= 3:
            processed.add(parts[2])
    return processed


# ---------------------------------------------------------------- file names


def suffixed_name(stem: str, suffix: str | None = None, ext: str = "parquet") -> str:
    """``<stem>.<ext>``, or ``<stem>_<suffix>.<ext>`` when a suffix is given.

    Leading and trailing ``_`` of the suffix are removed. A suffix holding a
    path separator or ``:``, or starting with ``.``, raises ``ValueError``.
    """
    if not suffix:
        return f"{stem}.{ext}"
    suffix = suffix.strip().strip("_")
    if not suffix or any(c in suffix for c in "/\\:") or suffix.startswith("."):
        raise ValueError(f"invalid suffix {suffix!r}: it must be a plain file-name part")
    return f"{stem}_{suffix}.{ext}"


def write_parquet_atomic(df: pd.DataFrame, path: Path) -> Path:
    """Write ``df`` to ``path`` through a temporary file, so a crash never
    leaves a half-written file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    df.to_parquet(tmp_path, index=False, compression="zstd")
    tmp_path.replace(path)
    return path


# ------------------------------------------------------------- DataFrames


def _loads(cell: Any) -> Any:
    if isinstance(cell, float) and cell != cell:  # NaN: a missing value (pandas >= 3)
        return None
    if isinstance(cell, str) and cell[:1] in ("{", "["):
        try:
            return json.loads(cell)
        except ValueError:
            return cell
    return cell


def _is_json_column(series: pd.Series) -> bool:
    from pandas.api.types import is_object_dtype, is_string_dtype

    if not (is_object_dtype(series.dtype) or is_string_dtype(series.dtype)):
        return False
    first = series.dropna()
    first = first.iloc[0] if len(first) else None
    return isinstance(first, str) and first[:1] in ("{", "[")


def decode_json(df: pd.DataFrame, columns: Iterable[str] | None = None) -> pd.DataFrame:
    """Return a copy of ``df`` whose JSON text columns are parsed into Python
    objects (dicts and lists).

    seao_api stores nested data as JSON text (open-data columns such as
    ``tender`` or ``awards``; notice sections such as ``consulter``). By
    default every column whose first non-null value looks like JSON is
    decoded; pass ``columns`` to choose. Decoding is slow on millions of
    rows: filter first.

    Example::

        df = seao_api.decode_json(seao_api.fetch_avis(uuid))
        df.loc[0, "consulter"]["avisResumeInformation"]["datePublicationUtc"]
    """
    out = df.copy()
    cols = list(columns) if columns is not None else [c for c in out.columns if _is_json_column(out[c])]
    for c in cols:
        out[c] = out[c].astype(object).map(_loads)
    return out


# ------------------------------------------------------------------- misc


def jsonable(value: Any) -> Any:
    """Make criteria JSON-friendly for the logs (tuples/sets -> lists, callables -> repr)."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in value]
    if callable(value):
        return repr(value)
    return value


def fmt_duration(seconds: float) -> str:
    """``1:02:03`` / ``4:05`` style duration."""
    seconds = int(round(max(seconds, 0)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def clock(seconds_from_now: float) -> str:
    """Local wall-clock time in ``seconds_from_now``, e.g. ``21:45``."""
    return (datetime.now() + timedelta(seconds=seconds_from_now)).strftime("%H:%M")


def shorten(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def log_to_console(level: int | str = logging.INFO) -> None:
    """Print seao_api progress messages to the console (stderr).

    The library logs through the standard :mod:`logging` module under the
    ``seao_api`` logger and prints nothing by default. Call this once in a
    script or notebook to see progress::

        import seao_api
        seao_api.log_to_console()          # INFO: progress of long runs
        seao_api.log_to_console("DEBUG")   # more detail
    """
    lib_logger = logging.getLogger("seao_api")
    lib_logger.setLevel(level)
    if not any(getattr(h, "_seao_console", False) for h in lib_logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler._seao_console = True  # type: ignore[attr-defined]
        lib_logger.addHandler(handler)
