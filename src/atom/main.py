"""Build or update the opendata database."""

from pathlib import Path

from .folder import create_data_folders, init_log_files
from .init_db import DB_NAME, init_db
from .update_db import update_db


def build_or_update(base_path: str | Path, batch_size: int = 20) -> Path:
    """Create the data folders and logs, then build or update opendata.parquet.

    If data/opendata/opendata.parquet doesn't exist the database is built from
    every weekly file in the feed; otherwise only new files are merged into it.
    Returns the database path.
    """
    data_dir = create_data_folders(base_path)
    init_log_files(base_path)
    if (data_dir / "opendata" / DB_NAME).exists():
        return update_db(data_dir, batch_size)
    return init_db(data_dir, batch_size)
