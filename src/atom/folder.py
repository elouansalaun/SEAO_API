from datetime import datetime, timezone
from pathlib import Path


def create_data_folders(path: str | Path) -> Path:
    """Create the data folder structure inside `path` if it doesn't exist.

    Resulting structure:
        <path>/data/
        <path>/data/custom/
        <path>/data/opendata/

    Returns the path to the "data" folder.
    """
    data_dir = Path(path) / "data"
    for sub in ("custom", "opendata"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    return data_dir


def init_log_files(path: str | Path, log_name: str = "log.txt") -> list[Path]:
    """Create a log file in each empty data sub-folder (custom, opendata).

    For each of <path>/data/custom and <path>/data/opendata, if the folder
    exists and is empty (ignoring macOS ".DS_Store"), a log file named
    `log_name` is created with the creation date on its first line.

    Returns the list of log files that were created.
    """
    data_dir = Path(path) / "data"
    created = []
    for sub in ("custom", "opendata"):
        folder = data_dir / sub
        if not folder.is_dir():
            continue
        if any(f.name != ".DS_Store" for f in folder.iterdir()):
            continue
        log_file = folder / log_name
        log_file.write_text(f"Created: {datetime.now(tz=timezone.utc).isoformat(timespec='seconds')}\n", encoding="utf-8")
        created.append(log_file)
    return created


# --- Log helpers -------------------------------------------------------------
# Log format (one event per line, tab-separated, after the "Created:" header):
#   <utc timestamp>  PROCESSED  <resource_id>  <file title>  <n releases>
#   <utc timestamp>  FAILED     <resource_id>  <file title>  <error>
#   <utc timestamp>  RESET      database rebuilt from scratch
#   <utc timestamp>  DONE       mode=...  processed=...  failed=...  rows=...
# A RESET line forgets every PROCESSED line written before it.
#
# data/custom/log.txt (written by src.api.main.fetch_open_tenders and src.api.main.fetch_avis):
#   <utc timestamp>  FAILED       <avis uuid>  <error>
#   <utc timestamp>  OPEN_SEARCH  criteria=<json>  found=N  fetched=N  failed=N  capped=True|False  file=<name>
#   <utc timestamp>  AVIS         <avis uuid>  numero=...  sections=<a,b,...>  file=<name>
#
# data/custom/log.txt (written by src.database.main.fetch_filtered_avis):
#   <utc timestamp>  FILTER_AVIS  filters=<json>  match=...  rows=N  avis=N  fetched=N  failed=N  interrupted=...  duration=...  file=<name>


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def append_log(log_path: str | Path, *fields: object) -> None:
    """Append one timestamped, tab-separated event line to the log file."""
    log_path = Path(log_path)
    clean = [str(f).replace("\t", " ").replace("\n", " ") for f in fields]
    with open(log_path, "a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write(f"Created: {_now()}\n")
        f.write("\t".join([_now(), *clean]) + "\n")


def read_processed(log_path: str | Path) -> set[str]:
    """Return the resource ids marked PROCESSED since the last RESET."""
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
