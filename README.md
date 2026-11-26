# SEAO_API

## OPENDATA ATOM FEED

The `src/atom` package downloads the weekly open data files published by SEAO (Québec's public procurement system) and stores them in one local Parquet database.

### Data source

SEAO publishes one JSON file per week on open.canada.ca. The files are listed in this Atom feed:

```
https://open.canada.ca/data/en/feeds/dataset/d23b2e02-085d-43e5-9e6e-e1d558ebfdd5.atom
```

Each file is an [OCDS](https://standard.open-contracting.org/) release package, `{"publishedDate": ..., "releases": [...]}`. Some details of the feed shape how the code works:

- Titles use two forms: `week_YYYYMMDD_YYYYMMDD.json` and `weekly_YYYYMMDD_YYYYMMDD.json`. Entries with any other title are ignored.
- The same title can appear more than once, for example a mid-week snapshot followed by a complete one. Each file is therefore identified by its CKAN **resource id**, not by its title.
- The feed links to the CKAN resource API, not to the file. The real download URL is read from the API response.

### Usage

```bash
pip install requests pandas numpy pyarrow
python main.py
```

`main.py` calls `build_or_update("./")`:

- If `data/opendata/opendata.parquet` does not exist, the database is **built** from every weekly file in the feed.
- If it already exists, the database is **updated** with only the files that have not been processed yet.

The same command is used for the first build and for every later refresh.

### Folder layout

```
data/                      (git-ignored)
├── custom/
│   └── log.txt
└── opendata/
    ├── opendata.parquet   the database
    └── log.txt            processing log
```

### Modules

| File | Role |
|---|---|
| [src/atom/fetch.py](src/atom/fetch.py) | Parses the Atom feed into `FeedEntry` objects (title, resource id, API URL, week start/end), sorted oldest week first. Resolves each entry's download URL through the CKAN API and streams the file to disk as `<resource_id>.json`. |
| [src/atom/folder.py](src/atom/folder.py) | Creates the `data/` folders and log files, and provides the log helpers (`append_log`, `read_processed`). |
| [src/atom/init_db.py](src/atom/init_db.py) | Converts JSON to Arrow tables, merges them into the Parquet file, and contains the batch pipeline (`process_entries`) and the full build (`init_db`). |
| [src/atom/update_db.py](src/atom/update_db.py) | Incremental update: processes only the feed entries whose resource id is not marked `PROCESSED` in the log. |
| [src/atom/main.py](src/atom/main.py) | `build_or_update()`: creates the folders, then chooses between `init_db` and `update_db`. |

### Database schema (`opendata.parquet`)

Each OCDS release becomes one row. The table is compressed with zstd.

| Column | Type | Content |
|---|---|---|
| `ocid`, `id`, `date`, `language`, `initiationType` | string | Copied as is |
| `tag` | list of strings | Release tags |
| `parties`, `buyer`, `tender`, `bids`, `awards`, `contracts`, `relatedProcesses` | string (JSON) | Nested OCDS objects, serialized as JSON text |
| `extra` | string (JSON) | Any other top-level key of the release |
| `source_file` | string | Title of the weekly file the row comes from |
| `source_resource_id` | string | Resource id of that file |
| `source_published` | timestamp (UTC) | That file's `publishedDate` |

**Deduplication:** a release is identified by `(ocid, id)`. When the same release appears in several weekly files, the row from the file with the latest `source_published` is kept. On a tie, the most recently processed file wins.

### How processing works

1. The feed is read and the entries to process are selected: all of them for a build, or the ones not yet `PROCESSED` for an update.
2. Entries are handled in batches of 20 (`batch_size`). For each file:
   - it is downloaded into a temporary staging folder inside `data/opendata/`,
   - its releases are converted to an Arrow table and written as a staged Parquet file,
   - the JSON file is deleted right away to save disk space.
3. After each batch, the staged files are merged into `opendata.parquet`:
   - only the key columns of every input are loaded, to decide which row wins for each `(ocid, id)`,
   - all inputs are then read in batches of 50,000 rows and only the winning rows are written to a temporary file,
   - the temporary file replaces the database with `os.replace`, so the database is never half-written and never fully loaded in memory.
4. The files of the batch are logged as `PROCESSED`.

An interrupted run keeps everything merged so far. A file that fails (network error, bad JSON, etc.) is logged as `FAILED` and the run continues. Failed files are retried on the next run because they are not marked `PROCESSED`.

### Log format (`data/opendata/log.txt`)

The first line is `Created: <timestamp>`. Each following line is a tab-separated event:

```
<utc timestamp>  PROCESSED  <resource_id>  <file title>  <n releases>
<utc timestamp>  FAILED     <resource_id>  <file title>  <error>
<utc timestamp>  RESET      database rebuilt from scratch
<utc timestamp>  DONE       mode=init|update  processed=N  failed=N  rows=N
```

A full build first writes a `RESET` line. `PROCESSED` lines written before it are then ignored, so deleting `opendata.parquet` and running `main.py` again rebuilds the database from every file.
