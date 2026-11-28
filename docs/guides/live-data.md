# Live data: open tenders and notices

These functions read the live SEAO API: what is on SEAO **now**. For past
data, use the [open-data database](opendata.md), which is published for bulk
reuse and does not load SEAO's servers.

The API is public: no account or token is needed. It is not documented by
SEAO and can change without notice. Before large runs, read the
[legal notice](../legal.md).

```python
import seao_api as seao
seao.log_to_console()   # optional: see progress
```

## Open tenders

### In memory: `fetch_open_tenders`

```python
df = seao.fetch_open_tenders(regions=[6, 13], categories=[43])
```

Returns one row per notice. Nothing is written.

**What "open" means.** By default a notice is kept when all three are true.
This is the definition SEAO's home page uses for its "open notices" counter:

- its status is *Publié* (`statuses=[6]`),
- its type is one of SEAO's public notice types (`seao_api.clients.OPEN_TENDER_TYPE_IDS`),
- its closing date is today or later (`open_on`, default today).

The criteria you pass are added to these. You can also replace them:
`statuses=[...]`, `types=[...]`, `open_on="2026-12-01"`, `open_on=""` (keep
notices whose closing date has passed), `all_types=True` (drop the type
filter). SEAO's live definition is returned by
`seao.SEAOFieldsClient().open_tender_criteria()`.

**Criteria** (all optional, all combinable):

| Argument | SEAO parameter | Value |
|---|---|---|
| `any_words`, `all_words`, `no_words` | `flTxtAnyWrds`, `flTxtAllWrds`, `flTxtNoWrds` | Lists of keywords. Each is an exact phrase; `*` is a wildcard (`"pomp*"`) |
| `search_in_documents` | `searchDoc` | `True`: keywords also match the text of the tender documents |
| `regions` | `regIds` | Region ids (6 = Montréal, 13 = Laval, ...) |
| `categories` | `catIds` | SEAO category ids |
| `subcategories` | `unIds` | UNSPSC codes; a prefix matches the whole branch |
| `types`, `statuses` | `tpIds`, `statIds` | Notice type and status ids |
| `date_pub_from`, `date_pub_to` | `dtePubFrm`, `dtePubTo` | Publication date range, `YYYY-MM-DD` or ISO timestamp |
| `date_ferm_from`, `date_ferm_to` | `dteFermFrm`, `dteFermTo` | Closing date range |
| `buyer_ids`, `contractor_ids` | `selDoIds`, `selContIds` | UUIDs from `SEAOFieldsClient.find_buyers` / `find_contractors` |
| `extra` | anything | `{"param": value}` sent as is |

