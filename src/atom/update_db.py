"""Update an existing opendata.parquet with the weekly files not processed yet."""

from pathlib import Path

import pyarrow.parquet as pq
import requests

from .fetch import list_weekly_entries
from .folder import append_log, read_processed
from .init_db import DB_NAME, LOG_NAME, process_entries


def update_db(data_dir: str | Path, batch_size: int = 20) -> Path:
    """Merge every weekly file of the feed that the log doesn't mark PROCESSED.

    Files are tracked by resource id, so a second snapshot of the same week
    (same title, new resource) is picked up too.
    """
    opendata_dir = Path(data_dir) / "opendata"
    db_path = opendata_dir / DB_NAME
    log_path = opendata_dir / LOG_NAME
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} does not exist; use init_db instead")

    processed = read_processed(log_path)
    with requests.Session() as session:
        entries = list_weekly_entries(session)
        pending = [e for e in entries if e.resource_id not in processed]
        print(f"{len(pending)} new weekly files out of {len(entries)} in the feed")
        n_ok, n_failed = process_entries(pending, db_path, log_path, session, batch_size)

    rows = pq.ParquetFile(db_path).metadata.num_rows
    append_log(log_path, "DONE", "mode=update", f"processed={n_ok}", f"failed={n_failed}", f"rows={rows}")
    return db_path
