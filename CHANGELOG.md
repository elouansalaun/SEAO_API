# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/). Until 1.0, minor versions may
contain breaking changes.

## [Unreleased]

## [0.1.0] - 2026-11-27

First packaged release (`pip install seao-api`, `import seao_api`).

### Added
- Installable package with a `src/` layout, `pyproject.toml`, type marker (`py.typed`)
  and a `seao` command (also `python -m seao_api`).
- `seao_api.configure()` and the `SEAO_DATA_DIR`, `SEAO_OUTPUT_DIR`,
  `SEAO_OPENDATA_DIR`, `SEAO_REQUESTS_PER_SECOND` and `SEAO_USER_AGENT` environment variables.
- Separate locations for small result files (default `./seao_data`) and the large
  open-data database (default: the per-user data folder). A `DataLocationWarning` is
  emitted when the database goes to a folder you did not choose, or when disk space is low.
- `seao paths` shows the locations in effect.
- In-memory functions that write nothing: `fetch_open_tenders`, `fetch_avis`,
  `fetch_filtered_avis`. The `save_*` functions write Parquet files and logs.
- `fetch_open_tenders(details=False)`: search rows only, in one request.
- `read_opendata(columns=...)`, `decode_json`, `columns_needed`, `log_to_console`.
- `seao open --no-save` and `seao avis --no-save` print a summary without writing files.
- A process-wide rate limit (2 requests/s by default) shared by every client, and
  retries with backoff on HTTP 429/502/503/504 for every client (search and field
  lookups included).
- Exceptions and warnings: `SEAOError`, `NotFoundError`, `AvisNotFoundError`,
  `DatabaseNotFoundError`, `SEAOWarning`, `DataLocationWarning`, `ResultLimitWarning`.
- Offline test suite, CI workflow, PyPI publishing workflow, documentation and examples.

### Changed
- Modules moved from `src/api`, `src/atom`, `src/database` to the `seao_api` package.
- `SEAOClient` is renamed `SEAOSearchClient`.
- `fetch_open_tenders` / `fetch_avis` / `fetch_filtered_avis` now return DataFrames;
  the old file-writing behaviour is `save_open_tenders` / `save_avis` / `save_filtered_avis`.
- `base_path` arguments are replaced by `output_dir` / `opendata_dir`. Files are written to
  `<output_dir>/` instead of `<base_path>/data/custom/`, and the database lives in
  `<opendata_dir>/` instead of `<base_path>/data/opendata/`. File names and log formats
  are unchanged, so an existing folder can be reused by pointing to it.
- The clients send an honest `User-Agent` (`seao-api/<version>`) instead of imitating a browser.
- Progress messages go through `logging` (logger `seao_api`) instead of `print`.
- `main.py` is replaced by the `seao` command (`detaileddb` is kept as an alias of `detailed`).
- `save_filtered_avis` reads only the columns the filters need from the database.

### Fixed
- Filters on a top-level column with an operator (`date_min=...`, `awards_exists=False`)
  were read as a nested path.
- Buyer and contractor names with spaces or slashes are URL-encoded in
  `SEAOFieldsClient.find_buyers` / `find_contractors`.
- `decode_json` and the filters handle pandas 3 string columns (missing values as `NaN`).