The ids are listed in the [search API reference](../reference/search-api.md#field-dictionaries).

SEAO searches keywords in the notice text, not only in the title: filtering
titles on your side finds fewer notices. Long keyword lists are split into
several requests automatically, because the API fails with more than about
130 terms.

**Run options:**

| Argument | Default | Effect |
|---|---|---|
| `details` | `True` | Fetch each notice's full detail. `False` returns only the search rows, in one request |
| `max_workers` | `4` | Notices fetched in parallel. They share one rate limit |
| `requests_per_second` | shared limit (2) | Request rate for this call |

**Cost.** With `details=True`, each notice takes 3 requests, plus one per
result tab SEAO shows (rare for open tenders). At 2 requests per second, a
few dozen notices take seconds, and every open tender (well over a thousand)
takes about half an hour. With `details=False` the whole call is a few
requests.

**The 2,000-row cap.** One search returns at most 2,000 notices and has no
paging. When the cap is hit, a `seao_api.ResultLimitWarning` is emitted:
the result is incomplete. Split the search (by region, category or date
range). With no criteria, all open tenders have so far fitted under the cap.

### Saved: `save_open_tenders`

```python
path = seao.save_open_tenders(regions=[6, 13], categories=[43], suffix="mtl")
# -> ./seao_data/open_tender_mtl.parquet
```

Same arguments, plus `suffix=` and `output_dir=`. The file is **replaced**
by the next run with the same suffix, so it always holds the latest result
of that search; use suffixes to keep several searches side by side. A line
is added to `log.txt` with the criteria and the counts.

A notice whose details fail does not stop the run: its row keeps the search
fields, and `fetch_error` holds the error. A `FAILED` line is logged too.

### Open tender columns

One row per notice:

| Columns | Content |
|---|---|
| `uuid`, `id`, `numero`, `titre`, `nomDonneurOuvrage`, `donneurOuvrageUUID`, `typeAvisId`, `statutAvisId`, `categorieId`, `regionIds`, `datePublicationUtc`, `dateFermetureUtc`, ... | Every field of the search result row, as returned by SEAO. Columns ending in `Utc` are UTC timestamps |
| `type_avis`, `statut`, `categorie`, `regions` | French labels of `typeAvisId`, `statutAvisId`, `categorieId`, `regionIds` |
| `identite`, `consulter`, `historique` | Detail sections, as JSON text (with `details=True`) |
| `conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires` | Result tabs, as JSON text. Null unless SEAO shows the tab: open tenders rarely have results yet |
| `fetched_at` | When the details were fetched (UTC) |
| `fetch_error` | Null, or `"<Error>: <message>"` when this notice's details could not be fetched |

The search row has no description, estimated value or UNSPSC codes: they
are in `consulter`. Field meanings: [search result row](../reference/search-api.md#response)
and [notice structure](../reference/notice-structure.md).

## One notice

### In memory: `fetch_avis`

```python
one = seao.fetch_avis("ef852c0d-e273-4d40-9119-68e1847e020a")
```

Returns a one-row DataFrame with every section SEAO shows for that notice.
The notice is identified by its **UUID**, found:

- in the `uuid` column of a search result,
- after `ItemId=` in the notice page URL (you can pass the whole URL),
- in the open data, at the end of `tender.documents[].url`.

The numeric `id` and the `numero` (`2026-1986`) are not accepted. Any notice
works: open, closed, cancelled, awarded or archived.

### Saved: `save_avis`

```python
seao.save_avis("ef852c0d-e273-4d40-9119-68e1847e020a")               # <uuid>.parquet
seao.save_avis("ef852c0d-e273-4d40-9119-68e1847e020a", suffix="v2")  # <uuid>_v2.parquet
```

The file is replaced when the same notice is saved again with the same
suffix: use suffixes to keep several versions, for example before and after
an addendum. If the notice cannot be fetched, a `FAILED` line is logged, the
error is raised, and no file is written. A value that is not a UUID or a
notice URL, or a bad suffix, raises `ValueError` before any request.

### Notice columns

| Columns | Content |
|---|---|
| `uuid` | The notice UUID |
| `id`, `numero`, `titre`, `typeAvisId`, `statutAvisId`, `nomOrganisation`, `isArchive`, `isContrat` | Main identity fields |
| `type_avis`, `statut` | French labels of the type and status |
| `identite`, `consulter`, `historique` | Always present, as JSON text |
| `conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires` | Present only when SEAO shows that tab for this notice |
| `fetched_at` | When it was fetched (UTC) |

The set of columns depends on the notice. An awarded contract usually has
`conclusion_contrat` and `resultats_ouverture`; a notice still open has
neither.

## Reading the JSON columns

Detail sections are stored as JSON text, so the files keep a fixed set of
columns. Decode them when you need them:

```python
import pandas as pd

df = pd.read_parquet("seao_data/open_tender_mtl.parquet")
df = seao.decode_json(df, columns=["consulter"])
df["montant_estime"] = df["consulter"].map(
    lambda c: c and c["avisResumeInformation"].get("montantEstimeContrat"))
```

The structure of every section is described in
[Notice structure](../reference/notice-structure.md).

## Low-level clients

The functions above are built on three clients, which return the API's JSON
as Python dicts. Use them for anything the functions do not cover. They are
context managers and all share the process-wide rate limit.

```python
from seao_api import SEAOSearchClient, SEAOAvisClient, SEAOFieldsClient

with SEAOSearchClient() as c:
    data = c.search(statuses=[10], date_pub_from="2026-11-01", regions=[3])
    data["total"], data["depassementLimitResultats"], data["results"][:3]

with SEAOAvisClient() as c:
    avis = c.get_avis_full(uuid)               # every visible section
    ident = c.get_identite(uuid)               # one section
    bids = c.get_resultats_ouverture(uuid)

with SEAOFieldsClient(lang="en") as f:
    f.regions(), f.categories(), f.notice_types(), f.statuses()
    f.find_buyers("Hydro-Québec")              # {uuid: name}, for buyer_ids=
    f.unspsc([21])                             # UNSPSC codes of one category
```

| Client | Main methods |
|---|---|
| `SEAOSearchClient` | `search(...)`, `search_chunked(any_words, ...)`, `open_tenders(open_on=None, all_types=False, ...)` |
| `SEAOAvisClient` | `get_avis_full(uuid)`, `get_avis(uuid, sections)`, `get_identite`, `get_consulter`, `get_historique`, `get_conclusion_contrat`, `get_resultats_ouverture`, `get_information_finale`, `get_depenses_supplementaires` |
| `SEAOFieldsClient` | `statuses`, `notice_types`, `regions`, `categories`, `categories_by_nature`, `buyer_subtypes`, `date_types`, `all_statuses`, `buyer_types`, `suspension_reasons`, `unspsc`, `unspsc_tree`, `find_buyers`, `find_contractors`, `find_contractors_by_neq`, `open_tender_criteria`, `all` |

Every client accepts `timeout`, `rate_limiter`, `max_retries`, `backoff` and
`user_agent` arguments (see [Configuration](../configuration.md#talking-to-seao)).
`SEAOAvisClient` raises `AvisNotFoundError` for an unknown UUID.

The search parameters, the code lists and the limits of the API are
documented in the [search API reference](../reference/search-api.md).

## Tracking a tender over time

Results only appear after a tender closes. To follow one:

1. find it with `fetch_open_tenders(...)` and keep its `uuid`;
2. after the closing date, run `save_avis(uuid, suffix="results")`: the
   `resultats_ouverture` and, later, `conclusion_contrat` tabs appear once
   SEAO publishes them;
3. the `historique` section lists corrections made after publication.

The open data also gets the update within about a week.
