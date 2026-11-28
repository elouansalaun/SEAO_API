# Files and logs

What seao-api writes, where, and in which format. The folders themselves are
chosen as described in [Configuration](../configuration.md#where-files-are-written).

## Layout

```
<output folder>/                         default: ./seao_data
├── log.txt                              one line per save_* run
├── open_tender.parquet                  save_open_tenders()          / seao open
├── open_tender_<suffix>.parquet         save_open_tenders(suffix=)   / seao open suffix=
├── <uuid>.parquet                       save_avis()                  / seao avis
├── <uuid>_<suffix>.parquet              save_avis(suffix=)
├── filtered_avis.parquet                save_filtered_avis()         / seao detailed
└── filtered_avis_<suffix>.parquet       save_filtered_avis(suffix=)

<open-data folder>/                      default: per-user data folder, seao_api/opendata
├── opendata.parquet                     build_or_update()            / seao opendata
├── log.txt                              one line per weekly file processed
└── .staging_*/                          temporary, only while a build or update runs
```

All Parquet files are compressed with zstd and written through a temporary
file that replaces the target at the end, so a crash never leaves a
half-written file.

### Suffixes

A suffix is added after `_`: `suffix="mtl"` gives `open_tender_mtl.parquet`.
Leading and trailing `_` are removed. A suffix containing `/`, `\` or `:`,
or starting with `.`, raises `ValueError` before any request.

A file is **replaced** by the next run with the same name. Use suffixes to
keep several searches, or several versions of one notice, side by side.

## Parquet files

| File | One row per | Columns |
|---|---|---|
| `opendata.parquet` | OCDS release | [Open-data guide](../guides/opendata.md#table-schema); every attribute: [Open-data structure](opendata-structure.md) |
| `open_tender*.parquet` | open notice | [Live data guide](../guides/live-data.md#open-tender-columns) |
| `<uuid>*.parquet` | notice (one row) | [Live data guide](../guides/live-data.md#notice-columns) |
| `filtered_avis*.parquet` | notice | [Detailed databases](../guides/detailed-databases.md#columns) |

In the last three files, notice sections (`identite`, `consulter`,
`historique`, `conclusion_contrat`, `resultats_ouverture`,
`information_finale`, `depenses_supplementaires`) are **JSON text** columns,
described in [Notice structure](notice-structure.md). Decode them with
`seao_api.decode_json(df)` or `json.loads`.

### Linking the files

| From | To | Key |
|---|---|---|
| open data | a notice file | the `ItemId=<uuid>` at the end of `tender.documents[].url` = `uuid` |
| open data | a notice file | `ocid` = `ocds-ec9k95-<id>`, where `id` is the notice id |
| `open_tender*` | a notice file | `uuid` |
| `filtered_avis*` | open data | `ocid` (comma-separated if the notice was found under several) |

## Logs

Each folder has a `log.txt`. Its first line is `Created: <timestamp>`. Each
following line is one event, **tab-separated**: a UTC timestamp, the event
name, then its fields. Tabs and line breaks inside fields are replaced by
spaces, so each event is exactly one line.

```python
from pathlib import Path

lines = Path("seao_data/log.txt").read_text(encoding="utf-8").splitlines()[1:]
events = [line.split("\t") for line in lines]   # [timestamp, event, field, ...]
```

### Output log

`<output folder>/log.txt`, written by the `save_*` functions:

```
<utc>  OPEN_SEARCH  criteria=<json>  found=N  fetched=N  failed=N  capped=True|False  file=<name>
<utc>  AVIS         <uuid>  numero=<numero>  sections=<a,b,...>  file=<name>
<utc>  FILTER_AVIS  filters=<json>  match=all|any  rows=N  avis=N  fetched=N  failed=N  interrupted=True|False  duration=<m:ss>  file=<name>
<utc>  FAILED       <uuid>  <ErrorType>: <message>
```

| Event | Written by | Fields |
|---|---|---|
| `OPEN_SEARCH` | `save_open_tenders` | `criteria`: the criteria you passed (not the default status, type and closing-date filters); `found`: notices returned by the search; `fetched`: notices whose details were fetched; `failed`; `capped`: the search hit the 2,000-row cap; `file` |
| `AVIS` | `save_avis` | The UUID, its `numero`, the sections saved, `file` |
| `FILTER_AVIS` | `save_filtered_avis` | `filters`; `match`; `rows`: open-data rows that matched; `avis`: unique notices; `fetched`; `failed`; `interrupted`: stopped with Ctrl+C; `duration`; `file` |
| `FAILED` | all three | A notice whose details could not be fetched. Written before the summary line of the run |

### Open-data log

`<open-data folder>/log.txt`, written by `build_or_update`:

```
<utc>  PROCESSED  <resource_id>  <file title>  <n releases>
<utc>  FAILED     <resource_id>  <file title>  <error>
<utc>  RESET      database rebuilt from scratch
<utc>  DONE       mode=init|update  processed=N  failed=N  rows=N
```

| Event | Meaning |
|---|---|
| `PROCESSED` | The weekly file was merged into the database. It is not downloaded again |
| `FAILED` | The file could not be downloaded or read. It is tried again on the next run |
| `RESET` | A full build started. `PROCESSED` lines written before it are ignored |
| `DONE` | End of a run, with its counts and the number of rows in the database |

The log is the record of which files the database contains: keep it next to
`opendata.parquet`. If you move the database, move its log too.
