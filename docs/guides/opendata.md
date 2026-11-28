# Open-data database

SEAO publishes its data as weekly open-data files: every notice and contract,
in the [OCDS](https://standard.open-contracting.org/) format (Open
Contracting Data Standard). seao-api downloads these files and merges them
into **one local Parquet file**, `opendata.parquet`, that you can query with
pandas.

Use it for history, statistics and bulk analysis. The files are published
for reuse under the CC BY 4.0 licence ([legal notice](../legal.md#4-licences-of-the-data)),
and downloading them does not load SEAO's own servers. The data lags by up to
a week: for what is open now, use the [live API](live-data.md).

## Build and update

```python
import seao_api as seao
seao.log_to_console()

seao.build_or_update()
```
```bash
seao opendata
```

The same call builds the database the first time and updates it afterwards:

- If `opendata.parquet` does not exist, it is **built** from every weekly file
  in the feed. This is a long run (hundreds of files), and the result takes
  several hundred MB on disk.
- If it exists, only the files **not processed yet** are downloaded and
  merged. Run it weekly, or whenever you need fresh data.

### Where it is stored

By default the database lives in your per-user data folder (for example
`~/Library/Application Support/seao_api/opendata` on macOS), shared by all
your projects. The first build emits a `DataLocationWarning` with the full
path. To choose another folder:

```python
seao.build_or_update(opendata_dir="./seao_data/opendata")    # one call
seao.configure(opendata_dir="/Volumes/Data/seao")             # whole session
```
```bash
seao opendata --opendata-dir ./seao_data/opendata
export SEAO_OPENDATA_DIR=/Volumes/Data/seao
```

All the options are in [Configuration](../configuration.md#where-files-are-written).

## Read

```python
df = seao.read_opendata(["ocid", "date", "tag", "buyer", "tender", "awards"])
```

Once loaded, the full table takes several GB of memory. **Read only the
columns you need.** The nested OCDS objects (`tender`, `awards`, `parties`,
...) are stored as JSON text. Filter them with
[`filter_tenders`](filtering.md), and decode only the rows you keep with
`seao.decode_json(df, columns=[...])`.

Other keyword arguments go to `pandas.read_parquet`, for example a Parquet
filter on a plain column:

```python
recent = seao.read_opendata(["ocid", "date", "tender"],
                            filters=[("source_published", ">=", pd.Timestamp("2026-01-01", tz="UTC"))])
```

The full structure of every column and nested attribute is described in
[Open-data structure](../reference/opendata-structure.md).

### Common recipes

```python
import pandas as pd

# Latest state of each process: its release with the latest date
df["date_utc"] = pd.to_datetime(df["date"], utc=True, format="ISO8601")
latest = df.sort_values("date_utc").groupby("ocid").tail(1)

# Notice UUID of each row, to fetch its detail from the live API
uuids = seao.avis_uuids(latest)          # {uuid: [ocid, ...]}
```

Dates mix UTC (`Z`) and Québec time offsets: always parse them with
`utc=True` before you compare or sort them.

## Data source

SEAO's weekly files are listed in this Atom feed:

```
https://open.canada.ca/data/en/feeds/dataset/d23b2e02-085d-43e5-9e6e-e1d558ebfdd5.atom
```

Each file is an OCDS release package, `{"publishedDate": ..., "releases": [...]}`.
Some details of the feed shape how the code works:

- File titles use two forms, `week_YYYYMMDD_YYYYMMDD.json` and
  `weekly_YYYYMMDD_YYYYMMDD.json`. Entries with any other title are ignored.
- The same title can appear more than once, for example a mid-week snapshot
  followed by a complete one. Each file is therefore identified by its CKAN
  **resource id**, not by its title.
- The feed links to the CKAN resource API, not to the file. The download URL
  is read from the API response.

## How the database is built

1. The feed is read. For a build, every entry is selected; for an update,
   only the entries whose resource id is not marked `PROCESSED` in the log.
2. Entries are handled in batches (20 by default, `batch_size=` /
   `--batch-size`). For each file:
   - it is downloaded into a temporary staging folder next to the database,
   - its releases are converted to an Arrow table and written as a staged
     Parquet file,
   - the JSON file is deleted at once to save disk space.
3. After each batch, the staged files are merged into `opendata.parquet`:
   - only the key columns of every input are read, to decide which row wins
     for each release,
   - every input is then streamed in batches, and only the winning rows are
     written to a temporary file,
   - the temporary file replaces the database in one atomic step, so the
     database is never half-written and never loaded fully in memory.
4. The files of the batch are logged as `PROCESSED`.

**Deduplication.** A release is identified by `(ocid, id)`. When the same
release appears in several weekly files, the row from the file with the
latest `publishedDate` is kept. On a tie, the most recently processed file
wins.

**Interruptions and errors.** An interrupted run keeps every batch merged so
far. A file that fails (network error, invalid JSON, ...) is logged as
`FAILED` and the run continues. Failed files are not marked `PROCESSED`, so
the next run tries them again.

**Rebuilding.** Delete `opendata.parquet` and run `build_or_update()` again.
A full build first writes a `RESET` line to the log, so files processed into
the deleted database are processed again.

## Table schema

Each OCDS release is one row. The file is compressed with zstd.

| Column | Type | Content |
|---|---|---|
| `ocid`, `id`, `date`, `language`, `initiationType` | string | Copied from the release |
| `tag` | list of strings | What the release is about (`tender`, `contract`, `tenderUpdate`, ...) |
| `parties`, `buyer`, `tender`, `bids`, `awards`, `contracts`, `relatedProcesses` | string (JSON) | Nested OCDS objects, as JSON text |
| `extra` | string (JSON) | Any other top-level key of the release (none so far) |
| `source_file` | string | Title of the weekly file the row comes from |
| `source_resource_id` | string | Resource id of that file |
| `source_published` | timestamp (UTC) | That file's `publishedDate` |

Attribute by attribute: [Open-data structure](../reference/opendata-structure.md).

## Log

`<opendata folder>/log.txt` records every run. The format is in
[Files and logs](../reference/files.md#open-data-log).

## Python API

| Function | Does |
|---|---|
| `build_or_update(opendata_dir=None, batch_size=20)` | Build or update; returns the database path |
| `read_opendata(columns=None, *, opendata_dir=None, **read_kwargs)` | Load the database into a DataFrame |
| `opendata_path(opendata_dir=None)` | Path of `opendata.parquet` (it may not exist yet) |
| `seao_api.opendata.init_db(...)` / `update_db(...)` | Build only / update only |
| `seao_api.opendata.list_weekly_entries(session)` | The weekly files of the feed (`FeedEntry` objects) |
