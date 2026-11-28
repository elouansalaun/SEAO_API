# Configuration

Everything has a default, so seao-api works without any configuration. This
page explains the defaults and how to change them.

## Where files are written

seao-api uses two folders:

| Folder | Holds | Default | Why this default |
|---|---|---|---|
| **output folder** | Result files: `open_tender*.parquet`, `<uuid>*.parquet`, `filtered_avis*.parquet`, and their `log.txt` | `./seao_data` in the **current working directory** | Results of quick API calls stay next to the project that asked for them |
| **open-data folder** | The open-data database `opendata.parquet` and its `log.txt` | The **per-user data folder** of your system, sub-folder `seao_api/opendata` | The database is large (several hundred MB, growing every week); one copy is shared by all your projects and cannot be committed by mistake |

The per-user data folder depends on the system:

| System | Default open-data folder |
|---|---|
| macOS | `~/Library/Application Support/seao_api/opendata` |
| Linux | `~/.local/share/seao_api/opendata` (or `$XDG_DATA_HOME/seao_api/opendata`) |
| Windows | `%LOCALAPPDATA%\seao_api\opendata` |

Nothing is written until a `save_*` function or `build_or_update()` runs.
The `fetch_*` and `read_*` functions never write.

### Seeing the folders in effect

```bash
seao paths
```
```
output_dir    /home/me/project/seao_data
              (from current working directory)
opendata_dir  /home/me/.local/share/seao_api/opendata
              (from per-user data folder)
database      /home/me/.local/share/seao_api/opendata/opendata.parquet  (not built yet)
```

From Python: `seao_api.output_dir()`, `seao_api.opendata_dir()`,
`seao_api.opendata_path()`, or `seao_api.config.describe()` for the source
of each value.

### Changing the folders

Each folder is resolved in this order. The first match wins:

1. **The function argument**: `output_dir=...` or `opendata_dir=...`
   (CLI: `--output-dir`, `--opendata-dir`, `--data-dir`).
2. **`seao_api.configure(...)`**, for the rest of the Python process.
3. **The specific environment variable**: `SEAO_OUTPUT_DIR` or
   `SEAO_OPENDATA_DIR`.
4. **`SEAO_DATA_DIR`**: result files directly in it, the database in its
   `opendata/` sub-folder.
5. **The default** above.

Relative paths are resolved from the current working directory when the
folder is used.

**Keep everything in the project folder:**

```python
import seao_api
seao_api.configure(data_dir="./seao_data")
# results in ./seao_data, database in ./seao_data/opendata
```
```bash
export SEAO_DATA_DIR=./seao_data        # same, for every run in this shell
seao --help
```

**Put the database on another disk, keep results local:**

```python
seao_api.configure(opendata_dir="/Volumes/Data/seao")
```
```bash
export SEAO_OPENDATA_DIR=/Volumes/Data/seao
```

**One call only:**

```python
seao_api.save_avis(uuid, output_dir="reports/2026-11")
seao_api.read_opendata(["ocid", "tender"], opendata_dir="/Volumes/Data/seao")
```

**Reuse an existing folder.** File names and log formats are stable, so an
existing database or results folder can be used as is. Point to it, for
example `opendata_dir="./data/opendata"` for a database built by the
pre-package version of this project.

`seao_api.configure(output_dir=None)` forgets a value set with
`configure` and goes back to the environment or the default.
`seao_api.reset_configuration()` forgets them all.

### Warnings about the open-data folder

`build_or_update()` emits a `seao_api.DataLocationWarning`:

- when it is about to **create** the database in the **default** folder (you
  did not choose a location), with the full path and how to change it;
- when the disk holding the database has **less than 2 GB free**.

The run goes on in both cases. To silence the first warning, choose a
folder explicitly, or filter it:

```python
import warnings
warnings.filterwarnings("ignore", category=seao_api.DataLocationWarning)
```

## Talking to SEAO

### Rate limit

Every client in a Python process shares **one rate limiter**, set to
**2 requests per second** by default. With details, one notice takes 3 to 5
requests.

