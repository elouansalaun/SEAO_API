## LIVE SEAO DATA: `open` AND `avis`

Two commands read the live SEAO API and save the result as Parquet files in `data/custom/`:

| Command | Function | Saves |
|---|---|---|
| `python main.py open [key=value ...]` | `fetch_open_tenders` | Every open tender that matches the criteria, with full details → `open_tender[_<suffix>].parquet` |
| `python main.py avis <uuid or URL> [suffix=...]` | `fetch_avis` | Full details of one notice → `<uuid>[_<suffix>].parquet` |

Both functions are in [src/api/main.py](../src/api/main.py). They use the clients described in [seao_search_api.md](seao_search_api.md). The API is public: no account or token is needed.

The weekly open data history (`python main.py opendata`) is described in [atom_feed_database.md](atom_feed_database.md). Use it for past data. Use `open` and `avis` for what is on SEAO now.

### Setup

```bash
pip install requests pandas pyarrow
```

Run the commands from the project root. The `data/custom/` folder and its `log.txt` are created on the first run.

### `open`: open tenders

```bash
python main.py open                                   # every open tender (~1,650, about 40 min)
python main.py open regIds=6,13 catIds=43             # Montréal + Laval, category S7 (health and social services)
python main.py open regIds=6,13 catIds=43 suffix=mtl  # same, saved as open_tender_mtl.parquet
python main.py open flTxtAnyWrds=pompe,cyber searchDoc=true
```

What "open" means: by default, a notice is kept when all three are true. This is the definition SEAO's home page uses:

- its status is Publié (`statIds=6`),
- its type is a public notice type (`tpIds` = `OPEN_TENDER_TYPE_IDS` in `seao_search_client.py`),
- its closing date is today or later (`dteFermFrm` = today).

Any criterion you pass is added to these. You can override them: `statIds=...`, `tpIds=...`, `open_on=2026-12-01`, `open_on=` (keep notices whose closing date has passed), `all_types=true` (drop the type filter).

#### Writing the arguments

Each argument is `key=value`.

- **Lists are comma-separated:** `regIds=6,13`.
- **`&` also works**, as in a query string: `"regIds=6,13&catIds=43"`. A part without `=` adds a value to the previous key, so `"regIds=6&13"` means `regIds=6,13`. **Quote anything that has `&`**, or the shell runs the command in the background.
- **Booleans:** `true`, `1`, `yes`, `y` or `oui` mean true. Anything else means false.
- **Keys** can be the SEAO query-string names or the Python argument names. Both work the same:

| SEAO name | Python name | Value |
|---|---|---|
| `regIds` | `regions` | Region ids |
| `catIds` | `categories` | SEAO category ids |
| `unIds` | `subcategories` | UNSPSC codes (a prefix matches the branch) |
| `tpIds` | `types` | Notice type ids |
| `statIds` | `statuses` | Status ids |
| `flTxtAnyWrds` | `any_words` | Keywords, any of them |
| `flTxtAllWrds` | `all_words` | Keywords, all of them |
| `flTxtNoWrds` | `no_words` | Keywords to exclude |
| `searchDoc` | `search_in_documents` | Also match keywords in the tender documents |
| `dtePubFrm`, `dtePubTo` | `date_pub_from`, `date_pub_to` | Publication date range (`YYYY-MM-DD`) |
| `dteFermFrm`, `dteFermTo` | `date_ferm_from`, `date_ferm_to` | Closing date range |
| `selDoIds` | `buyer_ids` | Buyer UUIDs |
| `selContIds` | `contractor_ids` | Contractor UUIDs |
| | `open_on` | Day the notices must still be open on (default today; empty = no closing-date filter) |
| | `all_types` | `true` to drop the notice type filter |

  The ids for regions, categories, types and statuses are listed in [seao_search_api.md](seao_search_api.md#field-dictionaries). Any other key is sent to the API unchanged, e.g. `isArchive=false`.

- **Run options:**

| Key | Default | Meaning |
|---|---|---|
| `suffix` | none | Save as `open_tender_<suffix>.parquet` instead of `open_tender.parquet` |
| `max_workers` | `4` | Notices fetched at the same time |
| `requests_per_second` | `2.0` | Total request rate across all workers |

#### What a run does

1. One search finds the matching notices. Long keyword lists are split into batches of 100 words, because the API fails with more than about 130.
2. The details of each notice are fetched: 3 requests per notice, plus one per extra tab SEAO shows. SEAO answers HTTP 429 when called too fast, so all workers share the `requests_per_second` limit. A 429, a dropped connection or a timeout is retried up to 5 times with a growing wait. At 2 requests/s, about 1,650 notices take about 40 minutes. A small search takes seconds.
3. The file is written. It is **replaced** by the next run with the same suffix, so it always holds the latest result of that search.
4. One line is added to `log.txt`.

One search returns at most **2,000 notices**. When it hits that limit, the run prints a warning and logs `capped=True`: the file is incomplete. Split the search by region, category or date range.

#### Columns of `open_tender*.parquet`

One row per notice.

| Columns | Content |
|---|---|
| `uuid`, `numero`, `titre`, `nomDonneurOuvrage`, `typeAvisId`, `regionIds`, `dateFermetureUtc`, ... | Every field of the search result. `*Utc` columns are UTC timestamps |
| `type_avis`, `statut`, `categorie`, `regions` | Labels for `typeAvisId`, `statutAvisId`, `categorieId`, `regionIds` |
| `identite`, `consulter`, `historique` | Detail sections, as JSON text |
| `conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires` | Tab sections, as JSON text. Null unless SEAO shows that tab (rare for open tenders) |
| `fetched_at` | When the run happened (UTC) |
| `fetch_error` | Null, or the error when that notice's details could not be fetched. Its search fields are still filled |

A notice whose details fail does not stop the run.

### `avis`: one notice

```bash
python main.py avis ef852c0d-e273-4d40-9119-68e1847e020a
python main.py avis ef852c0d-e273-4d40-9119-68e1847e020a suffix=v2
python main.py avis "https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=ef852c0d-e273-4d40-9119-68e1847e020a"
```

The notice is identified by its **uuid**. You can find it:

- in the `uuid` column of `open_tender*.parquet`,
- in the notice's page URL, after `ItemId=`. You can also pass the whole URL (quote it).

The numeric `id` and the `numero` (e.g. `2026-1986`) are not accepted.

`suffix=...` is the only option. The file is saved as `<uuid>.parquet` or `<uuid>_<suffix>.parquet`. It is replaced when the same notice is fetched again with the same suffix, so use a suffix to keep several versions of one notice, e.g. before and after an addendum.

Any notice works, open or not: closed, cancelled, awarded, archived.

#### Columns of `<uuid>*.parquet`

One row.

| Columns | Content |
|---|---|
| `uuid` | The notice uuid |
| `id`, `numero`, `titre`, `typeAvisId`, `statutAvisId`, `nomOrganisation`, `isArchive`, `isContrat` | Main identity fields |
| `type_avis`, `statut` | French labels of the type and status |
| `identite`, `consulter`, `historique` | Always present, as JSON text |
| `conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires` | Present only when SEAO shows that tab for this notice, as JSON text |
| `fetched_at` | When it was fetched (UTC) |

The set of columns depends on the notice. For example, an awarded contract has `conclusion_contrat` and `resultats_ouverture` (the bids received). A notice that is still open has neither.

#### Errors

If the details cannot be fetched (unknown uuid, network error, ...), a `FAILED` line is logged, the error is raised and **no file is written**. A value that is not a uuid or a consult URL, or a bad suffix, stops the command before any request is made.

### Suffixes

A suffix is added to the file name after `_`: `suffix=mtl` gives `open_tender_mtl.parquet` or `<uuid>_mtl.parquet`. Leading and trailing `_` are removed. A suffix that contains `/`, `\` or `:`, or starts with `.`, is refused.

### Reading the files

```python
import json
import pandas as pd

df = pd.read_parquet("data/custom/open_tender_mtl.parquet")
df[["numero", "titre", "nomDonneurOuvrage", "dateFermetureUtc"]]

# Detail sections are JSON text: parse them when needed.
consulter = json.loads(df.loc[0, "consulter"])
consulter["avisResumeDescription"]
```

### Log (`data/custom/log.txt`)

The first line is `Created: <timestamp>`. Each following line is a tab-separated event:

```
<utc timestamp>  OPEN_SEARCH  criteria={"categories": [43], "regions": [6, 13]}  found=8  fetched=8  failed=0  capped=False  file=open_tender_mtl.parquet
<utc timestamp>  AVIS         <uuid>  numero=2026-1986  sections=identite,consulter,historique  file=<uuid>.parquet
<utc timestamp>  FAILED       <uuid>  <error>
```

- `OPEN_SEARCH`: one per `open` run. `criteria` shows the criteria you passed, not the default status, type and closing-date filters.
- `AVIS`: one per successful `avis` run, with the sections that were saved.
- `FAILED`: a notice whose details could not be fetched, by either command.

### From Python

```python
from src.api.main import fetch_avis, fetch_open_tenders

fetch_open_tenders(regions=[6, 13], categories=[43], suffix="mtl")
fetch_open_tenders(any_words=["cybersécurité", "SIEM"], search_in_documents=True,
                   max_workers=2, requests_per_second=1.0)

fetch_avis("ef852c0d-e273-4d40-9119-68e1847e020a", suffix="v2")
```

Both return the path of the Parquet file. Pass `base_path` to write somewhere else than `./data/custom/`. In Python, any argument of `SEAOClient.search` is also accepted, plus `extra={...}` for raw query-string parameters.
