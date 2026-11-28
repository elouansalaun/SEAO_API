# Open-data structure (`opendata.parquet`)

The open-data database holds SEAO's weekly open data: every published notice
and contract, in the [OCDS](https://standard.open-contracting.org/) format.
**One row is one OCDS release**: a snapshot of a procurement process,
published at a given time.

How the file is built, deduplicated and logged: [Open-data guide](../guides/opendata.md).

This page describes the **structure** of every column and of the attributes
inside the JSON columns, as SEAO publishes them. It gives no row counts: the
database grows every week. Words like *always*, *most rows* or *rare*
describe the data as observed; check your own copy before relying on an
exact proportion. SEAO may add, rename or drop attributes at any time.

## OCDS in short

- A **process** (`ocid`) is one SEAO notice: a call for tenders, a contract
  awarded by mutual agreement, etc. Its number is the SEAO notice id:
  `ocds-ec9k95-<id>`.
- A **release** (`id`) is what SEAO published about that process at a given
  `date`, labelled by its `tag` (new tender, update, award, contract,
  termination, ...). A process has one or more releases; most have only a
  few.
- Each release repeats the state of the process at that time: `buyer`,
  `parties`, `tender`, and, once they exist, `bids`, `awards`, `contracts`.
  **To get the latest state of a process, take its release with the latest
  `date`.**

The number of releases per year grows sharply from 2024, when SEAO's new
platform started publishing update releases (`tenderUpdate`,
`awardUpdate`, ...) that the old one did not.

## Columns

| Column | Arrow type | Filled | Content |
|---|---|---|---|
| [`ocid`](#release-columns) | string | always | Process id, `ocds-ec9k95-<SEAO notice id>` |
| [`id`](#release-columns) | string | always | Release id (a timestamp) |
| [`date`](#release-columns) | string | always | Release date, ISO 8601 |
| [`language`](#release-columns) | string | always | `fr` |
| [`initiationType`](#release-columns) | string | always | `tender` |
| [`tag`](#release-columns) | list\<string\> | always | What the release is about |
| [`parties`](#parties) | string (JSON list) | always | Every organisation involved: buyer, bidders, suppliers |
| [`buyer`](#buyer) | string (JSON object) | always | The buyer |
| [`tender`](#tender) | string (JSON object) | almost always | The notice: title, type, classification, dates, bidders, lots |
| [`bids`](#bids) | string (JSON list) | some rows | Bids received, with their amount |
| [`awards`](#awards) | string (JSON list) | most rows | Contracts awarded: supplier, amount, date |
| [`contracts`](#contracts) | string (JSON list) | many rows | Signed contracts: status, amount, dates, amendments |
| [`relatedProcesses`](#relatedprocesses) | string (JSON list) | rare, current platform | Earlier process this one depends on (qualification) |
| [`extra`](#extra) | string (JSON object) | never so far | Other top-level keys of the release |
| [`source_file`](#source-columns) | string | always | Title of the weekly file the row comes from |
| [`source_resource_id`](#source-columns) | string | always | CKAN resource id of that file |
| [`source_published`](#source-columns) | timestamp[us, UTC] | always | `publishedDate` of that file |

Nested OCDS objects are stored as JSON text. `bids`, `awards`, `contracts`,
`relatedProcesses` and `tender` are **null** (not `[]`) when the release has
none.

## Reading the file

```python
import seao_api as seao

df = seao.read_opendata(["ocid", "date", "tag", "tender", "awards"])
df = seao.decode_json(df, columns=["tender"])          # decode only what you need
df["titre"] = df["tender"].map(lambda t: t and t.get("title"))
df["uuid"] = df["tender"].map(lambda t: t and t["documents"][0]["url"].rsplit("ItemId=", 1)[-1])
```

To filter on nested fields without decoding everything, use
[`filter_tenders`](../guides/filtering.md). Dates mix formats: compare them
after parsing with `pd.to_datetime(..., utc=True, format="ISO8601")`, not as
text (see [format changes](#format-changes-over-time)).

## Conventions

- **Path**: keys joined with `.`. `[]` means "each element of the list".
- **Filled**: how often the attribute is present, in words: *always*, *almost
  always*, *most rows*, *many rows*, *some rows*, *rare*. "Old platform" and
  "current platform" mark attributes that exist on only one side of SEAO's
  2024 platform change.
- **Values**: the domain of the attribute (closed list, format or example).

---

## Release columns

| Column | Type | Values | Meaning |
|---|---|---|---|
| `ocid` | string | `ocds-ec9k95-<n>` | Open Contracting id of the process. `ocds-ec9k95` is SEAO's OCDS prefix. The number is the SEAO notice id (`id` in the SEAO API). Ids of the old platform are below 2,000,000; ids of the current platform start at 20,000,000 |
| `id` | string of digits | unique within an `ocid` | Release id. It is a timestamp: on the current platform the UTC time as `YYYYMMDDHHMMSS` (`2026-11-17T14:49:56-05:00` → `20261117194956`); on the old platform the same without zero padding (`2024-01-15T13:50:33Z` → `2024115135033`). **Not unique across processes**: always use it with `ocid` |
| `date` | string, ISO 8601 | | When the release was published. Old platform: UTC with `Z`. Current platform: Québec time with offset `-04:00` or `-05:00`. For a `tender` release it is the publication date of the notice |
| `language` | string | `fr` | Language of the texts |
| `initiationType` | string | `tender` | OCDS constant |
| `tag` | list of 1–3 strings | see below | Type of release |

**`tag` values:**

| Tag | Platform | Meaning |
|---|---|---|
| `tender` | both | New notice published. Some have no `tender` object, only `buyer` and `parties` |
| `tenderUpdate` | current | Notice changed (addendum, new status, results) |
| `tenderCancellation` | current | Notice cancelled (`tender.status = cancelled`) |
| `awardUpdate` | current | Award changed |
| `contract` | both | Contract published (concluded) |
| `contractUpdate` | current | Contract changed (amendment, amount) |
| `contractTermination` | both | Contract ended (final information published) |

The update tags are often combined in one release, e.g.
`["awardUpdate", "tenderUpdate"]` or `["contractUpdate", "tenderUpdate"]`.

## parties

A list of every organisation involved in the process: the buyer, then
bidders and suppliers. Bidders and suppliers are referenced elsewhere
(`tender.tenderers`, `bids`, `awards.suppliers`) by their `id`.

| Attribute | Type | Filled | Values | Meaning |
|---|---|---|---|---|
| `parties[].id` | string | always | `OP-280`, `FO-1172439623` | Organisation id. `OP-` = public body (the buyer), `FO-` = supplier (*fournisseur*). On the current platform a supplier id is `FO-<NEQ>` when the supplier has a NEQ; otherwise, and on the old platform, it is an internal number |
| `parties[].name` | string | almost always | free text | Organisation name, as typed. **Not normalised**: the same body appears under spelling variants. A few names are digits, e-mail addresses or empty |
| `parties[].roles` | list of 1–2 strings | always | `buyer`, `tenderer`, `supplier` | Role(s) in the process. Exactly one `buyer` per row. A supplier awarded several contracts can be listed once per award (same `id`, several entries) |
| `parties[].address` | object | most parties | | Postal address |
| `parties[].address.streetAddress` | string | most | | Street, often with suite or building, sometimes with a trailing `", "` |
| `parties[].address.locality` | string | most | `Montréal`, `Québec`, ... | City |
| `parties[].address.region` | string | most | `QC`, `ON`, ... (may be `""`) | Province or state code |
| `parties[].address.countryName` | string | most | `CAN`, `USA`, `FR`, ... | Country code: mostly ISO alpha-3 for Canada and the US, alpha-2 for others. `CA` also appears as a second spelling of Canada |
| `parties[].address.postalCode` | string | most | `G1V 4M1`, `g1n 3e7`, `12345` | Postal code. Case and spacing vary; US ZIP codes are digits |
| `parties[].details` | object | almost always | may be `{}` | Extra fields |
| `parties[].details.municipal` / `.Municipal` | string | on the buyer | `"0"`, `"1"` | `"1"` = municipal body (city, transit company, ...), `"0"` = other public body. Spelled `Municipal` on the old platform, `municipal` on the current one |
| `parties[].details.neq` / `.NEQ` | string | on tenderers and suppliers, often | 10 digits | Québec enterprise number (NEQ). Spelled `NEQ` on the old platform, `neq` on the current one |

## buyer

The buyer of the process. Present in every row.

| Attribute | Type | Values | Meaning |
|---|---|---|---|
| `buyer.id` | string | `OP-<n>` | Buyer id. Always found in `parties` with role `buyer`, and equal to `tender.procuringEntity.id` |
| `buyer.name` | string | free text | Buyer name: ministries, cities, school service centres, health network, universities, government corporations, ... |

The id is more stable than the name: one `OP-` id can carry several
spellings of its name over time. Group on `buyer.id`.

## tender

The notice itself. Present in almost every row; null in some `tender`
releases.

| Attribute | Type | Filled | Values | Meaning |
|---|---|---|---|---|
| `tender.id` | string | almost always | `CA-260630-PB`, `2023-01` | Notice number given by the buyer (`numero` in the SEAO API). **Not unique** |
| `tender.title` | string | almost always | free text | Notice title |
| `tender.status` | string | always | `active`, `complete`, `cancelled` | OCDS status: `active` = open or in evaluation, `complete` = awarded or finished, `cancelled` = cancelled |
| `tender.procuringEntity.id` / `.name` | string | always | | Same id and name as `buyer` |
| `tender.items` | list of 1 object | most rows | always exactly 1 item | Classification of the notice |
| `tender.items[].id` | integer or string | with `items` | old platform: UNSPSC code (integer); current platform: SEAO category code (`C01`, `S3`, `G8`, ...) | Item id. Its meaning changed with the platform. Category codes are SEAO's `catIds` codes (G = goods, S = services, C = construction, O1 = undetermined), listed in the [search API reference](search-api.md#catids--category) |
| `tender.items[].description` | string | with `items` | | Old platform: always `Classification UNSPSC principale`. Current platform: the category label, `"C01 - Bâtiments"` |
| `tender.items[].classification.scheme` | string | with `items` | `UNSPSC` | Classification scheme |
| `tender.items[].classification.id` | string | with `items` | 8 digits (rarely 10) | Main UNSPSC code |
| `tender.items[].classification.description` | string | with `items` | | French UNSPSC label |
| `tender.items[].additionalClassifications[]` | list of objects | some rows | | Other classifications: `scheme` (`UNSPSC`, or `CATEGORY` for the SEAO category on the old platform), `id`, `description` |
| `tender.procurementMethod` | string | always | `direct`, `open`, `limited`, `selective` | OCDS method: `direct` = mutual agreement (gré à gré), `open` = public call, `limited` = invitation, `selective` = among qualified suppliers. Derived from the notice type (see below) |
| `tender.procurementMethodDetails` | string | always | SEAO notice type labels | SEAO notice type (`tpIds` in the SEAO API), see below |
| `tender.procurementMethodRationale` | string | current platform, many rows | `"Article<n> - <text>"` | Legal provision that allowed the method, mostly on direct awards (e.g. contract under the public tender threshold, single possible contractor). Municipal bodies cite the *Loi sur les cités et villes* (`LCV`) and the *Code municipal* (`CM`) |
| `tender.mainProcurementCategory` | string | most rows | `goods`, `services`, `works` | OCDS category. Missing for natures with no OCDS equivalent (`Autres`, sales, concessions, partnerships) |
| `tender.additionalProcurementCategories` | list of 1 string | almost always | see below | SEAO nature of the contract |
| `tender.tenderPeriod.startDate` | string | always | | Publication date of the notice. Usually equal to the release `date` of the first release |
| `tender.tenderPeriod.endDate` | string | many rows | | Closing date for bids. Missing for contracts awarded without a call |
| `tender.tenderPeriod.durationInDays` / `.durationInDay` | integer | many rows | days | Days between `startDate` and `endDate`. `durationInDays` on the old platform, `durationInDay` on the current one |
| `tender.numberOfTenderers` | integer | most rows | ≥ 1 | Number of bidders. Equal to the length of `tenderers` |
| `tender.tenderers[]` | list of objects | most rows | may be empty | Bidders: `id` (`FO-...`, see `parties`) and `name` |
| `tender.documents` | list of 1 object | always | always exactly 1 | Link to the notice on SEAO |
| `tender.documents[].url` | string | always | see [format changes](#format-changes-over-time) | Notice page. Its `ItemId=` parameter is the **notice UUID** used by the SEAO API (`SEAOAvisClient`, `fetch_avis`) |
| `tender.documents[].id` | string | old platform | | Equal to the release `id` |
| `tender.deliveryarea` | string | old platform | region ids, one or comma-separated (`6`, `6,3,8`) | Delivery regions, SEAO region ids ([list](search-api.md#regids--region)). Id `19` is not in the current list; it seems to mean outside Québec. Not published by the current platform |
| `tender.lots[]` | list of objects | some rows | | Lots of the notice: `id` (referenced by `bids[].relatedLots`), `title` (`Lot 01` or a description), `status` (`active`, `complete`), `contractPeriod.startDate` / `.endDate` |
| `tender.value.amount` | integer | current platform, rare | CAD | Upper bound of the estimated value band. No `currency` key |
| `tender.minValue.amount` | integer | current platform, rare | CAD | Lower bound of the estimated value band |

**Estimated value bands.** SEAO does not publish the estimated amount
itself, only a band from a fixed list (`minValue` → `value`). The bounds look
aligned with trade-agreement thresholds (inferred). A row may have a `value`
with no `minValue` (band "up to ...").

**`procurementMethodDetails` → `procurementMethod`.** The old platform uses
`'` in labels and the current one `’`, so most labels exist in two
spellings.

| `procurementMethodDetails` (notice type) | Usual `procurementMethod` |
|---|---|
| Contrat de gré à gré | `direct` (sometimes `selective` or `open`) |
| Avis d’appel d’offres | `open` (sometimes `selective`) |
| Avis d’appel d’offres régionalisé | `open` |
| Avis d’appel d’offres réservé aux petites entreprises du Québec et à celles d’ailleurs au Canada | `open` |
| Avis d’appel d’offres sur invitation | `limited` |
| Contrat à la suite d'un appel d’offres sur invitation | `limited` |
| Contrat à la suite d'un achat mandaté ou d'un regroupement d’organismes | `open` |
| Contrat relatif aux infrastructures de transport | `open` |
| Contrat conclu - Appel d’offres public non publié au SEAO | `open` or `limited` |
| Avis de demande de prix auprès des entreprises qualifiées | `selective` |

**`additionalProcurementCategories` values:** `Approvisionnement (biens)`,
`Travaux de construction`, `Services professionnels` and `Services de nature
technique` (current platform; `Services-Services professionnels` and
`Services-Services de nature technique` on the old one), `Autres`, `Services`,
`Concession`, `Partenariat`, `Vente(s) de biens meubles` /
`Vente(s) de biens immeubles` (several spellings, one with a trailing
space), and an empty string on some old-platform rows.

## bids

Bids received. In the OCDS standard bids sit in `bids.details`; SEAO
publishes the list directly.

| Attribute | Type | Filled | Values | Meaning |
|---|---|---|---|---|
| `bids[].id` | string | always | `FO-...` | **The bidder**, same id as in `parties` and `tender.tenderers`. Not a bid id: a bidder on several lots has several bids with the same `id` |
| `bids[].value` | number | almost always | | Bid amount, in the unit of `valueUnit`. Extreme values are entry errors |
| `bids[].valueUnit` | string | almost always | codes below | Unit of `value`, coded like SEAO's `uniteMontantSoumis`. Most bids are `"1"` (`$`). **Filter on `"1"` before summing amounts** |
| `bids[].conform` | string | some bids | `"1"`, `"0"`, `"2"` | Bid compliant: 1 = yes, 0 = no, 2 = probably "not evaluated" (inferred) |
| `bids[].admissible` | string | some bids | `"1"`, `"0"`, `"2"` | Bidder eligible: 1 = yes, 0 = no, 2 = probably "not evaluated" (inferred) |
| `bids[].relatedLots` | list of 1 string | bids on lots | lot ids | The lot the bid is for. Found in `tender.lots[].id` |

**`valueUnit` codes:** 1 `$`, 2 `$/AN` (per year), 3 `$/KM`, 4 `$/L`,
5 `$CH` (each), 6 `$US`, 7 `%`, 8 `$/TM` (per metric ton), 9 `$/h`,
10 `points`, 11 `$/m³`, 12 `$/m²`, 13 `$/lb`, 14 `$/kg`, 300000 `$/m lin`
(per linear metre). Codes `0`, `15` and `""` also appear; their meaning is
unknown.

## awards

Awards: contracts awarded.

| Attribute | Type | Filled | Values | Meaning |
|---|---|---|---|---|
| `awards[].id` | string | always | digits | Award id. Equal to the matching `contracts[].id` |
| `awards[].status` | string | always | `active`, `cancelled`, `pending` | Award status |
| `awards[].date` | string | almost always | | Award date, usually midnight. `0001-01-01T00:00:00-04:57` is a placeholder for an unknown date |
| `awards[].value.amount` | number | almost always | CAD | Amount awarded. Extreme values are entry errors |
| `awards[].value.currency` | string | almost always | `CAD` | Always CAD |
| `awards[].value.totalAmount` / `.totalamount` | number | some rows | CAD | Total amount, probably including options: it is almost always ≥ `amount` (inferred). `totalamount` on the old platform, `totalAmount` on the current one |
| `awards[].suppliers` | list of 1 object | always | always exactly 1 | Supplier awarded: `id` (`FO-...`, see `parties`) and `name` |

## contracts

Signed contracts.

| Attribute | Type | Filled | Values | Meaning |
|---|---|---|---|---|
| `contracts[].id` | string | always | digits | Contract id. Equal to `awardID` |
| `contracts[].awardID` | string | always | | The award this contract comes from. A few rows have `contracts` but no `awards` |
| `contracts[].status` | string | always | `active`, `terminated`, `cancelled`, `pending` | `terminated` = ended normally (final information published) |
| `contracts[].dateSigned` | string | almost always | | Date the contract was concluded. Same placeholder as `awards[].date` |
| `contracts[].period.endDate` | string | many rows | | Planned (or actual, once terminated) end date. Some `0001-12-31...` placeholders |
| `contracts[].value.amount` | number | almost always | CAD | Contract amount |
| `contracts[].value.currency` | string | almost always | `CAD` | Always CAD |
| `contracts[].amendments[]` | list of objects | current platform, some rows | | Amendments (*avenants*): `id`, `date`, `rationale` (free-text reason, e.g. quantity variations, extension) |
| `contracts[].implementation.transactions[]` | list of objects | old platform, rare | | Supplementary expenses (*dépenses supplémentaires*): `id`, `date`, `value.amount` (CAD, can be negative), `value.currency`, `source` (despite the name, the free-text reason for the expense) |

The old platform published extra spending as `implementation.transactions`;
the current one publishes `amendments`.

## relatedProcesses

Current platform, rare, always exactly one element. It links a call for
tenders or a price request to the qualification notice it relies on.

| Attribute | Type | Values | Meaning |
|---|---|---|---|
| `relatedProcesses[].id` | string | digits | SEAO notice id of the earlier process (its `ocid` is `ocds-ec9k95-<id>`) |
| `relatedProcesses[].relationship` | list of 1 string | `prior` | OCDS: the related process came before |
| `relatedProcesses[].scheme` | string | `preProcurement` | Kind of link |
| `relatedProcesses[].title` | string | | Title of the earlier notice |
| `relatedProcesses[].identifier` | string | `<id>-<notice number>` | Always starts with `id` + `-` |

## extra

The loader puts any unexpected top-level key of a release here. SEAO
releases have had none so far, so it is null in every row. A non-null value
would signal a new attribute in SEAO's format.

## Source columns

Added by the loader; not part of OCDS.

| Column | Values | Meaning |
|---|---|---|
| `source_file` | `week_YYYYMMDD_YYYYMMDD.json`, `weekly_YYYYMMDD_YYYYMMDD.json` | Title of the weekly file the row was taken from |
| `source_resource_id` | UUID | CKAN resource id of that file. There are more ids than titles, because some weeks were published twice |
| `source_published` | UTC timestamp | `publishedDate` of the file. When a release is in several files, the row from the latest file is kept |

Because the latest file wins, `source_file` is **not** the week the release
was first published. Some weekly files republish many older releases.

---

## Format changes over time

SEAO moved to a new platform during 2024. Releases from the old platform
(files until 2024) and the current one (files from 2024) differ:

| What | Old platform | Current platform |
|---|---|---|
| Notice URL in `tender.documents[].url` | `https://www.seao.ca/OpportunityPublication/avisconsultes.aspx?ItemId=<uuid>` | `https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>` |
| `tender.documents[].id` | release id | absent |
| `tender.items[].id` | UNSPSC code (integer) | SEAO category code (`"C01"`) |
| `tender.items[].description` | `Classification UNSPSC principale` | category label (`C01 - Bâtiments`) |
| SEAO category | in `additionalClassifications`, scheme `CATEGORY` | in `items[].id` |
| `parties[].details` keys | `NEQ`, `Municipal` | `neq`, `municipal` |
| Tender duration | `tenderPeriod.durationInDays` | `tenderPeriod.durationInDay` |
| Total award amount | `awards[].value.totalamount` | `awards[].value.totalAmount` |
| Release `id` | unpadded timestamp | `YYYYMMDDHHMMSS` UTC |
| `date` | UTC with `Z` | Québec time with `-04:00` / `-05:00` |
| Apostrophes in labels | `'` | `’` |
| Services nature | `Services-Services professionnels` | `Services professionnels` |
| Tags | `tender`, `contract`, `contractTermination` | also `tenderUpdate`, `tenderCancellation`, `awardUpdate`, `contractUpdate` |
| Only on this platform | `tender.deliveryarea`, `contracts[].implementation` | `tender.procurementMethodRationale`, `tender.value` / `minValue`, `contracts[].amendments`, `relatedProcesses` |

Files of 2024 contain both formats. When filtering on one of these fields,
test both spellings: `filter_tenders` uses the path you give, so pass both
(with `match="any"`, or as two filters).

## Joins and relationships

- **Inside a row**: `tender.tenderers[].id`, `bids[].id` and
  `awards[].suppliers[].id` → `parties[].id`. `contracts[].awardID` →
  `awards[].id` (same value as `contracts[].id`). `bids[].relatedLots[]` →
  `tender.lots[].id`. `buyer.id` = `tender.procuringEntity.id` → the party
  with role `buyer`.
- **Across releases**: all releases of a process share the `ocid`.
  `relatedProcesses[].id` gives the `ocid` of an earlier process.
- **To the SEAO API**: the `ItemId` of `tender.documents[0].url` is the
  notice UUID used by `SEAOAvisClient` and stored in `open_tender*.parquet`
  and `filtered_avis*.parquet`. The number in `ocid` is the notice `id` in
  those files.
- **Suppliers across processes**: `parties[].details.neq` (or `NEQ`) is the
  best key. On the current platform the `FO-` id contains the NEQ when there
  is one.

## Data quality notes

- **Names** (buyers, suppliers) are free text with spelling variants. Group
  on `id` or NEQ, not on the name.
- **Amounts** include extreme values that are entry errors (bids and awards
  in the billions). Check `valueUnit`, and cap or review outliers before
  summing.
- **Placeholder dates**: `0001-01-01T00:00:00-04:57` in `awards[].date` and
  `contracts[].dateSigned` means an unknown date (the odd offset comes from
  converting year 1 to Québec time).
- **Mixed date formats**: `Z` and `-04:00` / `-05:00` offsets. Parse dates
  before comparing or sorting; text comparison gives wrong results across
  the two formats.
- **Missing objects**: `tender` is null in some `tender` releases, and
  `items` is missing in some rows. Filters on title or classification skip
  those rows.
- **No region on the current platform**: `tender.deliveryarea` exists only
  in old-platform releases. For regions, use the live API (`regionIds` in
  search results, `regionsLivraison` in a notice's detail).
- **Addresses**: `countryName` mixes `CAN` and `CA`; `postalCode` case and
  spacing vary.
- **Suppliers missing from `parties`**: some supplier ids of
  `awards[].suppliers` have no entry in `parties`. Take the supplier name
  from `awards[].suppliers[].name`.
