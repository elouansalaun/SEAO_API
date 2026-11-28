# Detailed databases

The open data gives every notice and contract, but not everything SEAO
shows: the bidders' records and contacts, bids per lot, conformity, addenda,
conditions, the final amount paid, and more are only on each notice's page.
A **detailed database** combines both:

```
open-data rows --filter_tenders--> notice UUIDs --live API--> one row per notice, every section
```

## Usage

```python
import seao_api as seao
seao.log_to_console()

path = seao.save_filtered_avis(
    title_contains=["véhicule", "voiture", "camion"],
    title_regex=r"^(?!.*(?:pièce|accessoire|location|pneu)).*$",
    buyer_contains="montreal",
    procurement_method="open",
    main_category="goods",
    suffix="vehicules_mtl",
)
# -> ./seao_data/filtered_avis_vehicules_mtl.parquet
```
```bash
seao detailed title_contains=véhicule,voiture,camion \
    'title_regex=^(?!.*(?:pièce|accessoire|location|pneu)).*$' \
    buyer_contains=montreal procurement_method=open main_category=goods \
    suffix=vehicules_mtl
```

`fetch_filtered_avis(...)` takes the same arguments (except `suffix` and
`output_dir`) and returns the DataFrame without writing anything.

### Choosing the starting rows

The first argument says which open-data rows to start from:

| Value | Starts from |
|---|---|
| `None` (default) | The local database (`opendata_dir=` to choose it). Only the columns the filters need are read |
| a DataFrame | These rows, for example a subset you already filtered and checked |
| a path | Another Parquet file with the same columns (`source=` on the command line) |

Filters (`**filter_kwargs`, `filters=`, `match=`) are those of
[`filter_tenders`](filtering.md). With no filter, every row of the starting
DataFrame is used, so the safest workflow is:

```python
rows = seao.read_opendata(["ocid", "tender", "buyer"])
subset = seao.filter_tenders(rows, title_contains="camion", buyer_contains="laval")
print(len(seao.avis_uuids(subset)), "notices to fetch")     # check before fetching
seao.save_filtered_avis(subset, suffix="camions_laval")
```

## What a run does

1. **Filter** the starting rows with `filter_tenders`.
2. **Find the notice UUIDs** with `avis_uuids`: the `ItemId=` of each row's
   `tender.documents[].url`. Several releases of one notice give the same
   UUID, so there are usually fewer notices than rows.
3. **Fetch** each notice with `SEAOAvisClient.get_avis_full`: `identite`,
   `consulter`, `historique`, then each result tab whose visibility flag is
   true. Notices are fetched **one at a time**, with `delay` seconds (1 by
   default) between two notices, on top of the shared rate limit.
4. **Write** the table (with `save_filtered_avis`) and a log line.

Progress is logged after each notice, with the elapsed time and an estimate
of the time left. Each notice takes 3 to 5 requests, so plan for roughly 2 to
3 seconds per notice with the defaults: about an hour for 1,500 notices.
Keep filters tight, and run large jobs off-peak (see the
[legal notice](../legal.md#3-server-load-do-not-overload-seao)).

**Failures.** A notice that cannot be fetched does not stop the run. Its row
has only `uuid`, `ocid`, `fetched_at` and `fetch_error`, and a `FAILED` line
is logged.

**Ctrl+C** stops the run. `save_filtered_avis` still writes the notices
fetched so far and logs `interrupted=True`; `fetch_filtered_avis` returns
them.

**Replacing.** The file is replaced by the next run with the same suffix.

## Columns

One row per notice. The columns are the same whatever the notices hold:

| Column | Type | Content |
|---|---|---|
| `uuid` | string | Notice UUID (lowercase) |
| `ocid` | string | Open-data `ocid`(s) the notice was found in, comma-separated if several |
| `id` | Int64 | Internal SEAO notice id. `ocid` = `ocds-ec9k95-<id>` |
| `numero` | string | Notice number given by the buyer. Not unique |
| `titre` | string | Title |
| `typeAvisId`, `statutAvisId` | Int64 | Notice type and status ids |
| `nomOrganisation` | string | Buyer name |
| `isArchive`, `isContrat` | boolean | Archived notice; contract-type notice |
| `type_avis`, `statut` | string | French labels of the type and status |
| `identite`, `consulter`, `historique` | string (JSON) | Always present for fetched notices |
| `conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires` | string (JSON) | Null when SEAO does not show that tab for the notice |
| `fetched_at` | timestamp (UTC) | When the notice was fetched |
| `fetch_error` | string | Null, or `"<Error>: <message>"` |

The identity columns are copies of `identite` fields, so the file can be
filtered without decoding JSON. Integer and boolean columns are nullable, so
failed rows do not change their types. A column with no value at all (for
example `depenses_supplementaires` in a small file) may be stored by Parquet
with type `null`.

Every section is described attribute by attribute in
[Notice structure](../reference/notice-structure.md).

## Analysis examples

```python
import json
import pandas as pd

df = pd.read_parquet(path)

# Winners and contract amounts (notices awarded without lots)
def winners(cell):
    cc = json.loads(cell) if cell else {}
    return [(c["nomOrganisation"], c.get("contratMontant"))
            for c in cc.get("contrats") or [] if c.get("contractant")]
df["winners"] = df["conclusion_contrat"].map(winners)

# Amount actually paid at the end of each contract
def paid(cell):
    info = json.loads(cell) if cell else {}
    return sum((f.get("montantTotal") or {}).get("value") or 0 for f in info.get("finContrats") or [])
df["paid"] = df["information_finale"].map(paid)
```

Some fields are form fields that wrap their value as `{"value": ...}`
(marked † in the [notice structure](../reference/notice-structure.md#conventions));
read `field["value"]`. A complete script is in
[`examples/05_detailed_database.py`](../../examples/05_detailed_database.py).

## Joining back to the open data

- `ocid` (and `id`) link a detailed row to its open-data releases.
- `avis_uuids(df)` gives the reverse link, `{uuid: [ocid, ...]}`.
- A contract notice that follows a call for tenders points to it with
  `consulter.avisResumeInformation.avisParentUUID`.

## Privacy

Detailed files contain the names, phone numbers and e-mail addresses of
buyer and bidder staff. Do not share them as is: see the
[legal notice](../legal.md#5-personal-information).