```python
seao_api.configure(requests_per_second=1)        # slower and gentler
```
```bash
export SEAO_REQUESTS_PER_SECOND=1
seao open --rps 1 regIds=6
```

Values above 5 emit a warning. Read the [legal notice](legal.md#3-server-load-do-not-overload-seao)
before you change this. Functions that fetch in parallel
(`fetch_open_tenders(max_workers=...)`) still share the same limit, and
`fetch_filtered_avis(delay=...)` adds a pause between notices on top of it.

To give one client its own limit:

```python
limiter = seao_api.RateLimiter(0.5)
with seao_api.SEAOAvisClient(rate_limiter=limiter) as client:
    ...
```

### Retries

On HTTP 429, 502, 503 or 504, a dropped connection or a timeout, a request
is retried up to 5 times. The client waits for the server's `Retry-After`
when there is one, otherwise 30 s, then 60 s, 120 s, ... (at most 5 minutes).
HTTP 500 is not retried: SEAO uses it for requests it cannot handle, such as
too many keywords. Each client takes `max_retries=` and `backoff=` arguments.

### User-Agent

Requests identify the library: `seao-api/<version> (+https://github.com/elouansalaun/SEAO_API)`.
For recurring jobs, add a way to reach you:

```python
seao_api.configure(user_agent="my-project/1.0 (contact@example.org)")
```
```bash
export SEAO_USER_AGENT="my-project/1.0 (contact@example.org)"
```

### Timeout

Each HTTP request times out after 30 s: `seao_api.configure(timeout=60)`,
or `timeout=` on a client. Downloads of weekly open-data files use a longer
read timeout of their own.

## Progress messages (logging)

The library logs through Python's standard `logging` module, under the
`seao_api` logger, and prints nothing by default. Long runs (open-data build,
detailed databases, open tenders with details) log their progress at INFO
level.

```python
seao_api.log_to_console()          # INFO messages on stderr
seao_api.log_to_console("DEBUG")   # more detail
```

Or use your own logging setup:

```python
import logging
logging.basicConfig(level=logging.INFO)
logging.getLogger("seao_api").setLevel(logging.INFO)
```

The `seao` command prints INFO messages by default; `-q` shows only warnings
and errors, `-v` adds debug messages.

## Warnings and errors

| Class | Kind | When |
|---|---|---|
| `DataLocationWarning` | warning | The database is created in a folder you did not choose, or disk space is low |
| `ResultLimitWarning` | warning | A search hit SEAO's 2,000-result cap: the result is incomplete |
| `SEAOWarning` | warning | Base class of the above; also emitted for a high request rate |
| `AvisNotFoundError` | error | SEAO answered 404 for a notice UUID (subclass of `NotFoundError`, `LookupError`) |
| `DatabaseNotFoundError` | error | The open-data database has not been built (subclass of `FileNotFoundError`) |
| `SEAOError` | error | Base class of the errors above |
| `requests.RequestException` | error | Network and HTTP errors, raised as is |
| `ValueError` | error | Invalid arguments: a value that is not a UUID, a bad suffix, a negative delay, ... |

## Environment variables

| Variable | Default | Effect |
|---|---|---|
| `SEAO_DATA_DIR` | | Result files in it, database in its `opendata/` sub-folder |
| `SEAO_OUTPUT_DIR` | `./seao_data` | Folder for result files (wins over `SEAO_DATA_DIR`) |
| `SEAO_OPENDATA_DIR` | per-user data folder | Folder of the database (wins over `SEAO_DATA_DIR`) |
| `SEAO_REQUESTS_PER_SECOND` | `2` | Shared request rate |
| `SEAO_USER_AGENT` | `seao-api/<version> (+url)` | `User-Agent` header |
| `SEAO_NETWORK_TESTS` | | `1` enables the live tests of the test suite |

## `configure()` reference

```python
seao_api.configure(
    data_dir=None,            # both folders: data_dir and data_dir/opendata
    output_dir=None,          # result files
    opendata_dir=None,        # open-data database
    requests_per_second=None, # shared rate limit
    user_agent=None,          # User-Agent header
    timeout=None,             # seconds per HTTP request
)
```

Only the arguments you pass change. Pass `None` to go back to the
environment variable or the default.
