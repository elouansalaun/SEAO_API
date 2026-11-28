## OPEN DATA DATABASE (`data/opendata/opendata.parquet`)

This file holds SEAO's weekly open data: every published notice and contract since 2021, in the [OCDS](https://standard.open-contracting.org/) format. One row = one OCDS **release** (a snapshot of a procurement process published at a given time).

It is built and updated by the `src/atom` package with `python main.py opendata`. How the file is built, deduplicated and logged: [atom_feed_database.md](atom_feed_database.md).

This document describes the structure of every column and of every attribute inside the JSON columns. All counts and values come from the file as analysed on 2026-11-27 (every row was parsed).

Rows per source year: 2021: 44,518, 2022: 69,166, 2023: 82,357, 2024: 148,361, 2025: 242,430, 2026 (ongoing): 219,463. The increase from 2024 comes with SEAO's new platform, which publishes update releases (`tenderUpdate`, `awardUpdate`, ...) that the old one did not.

### OCDS in short

- A **process** (`ocid`) is one SEAO notice: a call for tenders, a contract awarded by mutual agreement, etc. Its number is the SEAO notice id: `ocds-ec9k95-<id>`.
- A **release** (`id`) is what SEAO published about that process at a given `date`, labelled by its `tag` (new tender, update, award, contract, termination, ...). A process has 1 to 20 releases.
- Each release repeats the state of the process at that time: `buyer`, `parties`, `tender`, and, once they exist, `bids`, `awards`, `contracts`. To get the latest state of a process, take its release with the latest `date`.

| Releases per `ocid` | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10+ |
|---|---|---|---|---|---|---|---|---|---|---|
| Processes | 208,090 | 110,734 | 59,608 | 16,442 | 11,861 | 6,538 | 2,608 | 985 | 380 | 355 |

### Columns

