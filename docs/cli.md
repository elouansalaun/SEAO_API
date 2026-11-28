# Command line

Installing seao-api adds a `seao` command. `python -m seao_api` does the
same thing.

```
seao [--version] [--help] COMMAND [options] [key=value ...]
```

| Command | Does | Writes |
|---|---|---|
| [`seao open`](#seao-open) | Search the tenders open now, with their details | `<output>/open_tender[_<suffix>].parquet` |
| [`seao avis`](#seao-avis) | Fetch every section of one notice | `<output>/<uuid>[_<suffix>].parquet` |
| [`seao opendata`](#seao-opendata) | Build or update the open-data database | `<opendata>/opendata.parquet` |
| [`seao detailed`](#seao-detailed) | Filter the open data, then fetch every matching notice | `<output>/filtered_avis[_<suffix>].parquet` |
| [`seao paths`](#seao-paths) | Show where files are written | nothing |

Each command prints the path of the file it wrote on stdout, and its
progress on stderr. Exit codes: `0` success, `1` error (bad value, network,
missing database), `2` invalid command line, `130` interrupted with Ctrl+C.

## Common options

Every command accepts these options, before or after its `key=value`
arguments:

| Option | Effect |
|---|---|
| `--data-dir DIR` | Result files in `DIR`, database in `DIR/opendata` |
| `--output-dir DIR` | Folder for result files (default `./seao_data`) |
| `--opendata-dir DIR` | Folder of the database (default: per-user data folder) |
| `--requests-per-second N`, `--rps N` | Shared request rate (default 2) |
| `-q`, `--quiet` | Print only warnings and errors |
| `-v`, `--verbose` | Also print debug messages |

The same settings can come from environment variables: see
[Configuration](configuration.md#environment-variables).

## Writing `key=value` arguments

- Lists are comma-separated: `regIds=6,13`.
- Booleans: `true`, `1`, `yes`, `y` or `oui` mean true. Anything else means false.
- `open` also accepts the query-string form: `"regIds=6,13&catIds=43"`. A part
  without `=` adds a value to the previous key, so `"regIds=6&13"` means
  `regIds=6,13`.
- **Quote** any argument that contains `&`, `!`, `*`, `?`, spaces or
  parentheses. Use **single quotes** for regular expressions: inside double
  quotes, bash and zsh rewrite `!`.

## `seao open`

Search SEAO for the tenders open now and save them, one row per notice.

```bash
seao open                                    # every open tender, with details (long)
seao open details=false                      # search rows only: one request
seao open regIds=6,13 catIds=43 suffix=mtl   # Montréal + Laval, category S7
seao open flTxtAnyWrds=pompe*,cyber searchDoc=true
seao open regions=6 --no-save                # print a summary, write nothing
```

"Open" means: status *Publié* (`statIds=6`), one of SEAO's public notice
types, and a closing date today or later. This is the definition SEAO's home
page uses. The criteria you pass are added to it, and can replace it:
`statIds=...`, `tpIds=...`, `open_on=2026-12-01`, `open_on=` (keep notices
whose closing date has passed), `all_types=true` (drop the type filter).

**Search criteria.** Use either the SEAO query-string name or the Python
name:

| SEAO name | Python name | Value |
|---|---|---|
| `regIds` | `regions` | Region ids |
| `catIds` | `categories` | SEAO category ids |
| `unIds` | `subcategories` | UNSPSC codes (a prefix such as `43` matches the branch) |
| `tpIds` | `types` | Notice type ids |
| `statIds` | `statuses` | Status ids |
| `flTxtAnyWrds` | `any_words` | Keywords: any of them |
| `flTxtAllWrds` | `all_words` | Keywords: all of them |
| `flTxtNoWrds` | `no_words` | Keywords to exclude |
| `searchDoc` | `search_in_documents` | Also search the text of the tender documents |
| `dtePubFrm`, `dtePubTo` | `date_pub_from`, `date_pub_to` | Publication date range (`YYYY-MM-DD` or ISO timestamp) |
| `dteFermFrm`, `dteFermTo` | `date_ferm_from`, `date_ferm_to` | Closing date range |
| `selDoIds` | `buyer_ids` | Buyer UUIDs |
| `selContIds` | `contractor_ids` | Contractor UUIDs |
| | `open_on` | Day the notices must still be open on (default today; empty = no closing-date filter) |
| | `all_types` | `true` to drop the notice type filter |

Ids are listed in the [search API reference](reference/search-api.md#field-dictionaries).
Any other key is sent to the API unchanged, e.g. `isArchive=false`.

Each keyword is searched as an exact phrase. A keyword containing `*` is a
wildcard (`pomp*` matches *pompe*, *pompes*, *pompier*). Long keyword lists
are split into several requests automatically.

**Run options:**

| Key | Default | Effect |
|---|---|---|
| `suffix` | none | Save as `open_tender_<suffix>.parquet` |
| `details` | `true` | `false`: keep only the search rows (one request, no detail columns) |
| `max_workers` | `4` | Notices fetched at the same time (they share the rate limit) |
| `requests_per_second` | shared limit | Request rate for this run |

`--no-save` prints the number, title, buyer and closing date of each notice
instead of writing a file. It implies `details=false` unless you set
`details=true`.

The file is **replaced** by the next run with the same suffix. A search
returns at most 2,000 notices: when it hits that cap, a warning is printed
and the log line says `capped=True`. Split the search by region, category or
date range.

## `seao avis`

Fetch every public section of one notice.

```bash
seao avis ef852c0d-e273-4d40-9119-68e1847e020a
seao avis ef852c0d-e273-4d40-9119-68e1847e020a suffix=before-addendum
seao avis 'https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=ef852c0d-e273-4d40-9119-68e1847e020a'
seao avis ef852c0d-e273-4d40-9119-68e1847e020a --no-save
```

The notice is identified by its UUID: the `uuid` column of a search result,
or the `ItemId=` value of the notice page URL (the whole URL also works). The
numeric `id` and the `numero` (`2026-1986`) are not accepted.

`suffix=NAME` is the only `key=value` option. The file is replaced when the
same notice is saved again with the same suffix; use suffixes to keep
several versions. `--no-save` prints the identity of the notice and the
sections SEAO shows for it.

Any notice works: open, closed, cancelled, awarded, archived. If the notice
cannot be fetched, a `FAILED` line is logged, the error is printed, and no
file is written.

## `seao opendata`

Build the open-data database from every weekly file of the SEAO feed, or, if
it exists, merge only the files not processed yet.

```bash
seao opendata
seao opendata --opendata-dir ./seao_data/opendata
seao opendata --batch-size 10
```

The first build downloads every weekly file published so far: expect a long
run and several hundred MB on disk. Later runs take seconds to minutes.
`--batch-size N` sets how many files are merged at a time (default 20).
Details: [Open-data database](guides/opendata.md).

## `seao detailed`

Filter the open-data database with `filter_tenders`, find the notice UUID of
every matching row, and fetch each notice's full detail from the live API,
one notice at a time. `detaileddb` is an alias.

```bash
seao detailed title_contains=véhicule,voiture buyer_contains=montreal \
    procurement_method=open main_category=goods suffix=vehicules_mtl
seao detailed classification_id_startswith=7612 award_amount_min=100000 delay=2
seao detailed 'title_regex=(?i)^(?!.*pièce).*$' title_contains=camion suffix=camions
seao detailed buyer_contains=laval source=./my_subset.parquet
```

**Filter keys** are the `filter_tenders` keyword names: a shortcut (`title`,
`buyer`, `supplier`, `classification_id`, `procurement_method`,
`main_category`, `award_amount`, `tender_start`, ...) or a dotted path
(`tender.items.classification.id`), followed by an optional operator:
`_contains`, `_startswith`, `_regex`, `_in`, `_min`, `_max`, `_exists`.
Without an operator the value must be equal. See
[Filtering the open data](guides/filtering.md).

- Values are comma-separated lists, except for `_regex` keys, whose value is
  kept whole. Repeat a `_regex` key to give several patterns.
- `_min` / `_max` values that are numbers become numbers; dates stay text.
- `_exists` takes a boolean.

**Run options:**

| Key | Default | Effect |
|---|---|---|
| `suffix` | none | Save as `filtered_avis_<suffix>.parquet` |
| `delay` | `1` | Seconds to wait between two notices, on top of the rate limit |
| `match` | `all` | `all`: every filter must hold; `any`: at least one |
| `source` | local database | Parquet file to filter instead of the database |

Progress is printed after each notice, with the time left. Ctrl+C stops the
run: the notices fetched so far are still written, and the log line says
`interrupted=True`.

## `seao paths`

Print the folders in effect and where each value comes from (argument,
`configure`, environment variable or default), and whether the database
exists.

```bash
seao paths
SEAO_DATA_DIR=./seao_data seao paths
```
