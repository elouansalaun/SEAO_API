# seao-api documentation

seao-api is a Python library and command-line tool for
[SEAO](https://seao.gouv.qc.ca), Québec's public procurement system
(*Système électronique d'appel d'offres*). It covers two data sources:

- **the live SEAO API**, the anonymous JSON API behind SEAO's website: open
  tenders, search, and the full detail of any notice (bids, awarded
  contracts, final amounts);
- **the weekly open data**: every notice and contract since the start of the
  history, in the [OCDS](https://standard.open-contracting.org/) format,
  stored in one local Parquet database.

> seao-api is **unofficial**: not affiliated with or endorsed by the
> Gouvernement du Québec. Read the [legal notice](legal.md) before heavy use.

## Start here

| Page | Content |
|---|---|
| [Getting started](getting-started.md) | Install, first calls from Python and from the terminal |
| [Configuration](configuration.md) | Where files are written, environment variables, rate limit, logging, warnings |
| [Command line](cli.md) | Every `seao` command and option |
| [Legal notice and responsible use](legal.md) | Server load, data licences, personal information |

## Guides

| Page | Content |
|---|---|
| [Live data: open tenders and notices](guides/live-data.md) | `fetch_open_tenders`, `fetch_avis`, the `save_*` functions, the low-level clients |
| [Open-data database](guides/opendata.md) | Building and updating `opendata.parquet`, how the merge works |
| [Filtering the open data](guides/filtering.md) | `filter_tenders`: shortcuts, operators, paths, performance |
| [Detailed databases](guides/detailed-databases.md) | Filter the history, then fetch every matching notice in full |

## Reference

| Page | Content |
|---|---|
| [Files and logs](reference/files.md) | Folder layout, columns of each Parquet file, log formats |
| [Open-data structure](reference/opendata-structure.md) | Every column and nested OCDS attribute of `opendata.parquet` |
| [Notice structure](reference/notice-structure.md) | Every section and attribute of a notice's detail (`identite`, `consulter`, result tabs) |
| [SEAO search API](reference/search-api.md) | Query parameters, code lists (regions, categories, types, statuses), limits |

## Examples

Runnable scripts are in [`examples/`](../examples/README.md).

## Python API at a glance

| Task | In memory (writes nothing) | Saved to Parquet |
|---|---|---|
| Open tenders | `fetch_open_tenders(**criteria)` | `save_open_tenders(suffix=..., **criteria)` |
| One notice | `fetch_avis(uuid)` | `save_avis(uuid, suffix=...)` |
| Detail of notices matching a filter | `fetch_filtered_avis(df, **filters)` | `save_filtered_avis(df, suffix=..., **filters)` |
| Open-data history | `read_opendata(columns)` | `build_or_update()` |
| Filter open-data rows | `filter_tenders(df, **filters)` | |
| Decode JSON columns | `decode_json(df)` | |
| Settings | `configure(...)`, `output_dir()`, `opendata_dir()` | |
| Low-level clients | `SEAOSearchClient`, `SEAOAvisClient`, `SEAOFieldsClient` | |