| Column | Arrow type | Non-null | Content |
|---|---|---|---|
| [`ocid`](#release-columns) | string | 806,295 | Process id, `ocds-ec9k95-<SEAO notice id>` |
| [`id`](#release-columns) | string | 806,295 | Release id (a timestamp) |
| [`date`](#release-columns) | string | 806,295 | Release date, ISO 8601 |
| [`language`](#release-columns) | string | 806,295 | Always `fr` |
| [`initiationType`](#release-columns) | string | 806,295 | Always `tender` |
| [`tag`](#release-columns) | list\<string\> | 806,295 | What the release is about |
| [`parties`](#parties) | string (JSON list) | 806,295 | Every organisation involved: buyer, bidders, suppliers |
| [`buyer`](#buyer) | string (JSON object) | 806,295 | The buyer |
| [`tender`](#tender) | string (JSON object) | 790,116 | The notice: title, type, classification, dates, bidders, lots |
| [`bids`](#bids) | string (JSON list) | 278,846 | Bids received with their amount |
| [`awards`](#awards) | string (JSON list) | 638,708 | Contracts awarded: supplier, amount, date |
| [`contracts`](#contracts) | string (JSON list) | 514,336 | Signed contracts: status, amount, dates, amendments |
| [`relatedProcesses`](#relatedprocesses) | string (JSON list) | 16,687 | Earlier process this one depends on (qualification) |
| [`extra`](#extra) | string (JSON object) | 0 | Other top-level keys of the release. Always null: SEAO releases have no other key |
| [`source_file`](#source-columns) | string | 806,295 | Title of the weekly file the row comes from |
| [`source_resource_id`](#source-columns) | string | 806,295 | CKAN resource id of that file |
| [`source_published`](#source-columns) | timestamp[us, UTC] | 806,295 | `publishedDate` of that file |

The nested OCDS objects are stored as JSON text. `bids`, `awards`, `contracts`, `relatedProcesses` and `tender` are null (not `[]`) when the release has none. Every JSON cell parses (checked on all rows).

### Reading the file

The file is 275 MB compressed and several GB once loaded. Read only the columns you need:

```python
import json
import pandas as pd

df = pd.read_parquet("data/opendata/opendata.parquet", columns=["ocid", "date", "tag", "tender", "awards"])
tender = df["tender"].map(lambda s: json.loads(s) if s else None)
df["titre"] = tender.map(lambda t: t and t.get("title"))
df["uuid"] = tender.map(lambda t: t and t["documents"][0]["url"].rsplit("ItemId=", 1)[-1])

# Latest release of each process
latest = df.sort_values("date").groupby("ocid").tail(1)
```

`filter_tenders` in [src/database/filter.py](../src/database/filter.py) filters on any nested path without writing the parsing yourself, e.g. `filter_tenders(df, title_contains="véhicule", buyer_contains="montreal")`.

Dates mix formats: compare them after parsing with `pd.to_datetime(..., utc=True)`, not as strings (see [format changes](#format-changes-over-time)).

### How to read the attribute tables

- **Path**: keys joined with `.`. `[]` means "each element of the list".
- **Present in**: number of rows where the attribute exists. When the attribute is inside a list, the number in brackets is the number of elements that have it.
- **Values seen**: distinct values with their counts, or a range.

---

### Release columns

| Column | Type | Values seen | Meaning |
|---|---|---|---|
| `ocid` | string, 16–20 chars | 417,611 distinct, `ocds-ec9k95-8214` → `ocds-ec9k95-20185066` | Open Contracting id of the process. `ocds-ec9k95` is SEAO's OCDS prefix (the only one in the file). The number is the SEAO notice id (`id` in the SEAO API; checked on the 94 notices of `filtered_avis_vehicules_mtl.parquet`). Ids of the old SEAO platform go up to about 1,850,000; ids of the current platform start at 20,000,000 |
| `id` | string of digits, 9–14 chars | 806,295 distinct within their `ocid` | Release id. It is a timestamp: on the current platform the UTC time as `YYYYMMDDHHMMSS` (`2026-11-17T14:49:56-05:00` → `20261117194956`). On the old platform the same without zero padding (`2024-01-15T13:50:33Z` → `2024115135033`). Not unique across processes: always use it with `ocid` |
| `date` | string, ISO 8601 | 2004-05-31 → 2026-11-22 | When the release was published. Old platform: UTC with `Z` (344,241 rows). Current platform: Québec time with offset `-04:00` (313,709) or `-05:00` (148,345). For a `tender` release it is the publication date of the notice |
| `language` | string | `fr` (806,295) | Language of the texts |
| `initiationType` | string | `tender` (806,295) | OCDS constant |
| `tag` | list of 1–3 strings | see table below | Type of release |

**`tag` combinations**:

| `tag` | Rows | Years | Meaning |
|---|---|---|---|
| `tender` | 54,189 | all | New notice published. 16,179 of them have no `tender` object: only `buyer`, and `parties` with the buyer alone |
| `tenderUpdate` | 261,364 | 2024+ | Notice changed (addendum, new status, results) |
| `tenderCancellation` | 17,180 | 2024+ | Notice cancelled (`tender.status = cancelled`) |
| `awardUpdate` | 13,588 | 2024+ | Award changed |
| `awardUpdate,tenderUpdate` | 34,930 | 2024+ | |
| `contract` | 214,778 | all | Contract published (concluded) |
| `contractUpdate` | 4,343 | 2024+ | Contract changed (amendment, amount) |
| `contractUpdate,tenderUpdate` | 90,669 | 2024+ | |
| `awardUpdate,contractUpdate` | 169 | 2024+ | |
| `awardUpdate,contractUpdate,tenderUpdate` | 2,132 | 2024+ | |
| `contractTermination` | 112,953 | all | Contract ended (final information published) |

Total tags: `tenderUpdate` 389,095, `contract` 214,778, `contractTermination` 112,953, `contractUpdate` 97,313, `tender` 54,189, `awardUpdate` 50,819, `tenderCancellation` 17,180.

### parties

A list of every organisation involved in the process: 1 to 425 per row (mean 2.8), 2,250,857 in total. Bidders and suppliers are referenced elsewhere (`tender.tenderers`, `bids`, `awards.suppliers`) by their `id`.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `parties[].id` | string | 806,295 (2,250,857) | `OP-280`, `FO-1172439623`, ... | Organisation id. `OP-` = public body (organisme public, the buyer; 806,295), `FO-` = supplier (fournisseur; 1,444,562). On the current platform a supplier id is `FO-<NEQ>` when the supplier has a NEQ (all 92,321 such ids checked in 3 row groups); otherwise, and on the old platform, it is an internal number |
| `parties[].name` | string | 806,295 (2,250,850) | 0–253 chars | Organisation name, as typed. Not normalised: the same buyer appears under variants (`Ministère des Transports et de la Mobilité durable` / `... mobilité durable`). 143 names are only digits, 19 are email addresses, 4 are empty |
| `parties[].roles` | list of 1–2 strings | 806,295 (2,250,857) | `buyer` (806,295), `tenderer` (747,982 alone), `supplier` (688,838 alone), `tenderer`+`supplier` (7,742) | Role(s) in the process. Exactly one `buyer` per row. A supplier awarded several contracts in the process can be listed once per award (same `id`, several entries). In a sample of half the row groups, 10% of the supplier ids of `awards` had no entry in `parties` |
| `parties[].address` | object | 764,756 (2,122,851) | | Postal address. Missing for 128,006 parties |
| `parties[].address.streetAddress` | string | 764,728 (2,101,610) | 1–122 chars | Street, often with suite or building and a trailing `", "` |
| `parties[].address.locality` | string | 757,830 (2,035,053) | Montréal 114,501, Québec 80,593, Laval 24,044, ... | City |
| `parties[].address.region` | string | 762,873 (2,107,091) | 68 distinct: `QC` 2,038,906, `ON` 54,089, `BC` 2,862, `AB` 1,990, ..., `""` 399 | Province or state code |
| `parties[].address.countryName` | string | 764,616 (2,121,658) | 88 distinct: `CAN` 2,100,458, `USA` 14,868, `FR` 2,241, `CA` 795, `GB` 661, `DE` 455, ... | Country code. Mostly ISO alpha-3 for Canada and the US, alpha-2 for the others; `CA` (795) is a second spelling of Canada |
| `parties[].address.postalCode` | string | 759,467 (2,083,787) | 1–12 chars | Postal code. Case and spacing vary (`G1V 4M1`, `g1n 3e7`, `H7V 1R2`); US ZIP codes are digits (15,230) |
| `parties[].details` | object | 806,295 (2,179,514) | | Extra fields. Empty `{}` for 71,343 parties |
| `parties[].details.municipal` / `.Municipal` | string | 558,189 / 248,106 | `"0"` (478,786), `"1"` (327,509) | On the buyer only: `"1"` = municipal body (city, transit company, ...), `"0"` = other public body. Spelled `Municipal` until 2024, `municipal` from 2024 |
| `parties[].details.neq` / `.NEQ` | string | 367,792 / 209,569 rows (966,332 / 406,887) | 10 digits (`1145755295`) | On tenderers and suppliers only: Québec enterprise number (NEQ). Spelled `NEQ` until 2024, `neq` from 2024 |

### buyer

The buyer of the process. Present in every row.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `buyer.id` | string | 806,295 | `OP-280` (5,081), `OP-13474` (2,407), ... | Buyer id. Always found in `parties` with role `buyer`, and always equal to `tender.procuringEntity.id` (checked on every row) |
| `buyer.name` | string | 806,295 | 2,251 distinct, 6–172 chars | Buyer name. Most frequent: Ministère des Transports et de la Mobilité durable (several spellings), Ville de Québec, Société de transport de Montréal, Ville de Laval, Université Laval |

The id is more stable than the name: one `OP-` id can carry several spellings of its name over time.

### tender

The notice itself. Present in 790,116 rows. Null in 16,179 `tender`-tagged releases.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `tender.id` | string | 790,103 | 1–25 chars, e.g. `CA-260630-PB`, `2023-01` | Notice number given by the buyer (`numero` in the SEAO API). Not unique: `2023-01` appears 27 times |
| `tender.title` | string | 790,101 | 1–240 chars | Notice title |
| `tender.status` | string | 790,116 | `complete` 643,169, `active` 129,767, `cancelled` 17,180 | OCDS status: `active` = open or in evaluation, `complete` = awarded or finished, `cancelled` = cancelled |
| `tender.procuringEntity.id` / `.name` | string | 790,116 | | Same id and name as `buyer` (checked) |
| `tender.items` | list of 1 object | 737,652 | always exactly 1 item | Classification of the notice. Missing in 52,464 rows |
| `tender.items[].id` | integer or string | 737,652 | old platform: UNSPSC code as an integer (207,248); current platform: SEAO category code as a string (530,404: `C01` 89,934, `S3` 46,574, `C02` 44,500, `S9` 41,984, `G8` 25,561, ...) | Item id. Its meaning changed with the platform (see [format changes](#format-changes-over-time)). The category codes are SEAO's `catIds` codes (G = goods, S = services, C = construction, O1 = undetermined), listed in [seao_search_api.md](seao_search_api.md#catids--category) |
| `tender.items[].description` | string | 737,652 | 59 distinct | Old platform: always `Classification UNSPSC principale`. Current platform: the category label, `"C01 - Bâtiments"` |
| `tender.items[].classification.scheme` | string | 737,652 | `UNSPSC` | Classification scheme |
| `tender.items[].classification.id` | string | 737,652 | 8 digits (112 with 10 chars) | Main UNSPSC code. Most frequent: 72000000 construction services, 81100000 engineering services, 72100000 building construction, 72131700 civil works |
| `tender.items[].classification.description` | string | 737,652 | 1–197 chars | French UNSPSC label |
| `tender.items[].additionalClassifications` | list of 1–9 objects | 373,454 (532,388) | | Other classifications |
| `tender.items[].additionalClassifications[].scheme` | string | 373,454 (532,388) | `UNSPSC` 325,317, `CATEGORY` 207,071 | `UNSPSC` = additional UNSPSC code. `CATEGORY` = the SEAO category (on the old platform, where `items[].id` is a UNSPSC code) |
| `tender.items[].additionalClassifications[].id` | string | 373,454 (532,388) | UNSPSC codes, or category codes `C01` ... `S19` | Code |
| `tender.items[].additionalClassifications[].description` | string | 373,454 (532,388) | 3–152 chars | Label |
| `tender.procurementMethod` | string | 790,116 | `direct` 360,615, `open` 351,699, `limited` 72,974, `selective` 4,828 | OCDS method: `direct` = mutual agreement (gré à gré), `open` = public call, `limited` = invitation, `selective` = among qualified suppliers. Derived from the notice type, see the table below |
| `tender.procurementMethodDetails` | string | 790,116 | 17 distinct | SEAO notice type label (`tpIds` in the SEAO API), see the table below |
| `tender.procurementMethodRationale` | string | 206,542 (2024+) | 82 distinct, 37–414 chars | Legal provision that allowed the method, `"Article<n> - <text>"`. Mostly on direct awards: `Article14 - Contrat dont le montant est inférieur au seuil d’appel d’offres public` (123,131), `ArticleAutre disposition` (36,924), `Article13 - Paragraphe 2°: Un seul contractant est possible ...` (8,512). Municipal bodies cite the Loi sur les cités et villes (`573.3 ... (LCV)`) and the Code municipal (`(CM)`) |
| `tender.mainProcurementCategory` | string | 765,351 | `services` 355,908, `goods` 220,151, `works` 189,292 | OCDS category. Missing (40,944) for natures with no OCDS equivalent (`Autres`, sales, concessions, partnerships) |
| `tender.additionalProcurementCategories` | list of 1 string | 786,786 | 16 distinct, see below | SEAO nature of the contract |
| `tender.tenderPeriod.startDate` | string | 790,116 | 2004-05-31 → 2026-11-22 | Publication date of the notice. Equal to the release `date` in 99% of the rows checked (265,819 of 268,514) |
| `tender.tenderPeriod.endDate` | string | 352,674 | 2004-06-21 → 2027-03-09 | Closing date for bids. Missing for contracts awarded without a call |
| `tender.tenderPeriod.durationInDays` / `.durationInDay` | integer | 72,140 / 280,194 | 1–393 / 1–578 days, mean ~31–34 | Days between `startDate` and `endDate` (checked: equal in 112,618 of 112,626 sampled rows, 8 off by one). Spelled `durationInDays` until 2024, `durationInDay` from 2024 |
| `tender.numberOfTenderers` | integer | 684,654 | 1–223, `1` in 447,297 rows | Number of bidders. Always equal to the length of `tenderers` |
| `tender.tenderers` | list of 0–223 objects | 689,136 (1,429,099) | | Bidders. An empty list in 4,482 rows |
| `tender.tenderers[].id` | string | 684,654 (1,429,099) | `FO-...` | Bidder id, see `parties` |
| `tender.tenderers[].name` | string | 684,654 (1,429,092) | most frequent: LES SERVICES EXP INC. 428, Eurovia Québec Construction Inc. 352, CIMA+ 341, WSP CANADA INC. 340 | Bidder name |
| `tender.documents` | list of 1 object | 790,116 | always exactly 1 | Link to the notice on SEAO |
| `tender.documents[].url` | string | 790,116 | 101–105 chars | Notice page. Old platform: `https://www.seao.ca/OpportunityPublication/avisconsultes.aspx?ItemId=<uuid>` (231,927). Current platform: `https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>` (558,189). The `ItemId` is the notice UUID used by the SEAO API (`SEAOAvisClient`, [filtered_avis_parquet_structure.md](filtered_avis_parquet_structure.md)) |
| `tender.documents[].id` | string | 231,927 (old platform only) | | Equal to the release `id` (checked on every row) |
| `tender.deliveryarea` | string | 224,048 (until 2024) | region ids: one (`6` 59,346) or comma-separated (`6,3,8,...` 9,790 rows) | Delivery regions, SEAO region ids (`regIds`: 6 Montréal, 3 Capitale-Nationale, 16 Montérégie, ...; [list](seao_search_api.md#regids--region)). Ids 1–19 appear. `19` (646 mentions) is not in the current list; its notices are about missions abroad (Barcelona, Düsseldorf), so it seems to mean outside Québec. `18` appears 50 times. Not published by the current platform |
| `tender.lots` | list of 1–256 objects | 26,474 (150,539) | | Lots of the notice |
| `tender.lots[].id` | string | 26,474 (150,539) | digits | Lot id, referenced by `bids[].relatedLots` |
| `tender.lots[].title` | string | 26,474 (150,539) | `Lot 01`, `Lot 02`, ... or a description | Lot name |
| `tender.lots[].status` | string | 24,402 (139,264) | `complete` 101,430, `active` 37,834 | Lot status |
| `tender.lots[].contractPeriod.startDate` / `.endDate` | string | 14,053 (63,878) / 4,486 (18,319) | | Planned contract period of the lot |
| `tender.value.amount` | integer | 8,904 (2024+) | 24,999 → 999,999,999, 60 distinct | Upper bound of the estimated value band, CAD. No `currency` key |
| `tender.minValue.amount` | integer | 8,889 (2024+) | 25,000 → 50,000,000, 59 distinct | Lower bound of the estimated value band, CAD |

**Estimated value bands**: SEAO does not publish the estimated amount itself, only a band from a fixed list. Most frequent (`minValue` → `value`): 133,800 → 334,399 (1,350), 706,700 → 6,684,999 (1,282), 353,300 → 627,199 (820), 33,400 → 99,999 (699), 736,000 → 6,943,899 (655), 139,000 → 347,399 (538). 58 rows have a `value` but no `minValue` (band "up to 33,399"). The bounds look aligned with the trade-agreement thresholds (inferred).

**`procurementMethod` × `procurementMethodDetails`** (apostrophes: the old platform uses `'`, the current one `’`, so most labels appear twice):

| `procurementMethodDetails` | `procurementMethod` | Rows |
|---|---|---|
| Contrat de gré à gré | direct 360,615; selective 3,475; open 550 | 364,640 |
| Avis d’appel d’offres / Avis d'appel d'offres | open 328,446; selective 1,238 | 329,684 |
| Contrat à la suite d'un appel d’offres sur invitation / Contrat suite à un appel d'offres sur invitation | limited | 63,771 |
| Contrat à la suite d'un achat mandaté ou d'un regroupement d’organismes / Contrat suite à un achat mandaté ou à un regroupement d'organismes | open | 16,563 |
| Avis d’appel d’offres sur invitation / Avis d'appel d'offres sur invitation | limited | 9,156 |
| Avis d’appel d’offres régionalisé / Avis d'appel d'offres régionalisé | open 3,828; selective 3 | 3,831 |
| Contrat relatif aux infrastructures de transport | open | 1,569 |
| Avis d’appel d’offres réservé aux petites entreprises du Québec et à celles d’ailleurs au Canada | open | 628 |
| Contrat conclu - Appel d’offres public non publié au SEAO | open 114; limited 47 | 161 |
| Avis de demande de prix auprès des entreprises qualifiées | selective 112; open 1 | 113 |

**`additionalProcurementCategories`**: `Approvisionnement (biens)` 220,150, `Travaux de construction` 189,291, `Services professionnels` 128,376 (2024+), `Services de nature technique` 116,783 (2024+), `Services-Services professionnels` 62,128 (until 2024), `Services-Services de nature technique` 48,481 (until 2024), `Autres` 20,161, empty string 3,330 (until 2024), `Ventes de biens immeubles` 538 and `Vente de biens immeubles` 149, `Concession` 238, `Ventes de biens meubles ` (trailing space) 228 and `Vente de biens meubles` 53, `Services` 140, `Partenariat` 68, plus 2 combined values. Two spellings exist for services and sales because of the platform change.

### bids

Bids received. Present in 278,846 rows, 1 to 1,806 per row (mean 4.3), 1,190,382 in total. In the OCDS standard bids sit in `bids.details`; SEAO publishes the list directly.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `bids[].id` | string | 278,846 (1,190,382) | `FO-...` | The bidder: same id as in `parties` and `tender.tenderers`. Not a bid id: a bidder on several lots has several bids with the same `id` |
| `bids[].value` | number | 278,188 (1,179,505) | 0.002 → 28,700,000,000 | Bid amount in the unit of `valueUnit`. The largest values are entry errors |
| `bids[].valueUnit` | string | 278,763 (1,190,010) | `1` 1,168,696, `9` 7,281, `2` 4,344, `10` 4,057, `8` 2,188, `7` 1,136, `4` 608, `11` 581, `5` 271, `6` 239, `3` 180, `12` 147, `15` 87, `300000` 78, `14` 60, `13` 28, `0` 27, `""` 2 | Unit of `value`, coded like SEAO's `uniteMontantSoumis`: 1 `$`, 2 `$/AN`, 3 `$/KM`, 4 `$/L`, 5 `$CH` (each), 6 `$US`, 7 `%`, 8 `$/TM`, 9 `$/h`, 10 `points`, 11 `$/m³`, 12 `$/m²`, 13 `$/lb`, 14 `$/kg`, 300000 `$/m lin`. `0` and `15` are not in that list. Filter on `"1"` before summing amounts |
| `bids[].conform` | string | 94,139 (398,417) | `"1"` 382,097, `"0"` 16,291, `"2"` 29 | Bid compliant: 1 = yes, 0 = no, 2 = probably "not evaluated" (inferred) |
| `bids[].admissible` | string | 46,901 (182,861) | `"1"` 177,626, `"0"` 5,224, `"2"` 11 | Bidder eligible: 1 = yes, 0 = no, 2 = probably "not evaluated" (inferred) |
| `bids[].relatedLots` | list of 1 string | 21,771 (393,310) | lot ids | The lot the bid is for. Always found in `tender.lots[].id` (checked on every bid) |

### awards

Awards (contracts awarded). Present in 638,708 rows, 1 to 1,221 per row, 759,673 in total.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `awards[].id` | string | 638,708 (759,673) | digits, unique | Award id. Equal to the matching `contracts[].id` |
| `awards[].status` | string | 638,708 (759,673) | `active` 757,996, `cancelled` 1,556, `pending` 121 | Award status |
| `awards[].date` | string | 638,445 (759,012) | → 2027-02-12; placeholder `0001-01-01T00:00:00-04:57` | Award date, usually midnight |
| `awards[].value.amount` | number | 636,022 (746,901) | 0.005 → 202,330,012,401 | Amount awarded, CAD. The largest values are entry errors |
| `awards[].value.currency` | string | 636,978 (756,655) | `CAD` | Always CAD |
| `awards[].value.totalAmount` / `.totalamount` | number | 26,392 / 14,873 rows (39,006 / 20,115) | 0.01 → 1,488,614,878 | Total amount, probably including options: it is ≥ `amount` in 58,249 of 59,000 cases (inferred). Spelled `totalamount` until 2024, `totalAmount` from 2024 |
| `awards[].suppliers` | list of 1 object | 638,708 (759,673) | always exactly 1 | Supplier awarded |
| `awards[].suppliers[].id` | string | 638,708 (759,673) | `FO-...` | Supplier id, see `parties` |
| `awards[].suppliers[].name` | string | 638,708 (759,667) | most frequent: LES SERVICES EXP INC. 230, CIMA+ 176, WSP CANADA INC. 172, Englobe Corp. 169 | Supplier name |

### contracts

Signed contracts. Present in 514,336 rows, 1 to 441 per row, 598,048 in total.

| Attribute | Type | Present in | Values seen | Meaning |
|---|---|---|---|---|
| `contracts[].id` | string | 514,336 (598,048) | digits | Contract id. Always equal to `awardID` |
| `contracts[].awardID` | string | 514,336 (598,048) | | The award this contract comes from. When the row has `awards`, found there for 596,374 contracts and missing for 202. 1,084 rows have `contracts` but no `awards` |
| `contracts[].status` | string | 514,336 (598,048) | `active` 317,251, `terminated` 278,343, `cancelled` 1,506, `pending` 948 | `terminated` = ended normally (final information published) |
| `contracts[].dateSigned` | string | 514,280 (597,965) | → 2026-11-20; placeholder `0001-01-01T00:00:00-04:57` | Date the contract was concluded |
| `contracts[].period.endDate` | string | 338,371 (413,994) | → 2046-06-29; some `0001-12-31...` placeholders | Planned (or actual, once terminated) end date |
| `contracts[].value.amount` | number | 510,682 (582,688) | 0.001 → 202,330,012,401 | Contract amount, CAD |
| `contracts[].value.currency` | string | 514,326 (597,981) | `CAD` | Always CAD |
| `contracts[].amendments` | list of 1–312 objects | 33,038 (90,374) (2024+) | | Amendments (avenants) |
| `contracts[].amendments[].id` | string | 33,038 (90,374) | | Amendment id |
| `contracts[].amendments[].date` | string | 33,038 (90,374) | | Amendment date |
| `contracts[].amendments[].rationale` | string | 33,038 (90,374) | 1–300 chars | Reason, free text (`Dépassement relié à des variations de quantité ...`, `Avenant 1 - Prolongation du contrat ...`) |
| `contracts[].implementation.transactions` | list of 1 object | 11,093 (11,157) (until 2024) | | Supplementary expenses (dépenses supplémentaires) |
| `contracts[].implementation.transactions[].id` | string | 11,093 (11,157) | | Transaction id |
| `contracts[].implementation.transactions[].date` | string | 11,088 (11,152) | | Date of the expense |
| `contracts[].implementation.transactions[].value.amount` | number | 10,920 (10,984) | −219,036.38 → 122,000,000 | Amount of the expense, CAD. Can be negative (reduction) |
| `contracts[].implementation.transactions[].value.currency` | string | 10,920 (10,984) | `CAD` | |
| `contracts[].implementation.transactions[].source` | string | 11,093 (11,157) | 1–300 chars | Not a source: the reason for the expense, free text (`Dépassement relié à des modifications au contrat ...`, `Condition imprévisible de chantier`) |

The old platform published extra spending as `implementation.transactions` (files until 2024); the current one publishes `amendments` (files from 2024).

### relatedProcesses

Present in 16,687 rows (2024+), always exactly 1 element. It links a call for tenders or a price request to the qualification notice it relies on.

| Attribute | Type | Values seen | Meaning |
|---|---|---|---|
| `relatedProcesses[].id` | string | 6–8 digits | SEAO notice id of the earlier process (so its `ocid` is `ocds-ec9k95-<id>`) |
| `relatedProcesses[].relationship` | list of 1 string | `prior` | OCDS: the related process came before |
| `relatedProcesses[].scheme` | string | `preProcurement` | Kind of link |
| `relatedProcesses[].title` | string | `Qualification de prestataires de services en ingénierie`, ... | Title of the earlier notice |
| `relatedProcesses[].identifier` | string | `1333465-SA-191125-ME` | `<id>-<notice number>` of the earlier notice (always starts with `id` + `-`) |

### extra

Null in every row. The loader puts any unexpected top-level key of a release here; SEAO releases have none.

### Source columns

Added by the loader, not part of OCDS.

| Column | Values seen | Meaning |
|---|---|---|
| `source_file` | 294 distinct, `week_20250915_20250921.json` (29,496 rows), ... | Title of the weekly file the row was taken from. `week_*` (790,594 rows) and `weekly_*` (15,701) are the two title forms used by SEAO |
| `source_resource_id` | 314 distinct UUIDs | CKAN resource id of the file. More than titles because some weeks were published twice |
| `source_published` | 2021-05-14 15:30:14 → 2026-11-23 06:18:06 UTC | `publishedDate` of the file. When a release is in several files, the row from the latest file is kept |

A release is kept from the most recent file that contains it, so `source_file` is not the week the release was first published. The week of 2025-09-15 holds 29,496 rows, probably because that file republished many older releases.

---

### Format changes over time

SEAO moved to a new platform during 2024. Releases from the old platform (files 2021 → 2024) and the new one (files 2024 → 2026) differ:

| What | Old platform (until 2024) | Current platform (from 2024) |
|---|---|---|
| Notice URL in `tender.documents[].url` | `https://www.seao.ca/OpportunityPublication/avisconsultes.aspx?ItemId=<uuid>` | `https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>` |
| `tender.documents[].id` | release id | absent |
| `tender.items[].id` | UNSPSC code (integer) | SEAO category code (`"C01"`) |
| `tender.items[].description` | `Classification UNSPSC principale` | category label (`C01 - Bâtiments`) |
| SEAO category | in `additionalClassifications` with scheme `CATEGORY` | in `items[].id` |
| `parties[].details` keys | `NEQ`, `Municipal` | `neq`, `municipal` |
| Tender duration | `tenderPeriod.durationInDays` | `tenderPeriod.durationInDay` |
| Total award amount | `awards[].value.totalamount` | `awards[].value.totalAmount` |
| Release `id` | unpadded timestamp | `YYYYMMDDHHMMSS` UTC |
| `date` | UTC with `Z` | Québec time with `-04:00` / `-05:00` |
| Apostrophes in labels | `'` | `’` |
| Services nature | `Services-Services professionnels` | `Services professionnels` |
| Tags | `tender`, `contract`, `contractTermination` | also `tenderUpdate`, `tenderCancellation`, `awardUpdate`, `contractUpdate` |
| Only on this platform | `tender.deliveryarea`, `contracts[].implementation` | `tender.procurementMethodRationale`, `tender.value` / `minValue`, `contracts[].amendments`, `relatedProcesses` |

Year 2024 contains both formats. When filtering on one of these fields, test both spellings (`filter_tenders` in [src/database/filter.py](../src/database/filter.py) uses the path you give, so pass both).

### Joins and relationships

- **Inside a row**: `tender.tenderers[].id`, `bids[].id`, `awards[].suppliers[].id` → `parties[].id`. `contracts[].awardID` → `awards[].id` (same value as `contracts[].id`). `bids[].relatedLots[]` → `tender.lots[].id`. `buyer.id` = `tender.procuringEntity.id` → the party with role `buyer`.
- **Across releases**: all releases of a process share the `ocid`. `relatedProcesses[].id` gives the `ocid` of an earlier process.
- **To the SEAO API**: the `ItemId` of `tender.documents[0].url` is the notice UUID (`uuid`) used by `SEAOAvisClient` and stored in `open_tender_*.parquet` and `filtered_avis_*.parquet`. The number in `ocid` is the notice `id` in those files.
- **Suppliers across processes**: `parties[].details.neq` (or `NEQ`) is the best key. On the current platform the `FO-` id contains the NEQ when there is one.

### Data quality notes

- Names (buyers, suppliers) are free text with spelling variants. Group on `id` or NEQ, not on the name.
- Amounts have extreme values (bids up to 28.7 billion, awards up to 202 billion CAD) that are entry errors. Check `valueUnit` and cap or review outliers before summing.
- `0001-01-01T00:00:00-04:57` in `awards[].date` and `contracts[].dateSigned` is a placeholder for an unknown date (the odd offset comes from converting year 1 to Québec time).
- Dates mix `Z` and `-04:00` / `-05:00` offsets. Parse them before comparing or sorting; string comparison gives wrong results across the two formats.
- `tender` is null in 16,179 `tender` releases, and `items` is missing in 52,464 rows. Filters on title or classification skip those rows.
- `tender.deliveryarea` exists only until 2024: there is no region information in releases from the current platform.
- `countryName` mixes `CAN` and `CA`; `postalCode` case and spacing vary.
- About 10% of the supplier ids in `awards[].suppliers` have no entry in `parties` (sample of half the file). Take the supplier name from `awards[].suppliers[].name`, not from `parties`.
