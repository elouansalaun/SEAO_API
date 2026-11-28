# seao-api

[![PyPI](https://img.shields.io/pypi/v/seao-api)](https://pypi.org/project/seao-api/)
[![Python](https://img.shields.io/pypi/pyversions/seao-api)](https://pypi.org/project/seao-api/)
[![CI](https://github.com/elouansalaun/SEAO_API/actions/workflows/ci.yml/badge.svg)](https://github.com/elouansalaun/SEAO_API/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/elouansalaun/SEAO_API/blob/main/LICENSE)

**Python access to [SEAO](https://seao.gouv.qc.ca), Québec's public procurement system**
(*Système électronique d'appel d'offres*): open tenders, notice details, bids,
awarded contracts and the full open-data history, as pandas DataFrames and
Parquet files.

> [!IMPORTANT]
> **Unofficial project**, not affiliated with or endorsed by the Gouvernement du
> Québec. The live API it uses is undocumented and can change without notice.
> SEAO is a public service: keep the default rate limit and read the
> [legal notice and responsible-use rules](https://github.com/elouansalaun/SEAO_API/blob/main/docs/legal.md)
> before running anything at scale.

## Features

- **Live SEAO data**: search open tenders by keyword, region, category,
  buyer or date, and fetch everything SEAO shows about any notice
  (description, documents list, addenda, bids received, contracts awarded,
  final amount paid).
- **Open-data history**: download SEAO's weekly OCDS files into one local
  Parquet database, kept up to date incrementally.
- **Filtering**: query nested OCDS fields with simple keywords
  (`title_contains=`, `buyer_contains=`, `award_amount_min=`, ...), with no
  JSON parsing to write.
- **Detailed databases**: filter the history, then fetch the full detail of
  every matching notice.
- **In memory or on disk**: each `fetch_*` function returns a DataFrame and
  writes nothing; each `save_*` function writes Parquet files and a log.
- **Polite by default**: one shared rate limit (2 requests/s), retries with
  backoff on HTTP 429, and an honest User-Agent.
- **Command line**: `seao open`, `seao avis`, `seao opendata`,
  `seao detailed`, `seao paths`.

## Install

```bash
pip install seao-api
```

Python 3.10+. Installs the `seao_api` package and the `seao` command.

## Quickstart

```python
import seao_api as seao

seao.log_to_console()                                    # optional: show progress

# What is open now in Montréal? (one search request, nothing written)
df = seao.fetch_open_tenders(regions=[6], details=False)
print(df[["numero", "titre", "nomDonneurOuvrage", "dateFermetureUtc"]])

# Everything about one notice (UUID from the notice URL's ItemId=...)
one = seao.decode_json(seao.fetch_avis("ef852c0d-e273-4d40-9119-68e1847e020a"))
one.at[0, "consulter"]["avisResumeInformation"]["datePublicationUtc"]

# Save a detailed search as Parquet: ./seao_data/open_tender_cyber.parquet
seao.save_open_tenders(any_words=["cybersécurité", "SIEM"], suffix="cyber")

# Open-data history: build once (long), then update incrementally
seao.build_or_update()
rows = seao.read_opendata(["ocid", "date", "buyer", "tender", "awards"])
hits = seao.filter_tenders(rows, title_contains="déneigement", buyer_contains="laval")

# Full detail (bids, contracts, final amounts) of every matching notice
seao.save_filtered_avis(hits, suffix="deneigement_laval")
```

From the terminal:

```bash
seao open regions=6 details=false --no-save        # print open tenders in Montréal
seao open regIds=6,13 catIds=43 suffix=mtl          # save them with full details
seao avis ef852c0d-e273-4d40-9119-68e1847e020a      # save one notice
seao opendata                                       # build or update the history
seao detailed title_contains=véhicule buyer_contains=montreal suffix=vehicules_mtl
seao paths                                          # where files are written
```

## Where files go

| What | Default location | Change it with |
|---|---|---|
| Results (`open_tender*.parquet`, `<uuid>*.parquet`, `filtered_avis*.parquet`) | `./seao_data/` in the current folder | `output_dir=`, `SEAO_OUTPUT_DIR`, `--output-dir` |
| Open-data database (several hundred MB, growing) | per-user data folder, e.g. `~/Library/Application Support/seao_api/opendata` | `opendata_dir=`, `SEAO_OPENDATA_DIR`, `--opendata-dir` |

To keep everything inside your project, call
`seao.configure(data_dir="./seao_data")` or set `SEAO_DATA_DIR=./seao_data`.
The first database build warns you where it is stored. Details:
[Configuration](https://github.com/elouansalaun/SEAO_API/blob/main/docs/configuration.md).

## Documentation

- [Getting started](https://github.com/elouansalaun/SEAO_API/blob/main/docs/getting-started.md)
- [Configuration](https://github.com/elouansalaun/SEAO_API/blob/main/docs/configuration.md): folders, environment variables, rate limit, logging
- [Command line](https://github.com/elouansalaun/SEAO_API/blob/main/docs/cli.md)
- Guides: [live data](https://github.com/elouansalaun/SEAO_API/blob/main/docs/guides/live-data.md),
  [open-data database](https://github.com/elouansalaun/SEAO_API/blob/main/docs/guides/opendata.md),
  [filtering](https://github.com/elouansalaun/SEAO_API/blob/main/docs/guides/filtering.md),
  [detailed databases](https://github.com/elouansalaun/SEAO_API/blob/main/docs/guides/detailed-databases.md)
- Reference: [files and logs](https://github.com/elouansalaun/SEAO_API/blob/main/docs/reference/files.md),
  [open-data structure](https://github.com/elouansalaun/SEAO_API/blob/main/docs/reference/opendata-structure.md),
  [notice structure](https://github.com/elouansalaun/SEAO_API/blob/main/docs/reference/notice-structure.md),
  [search API and code lists](https://github.com/elouansalaun/SEAO_API/blob/main/docs/reference/search-api.md)
- [Examples](https://github.com/elouansalaun/SEAO_API/tree/main/examples)
- [Legal notice and responsible use](https://github.com/elouansalaun/SEAO_API/blob/main/docs/legal.md)

## Data sources and licences

| Source | Used by | Terms |
|---|---|---|
| SEAO weekly open data ([open.canada.ca](https://open.canada.ca/data/en/dataset/d23b2e02-085d-43e5-9e6e-e1d558ebfdd5) / Données Québec) | `build_or_update`, `read_opendata` | [CC BY 4.0 (Québec)](https://www.donneesquebec.ca/fr/licence/): credit the source when you reuse it |
| SEAO's website API (`api.seao.gouv.qc.ca`) | `fetch_*`, `save_*`, clients | SEAO's terms of use; check them before redistributing |

Notice details contain names, phone numbers and e-mail addresses of
public-body and supplier staff. Do not republish them, and do not use them
for unsolicited messages: see the
[legal notice](https://github.com/elouansalaun/SEAO_API/blob/main/docs/legal.md#5-personal-information).

## Contributing

Issues and pull requests are welcome: see
[CONTRIBUTING.md](https://github.com/elouansalaun/SEAO_API/blob/main/CONTRIBUTING.md).
The test suite runs offline (`pip install -e ".[dev]" && pytest`).

## License

The code is under the [MIT License](https://github.com/elouansalaun/SEAO_API/blob/main/LICENSE).
Data downloaded with it keeps its own terms (see above).
