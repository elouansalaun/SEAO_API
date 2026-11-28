# Getting started

## Install

seao-api needs Python 3.10 or later.

```bash
pip install seao-api
```

This installs the `seao_api` Python package and the `seao` command. The
dependencies are `requests`, `pandas`, `pyarrow`, `numpy` and `platformdirs`.

To work on the code instead, see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Two ideas to know first

**1. Fetch or save.** Each task has two functions:

- `fetch_*` returns a pandas DataFrame and **writes nothing**;
- `save_*` does the same work, then writes a Parquet file and a log line, and
  returns the file path.

**2. Two folders.** Small result files go to `./seao_data/` in your current
folder. The open-data database (several hundred MB) goes to your per-user
data folder, so all your projects share it. Both can be changed: see
[Configuration](configuration.md). Run `seao paths` to see them.

## From Python

```python
import seao_api as seao

seao.log_to_console()   # print progress messages (the library is silent by default)
```

### What is open right now?

```python
# Search rows only: a single search request, nothing written
df = seao.fetch_open_tenders(regions=[6], details=False)   # 6 = Montréal
df[["numero", "titre", "nomDonneurOuvrage", "dateFermetureUtc"]]
```

Region, category, type and status ids are listed in the
[search API reference](reference/search-api.md#field-dictionaries), or
fetched live with `seao.SEAOFieldsClient().regions()`.

### One notice in full

A notice is identified by its **UUID**: the `uuid` column of a search
result, or the `ItemId=` part of its page URL.

```python
one = seao.fetch_avis("ef852c0d-e273-4d40-9119-68e1847e020a")
one = seao.decode_json(one)                      # JSON text -> dicts
one.at[0, "consulter"]["avisResumeInformation"]["datePublicationUtc"]
```

To work with the raw payload as a dict instead:

```python
with seao.SEAOAvisClient() as client:
    avis = client.get_avis_full("ef852c0d-e273-4d40-9119-68e1847e020a")
avis["identite"]["titre"]
```

### Save a search

```python
path = seao.save_open_tenders(regions=[6, 13], categories=[43], suffix="mtl")
# -> ./seao_data/open_tender_mtl.parquet, with every notice's details
```

With details, each notice takes 3 or more requests. At the default 2
requests per second, a few dozen notices take seconds, and every open tender
(well over a thousand) takes about half an hour.

### The open-data history

```python
seao.build_or_update()        # first run: downloads every weekly file (long)
rows = seao.read_opendata(["ocid", "date", "buyer", "tender", "awards"])
hits = seao.filter_tenders(rows, title_contains="déneigement", buyer_contains="laval")
```

`build_or_update()` warns you where the database will be stored the first
time. Run it again any time to add the new weeks.

### Every bid and contract for a topic

```python
seao.save_filtered_avis(
    title_contains=["véhicule", "camion"], buyer_contains="montreal",
    procurement_method="open", suffix="vehicules_mtl",
)
```

This filters the local open data, then fetches each matching notice's detail
from the live API, one per second.

## From the terminal

```bash
seao paths                                      # where files go
seao open regions=6 details=false --no-save     # print open tenders in Montréal
seao open regIds=6,13 catIds=43 suffix=mtl      # save them with details
seao avis ef852c0d-e273-4d40-9119-68e1847e020a  # save one notice
seao opendata                                   # build or update the history
seao detailed title_contains=véhicule buyer_contains=montreal suffix=mtl
```

Every command is described in [Command line](cli.md).

## Next steps

- [Configuration](configuration.md): keep everything in your project
  folder, change the rate limit, set your User-Agent.
- [Live data guide](guides/live-data.md) and
  [filtering guide](guides/filtering.md).
- [Legal notice](legal.md): rules for using SEAO's servers and the data.
