# Filtering the open data

The nested columns of the open-data database (`tender`, `buyer`, `parties`,
`awards`, `contracts`, ...) are JSON text. `filter_tenders` filters on any
attribute inside them, so you do not have to write the parsing yourself.

```python
import seao_api as seao

df = seao.read_opendata(["ocid", "date", "buyer", "tender", "awards"])
hits = seao.filter_tenders(df, title_contains="déneigement", buyer_contains="laval")
```

It returns the matching rows of `df`, unchanged (still JSON text).

## Naming a field

A field is a **dotted path** whose first part is the column:
`tender.items.classification.id` is the `id` of the `classification` of each
element of `items`, inside `tender`. Lists are traversed automatically, so
one path can give several values, and **a row matches when any of its values
matches**.

There are three ways to write a filter:

```python
# 1. Shortcut + operator suffix, as keyword arguments
seao.filter_tenders(df, title_contains="pompe", award_amount_min=100_000)

# 2. Path with "__" instead of dots, + optional suffix
seao.filter_tenders(df, tender__procurementMethod="open", tender__items__classification__id_startswith="7612")

# 3. A dict of {dotted path: condition}
seao.filter_tenders(df, {"tender.items.classification.id": {"startswith": "7612"},
                         "parties.roles": "supplier"})
```

A top-level column also takes a suffix: `date_min="2025-01-01"`,
`awards_exists=False`.

### Shortcuts

| Shortcut | Path |
|---|---|
| `title` | `tender.title` |
| `tender_id` | `tender.id` (notice number) |
| `tender_status` | `tender.status` |
| `item_id` | `tender.items.id` |
| `item_description` | `tender.items.description` |
| `classification_id` | `tender.items.classification.id` (main UNSPSC code) |
| `classification_description` | `tender.items.classification.description` |
| `procurement_method` | `tender.procurementMethod` (`open`, `limited`, `direct`, `selective`) |
| `procurement_method_details` | `tender.procurementMethodDetails` (SEAO notice type label) |
| `main_category` | `tender.mainProcurementCategory` (`goods`, `services`, `works`) |
| `additional_category` | `tender.additionalProcurementCategories` |
| `tender_start` | `tender.tenderPeriod.startDate` |
| `tender_end` | `tender.tenderPeriod.endDate` |
| `tenderer` | `tender.tenderers.name` |
| `buyer` | `buyer.name` |
| `buyer_id` | `buyer.id` |
| `supplier` | `awards.suppliers.name` |
| `supplier_id` | `awards.suppliers.id` |
| `award_amount` | `awards.value.amount` |
| `award_date` | `awards.date` |
| `contract_amount` | `contracts.value.amount` |

The list is in `seao_api.SHORTCUTS`.

## Conditions

| Suffix / dict key | Matches when any value at the path... | Example |
|---|---|---|
| *(none)* / `eq` | equals the value | `procurement_method="open"` |
| `_in` / `in`, or a list | equals one of the values | `main_category=["goods", "works"]` |
| `_contains` / `contains` | contains the text (or one of several texts) | `title_contains=["pompe", "pompes"]` |
| `_startswith` / `startswith` | starts with the text | `classification_id_startswith="43"` |
| `_regex` / `regex` | matches the regular expression (case-insensitive) | `title_regex=r"\bcamion"` |
| `_min` / `min` | is ≥ the number or date | `award_amount_min=1e6`, `tender_start_min="2025-01-01"` |
| `_max` / `max` | is ≤ the number or date | `award_date_max="2024-12-31"` |
| `_exists` / `exists` | exists (`True`) or is missing (`False`) | `awards_exists=True` |
| a function | makes `f(value)` return true | `{"awards.value.amount": lambda v: v % 1000 == 0}` |

- **Text comparisons ignore case and accents**: `"Ménagères"` matches
  `"menagere"`. Regular expressions ignore case but not accents.
- In a dict, several operators on one path must all hold:
  `{"awards.value.amount": {"min": 1e5, "max": 1e6}}`.
- Dates given as text are parsed; values with and without a time zone are
  compared in UTC.

### Combining filters

By default every filter must hold (`match="all"`). With `match="any"`, a row
is kept when at least one filter holds:

```python
seao.filter_tenders(df, match="any", title_contains="pompe", classification_id_startswith="4015")
```

Several patterns for one field: pass a list (`title_contains=[...]` keeps
rows that contain any of them). To *exclude* words, use a negative regex:

```python
seao.filter_tenders(
    df,
    title_contains=["véhicule", "voiture", "camion"],
    title_regex=r"^(?!.*(?:pièce|accessoire|location|pneu)).*$",
)
```

## Things to know about the data

- **Two formats.** SEAO changed platform during 2024, and some keys changed
  spelling (`NEQ` → `neq`, `durationInDays` → `durationInDay`, ...). A filter
  on such a field must test both paths. See
  [format changes](../reference/opendata-structure.md#format-changes-over-time).
- **One process, several releases.** A notice (`ocid`) appears once per
  release: a filter can match several rows of the same notice. Deduplicate
  with `drop_duplicates("ocid")`, or keep the latest release (see
  [recipes](opendata.md#common-recipes)).
- **Missing objects.** Some releases have no `tender` object or no `items`.
  Filters on those fields skip such rows.
- **Free-text names.** Buyer and supplier names have spelling variants.
  `_contains` on a distinctive part of the name is safer than equality; for
  exact grouping, use `buyer_id` or the supplier NEQ.

## Performance

`filter_tenders` decodes the JSON of each row it checks, in Python. On the
full database this takes a while (minutes), so:

1. **Read only the columns the filter needs**:

   ```python
   filters = dict(title_contains="pompe", award_amount_min=100_000)
   cols = {"ocid", "tender"} | seao.columns_needed(**filters)   # {'ocid', 'tender', 'awards'}
   df = seao.read_opendata(sorted(cols))
   hits = seao.filter_tenders(df, **filters)
   ```

2. **Put the most selective filters first, on the same column.** With
   `match="all"`, rows that already failed are not checked again for later
   columns.
3. **Save the subset** (`hits.to_parquet(...)`) and work from it.

`save_filtered_avis` reads only the needed columns automatically.

## Next step: fetch the full detail

The open data holds the essentials. Bid details, bidder contacts, addenda,
conditions and final amounts are only in each notice's detail on the live
API. `fetch_filtered_avis` / `save_filtered_avis` take the rows you
filtered, find each notice's UUID, and fetch its detail: see
[Detailed databases](detailed-databases.md).
