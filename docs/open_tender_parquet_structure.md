## OPEN TENDER DATABASE (`data/custom/open_tender_<suffix>.parquet`)

This file holds the **tenders open at the time of the run** that match a set of SEAO search criteria, with the full detail of each notice. One row = one SEAO notice (avis).

It is written by `fetch_open_tenders` in [src/api/main.py](../src/api/main.py), run with `python main.py open <criteria> suffix=<name>`. Each run with the same suffix replaces the file, so it always holds the result of the latest search. Usage and options: [live_api_usage.md](live_api_usage.md).

This document describes the structure of every column and of every attribute inside the JSON columns. All counts and values come from `data/custom/open_tender_mtl_laval_s7.parquet`, analysed on 2026-11-27. With only 8 rows, many attributes are empty here; they are filled for other notices. The result tabs (`conclusion_contrat`, `resultats_ouverture`, `information_finale`, `depenses_supplementaires`) are always empty for open tenders, because results only exist after closing. Their structure is documented in [filtered_avis_parquet_structure.md](filtered_avis_parquet_structure.md).

### At a glance

| | |
|---|---|
| Rows | 8 notices |
| Columns | 38 |
| Size | 53 KB, zstd compression, 1 row group |
| One row per | SEAO notice (`uuid`) |
| Primary key | `uuid` (unique). `id` is unique too |
| Fetched | 2026-11-27 21:06:54 UTC (`fetched_at`, the same value on every row) |

### How the rows were selected

The run is logged in `data/custom/log.txt`:

```
OPEN_SEARCH  criteria={"categories": [43], "regions": [6, 13]}  found=8  fetched=8  failed=0  capped=False
             file=open_tender_mtl_laval_s7.parquet
```

i.e. `python main.py open regIds=6,13 catIds=43 suffix=mtl_laval_s7`:

1. `SEAOClient.open_tenders(categories=[43], regions=[6, 13])` searched SEAO for open tenders: status 6 (Publié), SEAO's open notice types, closing today or later, category 43 (S7 - Services de santé et services sociaux), delivery region Montréal (6) or Laval (13). 8 notices matched. `capped=False`: the search did not hit SEAO's 2,000-result limit, so the list is complete.
2. `SEAOAvisClient.get_avis_full(uuid)` fetched the details of each notice (`identite`, `consulter`, `historique`, plus any result tab whose flag is true; none here), 4 notices in parallel, 2 requests/s in total.
3. Each row is the search result row, plus labels for the id fields, plus one JSON text column per detail section.

A notice matches a region filter if **any** of its delivery regions matches: one row here is delivered in all 17 regions.

### What the 8 notices are

| `numero` | Type | Buyer | Published | Closes (UTC) |
|---|---|---|---|---|
| 2026-1986 | 17 Avis d’appel d’offres régionalisé | Santé Québec - Centre-Sud-de-l’Île-de-Montréal Universitaire | 2026-11-20 | 2026-12-22 16:00 |
| 703101536 | 3 Avis d’appel d’offres | Commission des normes, de l'équité, de la santé et de la sécurité du travail | 2026-11-20 | 2026-12-15 19:00 |
| 2026-0424-AI | 2 Avis d’intention | Santé Québec Laval | 2026-11-20 | 2026-12-02 04:59 |
| CO2027-6186-AI | 7 Avis d’appel d’intérêt | Santé Québec Centre-Ouest-de-l’Île-de-Montréal Universitaire | 2026-11-18 | 2026-12-04 15:00 |
| CRW25073 | 3 Avis d’appel d’offres | Université Concordia | 2026-11-13 | 2026-12-03 19:00 |
| 26-851219-2137 | 3 Avis d’appel d’offres | Santé Québec – Centre hospitalier de l’Université de Montréal | 2026-11-04 | 2026-12-03 19:00 |
| CSI2627-117 | 3 Avis d’appel d’offres | Centre de Santé Inuulitsivik. | 2026-11-02 | 2026-12-14 18:00 |
| 2026-1978 | 17 Avis d’appel d’offres régionalisé | Santé Québec - Centre-Sud-de-l’Île-de-Montréal Universitaire | 2026-09-28 | 2026-12-01 16:00 |

All are status 6 (Publié), category 43, not archived, not suspended.

### Columns

The first 25 columns are the search result row from `GET /prod/api/recherche` copied as is (field meanings: [seao_search_api.md](seao_search_api.md#response)). Columns whose name ends in `Utc` are converted to UTC timestamps. Then come 4 label columns, 7 JSON detail columns, and 2 run columns.

| Column | Arrow type | Non-null | Values seen | Content |
|---|---|---|---|---|
| `uuid` | string | 8 | 8 distinct | Notice UUID. Key for `SEAOAvisClient` and for the page `https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>` |
| `id` | int64 | 8 | 20,173,279 → 20,184,959 | Internal SEAO notice id. Open-data `ocid` = `ocds-ec9k95-<id>` |
| `titre` | string | 8 | 29–97 chars | Title |
| `numero` | string | 8 | 8 distinct | Notice number given by the buyer |
| `nomDonneurOuvrage` | string | 8 | 7 distinct | Buyer name |
| `donneurOuvrageUUID` | string | 8 | 7 distinct | Buyer UUID. Can be passed as `buyer_ids=[...]` (`selDoIds`) to the search |
| `donneurOuvrageTransfertUUID` | string | 8 | always the all-zero UUID | UUID of the buyer the notice was transferred to. All-zero = not transferred |
| `organisationSousTypeId` | int64 | 8 | 6 (6), 1 (1), 5 (1) | Buyer category: 1 Ministères et organismes, 5 Universités, 6 Réseau de la santé et des services sociaux. See [code list](seao_search_api.md#dosoustpid--buyer-category) |
| `categorieId` | int64 | 8 | 43 (8) | SEAO category (`catIds`). Label in `categorie` |
| `datePublicationUtc` | timestamp[ns, UTC] | 8 | 2026-09-28 → 2026-11-20 | Publication date |
| `dateFermetureUtc` | timestamp[ns, UTC] | 8 | 2026-12-01 → 2026-12-22 | Closing date and time for bids |
| `typeAvisId` | int64 | 8 | 3 (4), 17 (2), 2 (1), 7 (1) | Notice type. Label in `type_avis` |
| `statutAvisId` | int64 | 8 | 6 (8) | Status. Label in `statut` |
| `regionIds` | list\<int64\> | 8 | 1–17 ids per row; 6 in 7 rows, 13 in 2 | Delivery regions (`regIds`). Labels in `regions` |
| `canBeOrdered` | bool | 8 | true (8) | The tender documents can be ordered on SEAO |
| `depotStvePermis` | bool | 8 | true (7), false (1) | Electronic bid submission through SEAO is allowed |
| `isPublic` | bool | 8 | true (8) | Public notice |
| `isArchive` | bool | 8 | false (8) | Archived notice |
| `isSuspended` | bool | 8 | false (8) | Notice suspended after a complaint or an intervention |
| `raisonSuspensionId` | null | 0 | | Suspension reason (1 complaint, 2 intervention). All null here, so Parquet stores the column with type `null` |
| `dateSuspensionUtc` | timestamp[ns, UTC] | 0 | | Suspension date |
| `dateModificationUtc` | timestamp[ns, UTC] | 0 | | Last modification date (all null here) |
| `ofTheDay` | bool | 8 | false (8) | Published in the last 24 hours |
| `avisEnAttenteDesResultatsDeQualification` | bool | 8 | false (8) | Waiting for qualification results |
| `soumissionElectronique` | int64 | 8 | 1 (7), 0 (1) | Electronic submission. 0 / 1 / 2, probably none / allowed / required (not confirmed). Matches `depotStvePermis` here |
| `type_avis` | string | 8 | 4 distinct | French label of `typeAvisId` |
| `statut` | string | 8 | `Publié` (8) | French label of `statutAvisId` |
| `categorie` | string | 8 | `S7 - Services de santé et services sociaux` (8) | `"<code> - <name>"` label of `categorieId` |
| `regions` | list\<string\> | 8 | `Montréal` (7), `Laval` (2), ... | Labels of `regionIds`, same order |
| `identite` | string (JSON) | 8 | | [identite](#identite) section |
| `consulter` | string (JSON) | 8 | | [consulter](#consulter) section |
| `historique` | string (JSON) | 8 | | [historique](#historique) section |
| `conclusion_contrat` | null | 0 | | "Conclusion de contrat" tab. Null for open tenders |
| `resultats_ouverture` | null | 0 | | "Résultats d'ouverture" tab. Null for open tenders |
| `information_finale` | null | 0 | | "Information finale" tab. Null for open tenders |
| `depenses_supplementaires` | null | 0 | | "Dépenses supplémentaires" tab. Null for open tenders |
| `fetched_at` | timestamp[ns, UTC] | 8 | 2026-11-27 21:06:54 | When the run wrote the file (one value per run) |
| `fetch_error` | null | 0 | | `"<ExceptionType>: <message>"` when the notice's details could not be fetched; the JSON columns are then null. No failure here |

The labels come from `SEAOFieldsClient` (French). `conclusion_contrat` to `depenses_supplementaires` and `fetch_error` are always in the file, even when empty; Parquet then stores them with type `null`, and pandas reads them as `object` columns of `None`.

The search row has no description, estimated value or UNSPSC codes. Those are in `consulter`.

### Reading the JSON columns

```python
import json
import pandas as pd

df = pd.read_parquet("data/custom/open_tender_mtl_laval_s7.parquet")
info = df["consulter"].map(lambda s: json.loads(s)["avisResumeInformation"])
df["montant_estime"] = info.map(lambda i: i.get("montantEstimeContrat"))
df["unspsc"] = df["consulter"].map(
    lambda s: [u["id"] for u in json.loads(s)["avisResumeCategorieUnspsc"]["unspsc"]])
```

### Conventions in the tables below

- **Path**: keys joined with `.`. `[]` means "each element of the list". Paths are relative to the section.
- **Label object**: `{"id": 3, "descriptionFr": "...", "descriptionEn": "...", "descriptionLongueFr": null, "descriptionLongueEn": null}`. Shown as one attribute of type `label`, with values written `id = French / English` (English left out when identical). The `descriptionLongue*` keys are always null. SEAO also uses this shape with `id = 0` to carry formatted text: addresses, and dates as displayed (`0 = 2026-12-03 Au plus tard 14:00 Heure légale du Québec`).
- **Wrapped value (†)**: a form field `{"value": ..., "hasValue": ..., "hasErrors": ..., "disabled": ..., ...}`. Only `value` carries data; the tables show `value`. Rare in these sections (8 occurrences here); common in the result tabs.
- **`isValid`**: present in almost every object, always `null` or `false`. A form-validation flag of the website, left out of the tables.
- **All-zero UUID** `00000000-0000-0000-0000-000000000000`: "not set".
- **Dates**: ISO 8601 strings. Keys ending in `Utc` are UTC. A date at 04:00 or 05:00 UTC is midnight in Québec.
- **Filled**: number of rows where the attribute has a non-null, non-empty value. For attributes inside lists, the number in brackets is the number of non-null values over all elements.
- **Values seen**: distinct values with their counts, or a range / summary.
- ***always-null keys***: attributes that are null in every row of this file, grouped in one row per object with their meaning.
- **(inferred)**: SEAO does not document this API. Meanings come from the field names, the values, and the SEAO web pages; "(inferred)" marks the ones that could not be checked against the data. Some meanings were checked on the larger [filtered avis file](filtered_avis_parquet_structure.md).

---

### identite

From `GET /avis/{uuid}/get-identite`.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `id` | integer | 8/8 | 20 173 279 – 20 184 959 (8 distinct) | Internal SEAO notice id. Same as the `id` column. |
| `numero` | string | 8/8 | text, 8–14 chars, 8 distinct, e.g. `2026-1986` | Notice number given by the buyer. Same as the `numero` column. |
| `typeAvisId` | integer | 8/8 | 3 (4); 17 (2); 2 (1); 7 (1) | Notice type id (code list). Same as `typeAvisId`. |
| `titre` | string | 8/8 | text, 29–97 chars, 8 distinct, e.g. `Services d’assistance personnelle (SAP)` | Title. Same as `titre`. |
| `isContrat` | boolean | 8/8 | False (8) | True for contract-type notices. Same as `isContrat`. |
| `statutAvisId` | integer | 8/8 | 6 (8) | Status id. Same as `statutAvisId`. |
| `isArchive` | boolean | 8/8 | False (8) | Archived notice. Same as `isArchive`. |
| `statut` | label | 8/8 | `6 = Publié / Published` (8) | Status as a bilingual label (id = statutAvisId). Source of the `statut` column. |
| `type` | object | 8/8 |  | Notice type with its configuration. |
| `type.id` | integer | 8/8 | 3 (4); 17 (2); 2 (1); 7 (1) | Notice type id. |
| `type.section` | string | 8/8 | `AVIS` (8) | `AVIS` (call for tenders or other notice) or `CONTRAT` (contract already awarded). |
| `type.descriptionFr` | string | 8/8 | `Avis d’appel d’offres` (4); `Avis d’appel d’offres régionalisé` (2); `Avis d’intention` (1); `Avis d’appel d’intérêt` (1) | French label of the type. Source of the `type_avis` column. |
| `type.descriptionEn` | string | 8/8 | `Call for Tenders` (4); `Regionalized public call for tenders` (2); `Notice of Intent` (1); `Request for Interest` (1) | English label of the type. |
| `type.actif` | boolean | 8/8 | False (8) | Whether the type can still be used for new notices (inferred). Always false in the payload. |
| `type.ordreTri` | integer | 8/8 | 3 (4); 17 (2); 2 (1); 8 (1) | Display order of the type. |
| `type.typeDonneurOuvrageIds` | string | 8/8 | `1,3,4,5,6,7,8,9,10,11` (6); `1,3,4,5,6` (2) | Comma-separated buyer category ids allowed to publish this type. |
| `type.confirmationDonneurOuvrageIds` | string | 4/8 | `1,3,4,5,6` (4) | Comma-separated buyer category ids that must confirm something when publishing this type (inferred). |
| `type.requiredConfirmation` | boolean | 8/8 | False (8) | Whether a confirmation is required. Always false. |
| *`type` · always-null keys* | null | 0/8 | always null | `droitOrganisationId`: Permission id |
| `nomOrganisation` | string | 8/8 | text, 18–76 chars, 7 distinct, e.g. `Santé Québec - Centre-Sud-de-l’Île-de-Montréal Univers…` | Buyer name. Same as `nomOrganisation`. |
| *always-null keys* | null | 0/8 | always null | `numeroSequentielDeRelance`: Sequence number when the notice relaunches an earlier one; `etape`: Stage of a two-stage notice |

### consulter

From `GET /avis/{uuid}/consulter`, the payload of the public detail page: blocks named `avisResume*`, plus flags that say which tabs exist.

#### Tab flags and top-level keys

For open tenders, every result tab flag is false. Only `sectionDistributionDocumentsVisible` is true.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `sectionContratConcluVisible` | boolean | 8/8 | False (8) | The "Conclusion de contrat" tab exists. When true, `conclusion_contrat` is fetched. |
| `sectionResultatsQualificationVisible` | boolean | 8/8 | False (8) | The "Résultats de qualification" tab exists (not fetched by the client). |
| `sectionResultatsHomologationVisible` | boolean | 8/8 | False (8) | The "Résultats d'homologation" tab exists (not fetched by the client). |
| `sectionResultatsOuvertureVisible` | boolean | 8/8 | False (8) | The "Résultats d'ouverture" tab exists. When true, `resultats_ouverture` is fetched. |
| `sectionExecutionSurDemandeVisible` | boolean | 8/8 | False (8) | The "Exécution sur demande" tab exists (not fetched by the client). |
| `sectionDepenseSuppVisible` | boolean | 8/8 | False (8) | The "Dépenses supplémentaires" tab exists. When true, `depenses_supplementaires` is fetched. |
| `sectionInfoFinaleVisible` | boolean | 8/8 | False (8) | The "Information finale" tab exists. When true, `information_finale` is fetched. |
| `sectionDistributionDocumentsVisible` | boolean | 8/8 | True (8) | The document distribution tab exists. |
| `sectionHistoriqueAvisVisible` | boolean | 8/8 | False (8) | The history tab has entries (matches a non-empty `historique`). |
| `organisationSousTypeId` | integer | 8/8 | 6 (6); 1 (1); 5 (1) | Buyer category id. |
| `afficherAlerteDo` | boolean | 8/8 | False (8) | UI flag: show an alert to the buyer. Always false. |
| `estAvisDeRelance` | boolean | 8/8 | False (8) | Notice relaunches an earlier one. Always false here. |
| `estAvisParentRelance` | boolean | 8/8 | False (8) | Notice was relaunched by a later one. Always false here. |
| *always-null keys* | null | 0/8 | always null | `avisResumeParticipantsRegroupement`: Participants of a purchasing group; `sectionListeCommandesPublicVisible`: The public order list tab exists |

#### consulter.avisResumeInformation

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `uuid` | string | 8/8 | UUID (8 distinct) | Notice UUID. |
| `id` | integer | 8/8 | 20 173 279 – 20 184 959 (8 distinct) | Internal notice id. |
| `dateLimiteReceptionOffresUtc` | string | 8/8 | 2026-12-01 → 2026-12-22 | Closing date and time for bids, UTC. Null for notice types without a closing date (contracts). |
| `datePublicationUtc` | string | 8/8 | 2026-09-28 → 2026-11-20 | Publication date of the notice, UTC. |
| `titre` | string | 8/8 | text, 29–97 chars, 8 distinct, e.g. `Services d’assistance personnelle (SAP)` | Title. |
| `typeAvis` | label | 8/8 | `3 = Avis d’appel d’offres / Call for Tenders` (4); `17 = Avis d’appel d’offres régionalisé / Regionalized public call for…` (2); `2 = Avis d’intention / Notice of Intent` (1); `7 = Avis d’appel d’intérêt / Request for Interest` (1) | Notice type (label). Same id as `typeAvisId`. |
| `natureContrat` | label | 8/8 | `9 = Services professionnels / Professional services` (6); `8 = Services de nature technique / Technical services` (2) | Nature of the contract (label): goods, technical services, professional services, construction work, ... |
| `contratSurDemande` | boolean | 6/8 | True (3); False (3) | True for an on-demand contract (contrat à exécution sur demande: quantities ordered as needed). |
| `diffuserQuantiteBiens` | boolean | 8/8 | False (8) | Whether quantities of goods are published (inferred). |
| `limiteReceptionOffre` | label | 8/8 | `0 = 2026-12-03 Au plus tard 14:00 Heure légale du Québec / 2026-12-03…` (2); `0 = 2026-12-22 Avant 11:00 Heure légale du Québec / 2026-12-22 Before…` (1); `0 = 2026-12-15 Avant 14:00 Heure légale du Québec / 2026-12-15 Before…` (1); `0 = 2026-12-01` (1); `0 = 2026-12-04 Au plus tard 10:00 Heure légale du Québec / 2026-12-04…` (1); `0 = 2026-12-14 Au plus tard 13:00 Heure légale du Québec / 2026-12-14…` (1); `0 = 2026-12-01 Avant 11:00 Heure légale du Québec / 2026-12-01 Before…` (1) | Closing date as displayed: `"2026-12-03 Au plus tard 14:00 Heure légale du Québec"` (label object, id 0). Local time, unlike `dateLimiteReceptionOffresUtc`. |
| `dateOuvertureSoumissions` | label | 3/8 | `0 = 2026-12-03 14:30 Heure légale du Québec / 2026-12-03 14:30 Quebec…` (1); `0 = 2026-12-03 14:00 Heure légale du Québec / 2026-12-03 14:00 Quebec…` (1); `0 = 2026-12-14 13:00 Heure légale du Québec / 2026-12-14 13:00 Quebec…` (1) | Public bid opening date and time as displayed (label object, id 0), Québec time. |
| `estDocumentNormatif` | boolean | 8/8 | False (8) | Notice is a normative document (type 11). |
| `estAvisIntention` | boolean | 8/8 | False (7); True (1) | Notice is a notice of intent (type 2). |
| `dateLimiteReceptionPlaintesUtc` | string | 6/8 | 2026-10-21 → 2026-12-07 | Deadline for complaints to the buyer (plaintes), UTC. |
| `stveOption` | label | 7/8 | `1 = Oui, via SEAO, avec un document / Yes, via SEAO, with a document` (4); `2 = Oui, via SEAO, avec deux documents / Yes, via SEAO, with two docu…` (3) | Electronic bid submission through SEAO (STVE, "système de transmission électronique"): 1 = yes with one document, 2 = yes with two documents (separate price envelope), 3 = no. |
| `regionsLivraison` | list of labels | 8/8 | 1–17 items. 17 distinct, e.g. `6 = Montréal`; `13 = Laval`; `1 = Bas-Saint-Laurent` | Delivery regions (labels, same ids as `regIds`). |
| `regionsAdministratives` | list of labels | 2/8 | 1–1 items. `6 = Montréal` (2) | Administrative regions of the buyer (labels). Rarely filled. |
| `diffuserReserve` | boolean | 8/8 | True (6); False (2) | Publication flag ("diffuser réserve") (unclear). |
| `dureePrevueSansOptions` | string | 7/8 | `36` (4); `18` (1); `4` (1); `120` (1) | Planned duration of the contract without options, in months, as text. Sometimes free text. |
| `sommaireOptionsRenouvellement` | string | 6/8 | text, 24–64 chars, 6 distinct, e.g. `2 options de renouvellement d'une durée d'un an chacune` | Free-text summary of the renewal options. |
| `dureePrevueIncluantOptions` | string | 6/8 | `60` (3); `36` (1); `48` (1); `180` (1) | Planned duration including options, in months, as text. |
| `aucunAccordApplicable` | boolean | 8/8 | True (5); False (3) | True when no intergovernmental trade agreement applies. |
| `accordMarchesPublics` | list of labels | 3/8 | 2–3 items. `2 = Accord Québec-Ontario (ACCQO) / Québec-Ontario Agreement (OQTCA)` (3); `9 = Accord de libre-échange canadien (ALEC) / Canadian Free Trade Agr…` (3); `8 = Accord économique et commercial global entre le Canada et l’Union…` (2) | Intergovernmental trade agreements that apply (labels). |
| `adresseRecuperation` | label | 6/8 | `0 = 2175 rue Alexandre de Sève, HÔPITAL NOTRE-DAME 3e sous-sol, Quai …` (1); `0 = 1600, avenue D'Estimauville Débarcadère Québec QC CAN G1J0H7` (1); `0 = 1455 boul. de Maisonneuve Ouest bureau GM-700 Montréal QC CAN H3G…` (1); `0 = CHUM, Service de l'approvisionnement, 850, rue St-Denis 4ième éta…` (1); `0 = Ullivik-CSI-Administration/appel d'offres 695, avenue Orly Dorval…` (1); `0 = 2175 rue Alexandre de Sève, HÔPITAL NOTRE-DAME 3e sous-sol, Quai …` (1) | Address where tender documents can be picked up / bids delivered (label object, id 0). |
| `adresseOuverture` | label | 6/8 | `0 = 1560, rue Sherbrooke Est, HOPITAL NOTRE-DAME Pavillon Lachapelle …` (2); `0 = 1600, avenue D'Estimauville Québec QC CAN G1J0H7` (1); `0 = Ouverture Virtuelle Montréal QC CAN H3G1M8` (1); `0 = CHUM, Service de l'approvisionnement, 850, rue St-Denis 4ième éta…` (1); `0 = Ullivik-CSI-Administration/appel d'offres 695, avenue Orly Dorval…` (1) | Address of the public bid opening (label object, id 0). |
| `diffuserMontantEstime` | boolean | 8/8 | False (8) | Whether the estimated amount is published. Always false here. |
| `fourchettePrixEstimeLabelVisibility` | boolean | 8/8 | True (6); False (2) | UI flag: show the estimated price range label. |
| `avisIntentionPrecedeContratGreAGre` | boolean | 1/8 | True (1) | Notice of intent published before a mutual-agreement (gré à gré) contract. |
| `montantEstimeContrat` | number | 6/8 | 14238490.54 (1); 733745 (1); 600000 (1); 1642258 (1); 5700000 (1); 7850000 (1) | Estimated amount of the contract, CAD. Filled for some notices. |
| `depotStvePermis` | boolean | 8/8 | False (8) | Electronic deposit allowed. Always false in this block (the search row has its own `depotStvePermis`). |
| `estSuspendu` | boolean | 8/8 | False (8) | Notice suspended (after a complaint or intervention). |
| `avisSommaireDecisions` | list | 0/8 | always empty | List of decision summaries. Always empty here. |
| `organisationSousTypeId` | integer | 8/8 | 6 (6); 1 (1); 5 (1) | Buyer category id (code list). |
| `estMondeMunicipal` | boolean | 8/8 | False (8) | True when the buyer is a municipal body (municipal rules apply). |
| `estApprovisionnement` | boolean | 8/8 | False (8) | True when the nature is goods (approvisionnement). |
| `estVerificateurOuSCTPiloteSSMP` | boolean | 8/8 | False (8) | Internal flag (auditor / Treasury Board pilot). Always false. |
| `prevoitAdjudicationParLot` | boolean | 6/8 | False (6) | True when the contract is awarded by lot. |
| `lots` | list | 0/8 | always empty | Lots of the notice, with the bids per lot when results exist. Usually empty or null. |
| *always-null keys* | null | 0/8 | always null | `avisResumeAnnulation`: Cancellation details; `numeroAvisParent`: Parent notice, as `"<numero> / <id>"`; `avisParentUUID`: UUID of the parent notice; `precisionNatureContrat`: Precision on the nature of the contract; `sousTypeFournisseur`: Required supplier sub-type; `stveNomAutreSysteme`: Name of another electronic submission system, when not SEAO; `stveAdresseAutreSysteme`: Address of that other system; `restrictionSupplementaire`: Additional territorial restriction; `sommaireOptionsAcquisitionSupplementaire`: Free-text summary of additional purchase options; `territoireVise`: Territory open to bidders (label): 1 = open to all, 3 = restricted to the territories of the applicable agreements; `valeurEstime`: Published estimated value; `montantEstimeContratSurDemande`: Estimated amount for an on-demand contract; `montantEstimeContratSurDemandeAvecOptions`: Estimated amount of an on-demand contract with options; `etape`: Stage of a two-stage notice; `routeRedirectionAnnulationAvis`: UI route to show for a cancelled notice (`AvisResultatsOuverture`); `avisSommaireDecision`: Summary of decisions (complaints); `avisSuspension`: Suspension details; `avisQualificationSuiviDemandePrix`: Qualification notice followed by price requests; `delaiPublicationDemandePrix`: Delay before price requests are published; `dureePrevueDelaiPublicationDemandePrix`: Planned duration of that delay; `datePrevuePublicationDDPUtc`: Planned publication date of the price request (DDP) |

#### consulter.avisResumeConditions

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `conditionSections` | list of objects | 7/8 | 0–2 items per row, 9 in total | Groups of conditions. |
| `conditionSections[].id` | integer | 7/8 (9) | 1 (6); 2 (2); 3 (1) | Section id: 1 = eligibility conditions, 2 = other conditions, 3 = conditions. |
| `conditionSections[].description` | label | 7/8 (9) | `1 = Conditions d’admissibilité / Eligibility Requirements` (6); `2 = Autres conditions / Other Requirements` (2); `3 = Conditions / Requirements` (1) | Section title (label). |
| `conditionSections[].conditions` | list of objects | 7/8 (9) | 1–4 items per row, 22 in total | Conditions of the section. |
| `conditionSections[].conditions[].id` | integer | 7/8 (22) | 1 – 21 (8 distinct) | Condition id in SEAO's standard list (same as `description.id`). |
| `conditionSections[].conditions[].typeSaisieConditionId` | integer | 7/8 (22) | 1 (14); 3 (4); 2 (4) | How the condition text is entered: 1, 2 or 3 (inferred: 1 = standard text only, 2/3 = with buyer text). Labels unknown. |
| `conditionSections[].conditions[].description` | label | 7/8 (22) | `2 = L’organisme public se réserve le droit de rejeter la soumission d…` (5); `14 = Le fournisseur doit déposer avec sa soumission une attestation v…` (4); `1 = Le fournisseur ne doit pas être une personne qui a participé à la…` (4); `4 = L’offre doit être présentée par un fournisseur ayant un établisse…` (3); `3 = L’offre doit être présentée par un fournisseur ayant un établisse…` (2); `15 = Autres conditions / Other requirements` (2); `16 = Conditions de conformité / Compliance requirements` (1); `21 = Conditions de conformité / Compliance requirements` (1) | Standard text of the condition (label; the label id is the condition id). |
| `conditionSections[].conditions[].texte` | string | 6/8 (8) | HTML, 231–3724 chars | Buyer's own text for the condition, often HTML. |
| `conditionSections[].conditions[].ordreTri` | integer | 7/8 (22) | 20 (6); 10 (6); 130 (4); 30 (3); 40 (3) | Display order. |
| *`conditionSections[].conditions[]` · always-null keys* | null | 0/8 | always null | `avisRelieId`: Linked notice; `docNormatifId`: Linked normative document id; `docNormatifUUID`: Linked normative document UUID |
| `conditionSections[].ordreTri` | integer | 7/8 (9) | 10 (6); 20 (2); 30 (1) | Display order. |
| `estMondeMunicipal` | boolean | 8/8 | False (8) | True when the buyer is a municipal body (municipal rules apply). |
| `estDateEffectiveLcomAtteinte` | boolean | 8/8 | True (8) | Whether the effective date of a legal regime SEAO calls "LCOM" has been reached for this notice. Affects which conditions are shown (inferred, not documented). |

#### consulter.avisResumeCategorieUnspsc

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `unspsc` | list of labels | 8/8 | 1–2 items. `85000000 = 85000000 - Soins de santé / 85000000 - Healthcare services` (5); `91000000 = 91000000 - Services domestiques et soins personnels / 9100…` (1); `91101501 = 91101501 - Centres de culture physique - conditionnement p…` (1); `85122000 = 85122000 - Services de soins dentaires / 85122000 - Dental…` (1); `85122001 = 85122001 - Dentistes / 85122001 - Dentist services` (1); `85150000 = 85150000 - Services alimentaires et nutritionnels / 851500…` (1); `91111603 = 91111603 - Services de cuisine ou de préparation de repas …` (1) | UNSPSC codes (labels: id = 8-digit code, text = `"<code> - <name>"`). |
| `categorie` | label | 8/8 | `43 = S7 - Services de santé et services sociaux / S7 - Health and Soc…` (8) | SEAO category (label: id = `catIds` value, text = `"<code> - <name>"`). |

#### consulter.avisResumeInformationDO

Buyer ("donneur d'ouvrage").

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `nomOrganisation` | string | 8/8 | text, 18–76 chars, 7 distinct, e.g. `Santé Québec - Centre-Sud-de-l’Île-de-Montréal Univers…` | Buyer name. |
| `adresseDiffusion` | label | 8/8 | `0 = 1560, rue Sherbrooke Est, HOPITAL NOTRE-DAME Pavillon Lachapelle …` (1); `0 = 1600, avenue D'Estimauville Québec QC CAN G1J0H7` (1); `0 = 308, boul. Cartier Ouest, Accueil, Centre Multiservices SSS de La…` (1); `0 = 5800 Boulevard Cavendish suite 510 Côte Saint-Luc QC CAN H4W2T5` (1); `0 = 1455 boul. de Maisonneuve Ouest bureau GM-700 Montréal QC CAN H3G…` (1); `0 = CHUM, Service de l'approvisionnement, 850, rue St-Denis 4ième éta…` (1); `0 = Ullivik-CSI-Administration/appel d'offres 695, avenue Orly Dorval…` (1); `0 = 1560, rue Sherbrooke Est, HOPITAL NOTRE-DAME - PAVILLON LACH Loca…` (1) | Buyer's published address (label object, id 0). |
| `siteWeb` | string | 7/8 | URL (6 distinct) | Buyer website. |
| `contacts` | list of objects | 8/8 | 1–1 items per row, 8 in total | Buyer contacts for the notice. |
| `contacts[].uuid` | string | 8/8 | UUID (8 distinct) | UUID of this object in SEAO. |
| `contacts[].prenom` | string | 8/8 | text, 5–7 chars, 8 distinct, e.g. `Gulnara` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `contacts[].nom` | string | 8/8 | text, 4–9 chars, 8 distinct, e.g. `Kulubaeva` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `contacts[].telephone` | string | 8/8 | text, 10–14 chars, 8 distinct, e.g. `4388615734` | Phone number, usually 10 digits without separators. |
| `contacts[].telephoneExtension` | string | 6/8 | `2174` (1); `84463` (1); `61678` (1); `3402` (1); `30573` (1); `""` (1) | Phone extension. Empty string when none. |
| `contacts[].courriel` | string | 8/8 | email (8 distinct) | Email address. |
| *`contacts[]` · always-null keys* | null | 0/8 | always null | `salutation`: Courtesy title (M., Mme) |
| *always-null keys* | null | 0/8 | always null | `avisOrganismesMandants`: Mandating bodies: for a grouped or mandated purchase, the organisations the buyer acts for |

#### consulter.avisResumeDescription

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `descriptionHtml` | string | 8/8 | HTML, 217–16084 chars | Full description of the notice, HTML (can exceed 100,000 characters). |
| `calendrierLivraisonHtml` | string | 2/8 | HTML, 87–174 chars | Delivery schedule, HTML. |
| `motifsInvoquesHtml` | string | 1/8 | HTML, 253–253 chars | Reasons given for a mutual-agreement contract (notice of intent), HTML. |
| `nomFournisseur` | string | 1/8 | `Dr. Charles-Olivier Nadeau` (1) | Supplier named in a notice of intent. |
| `datePrevueConclusionUtc` | string | 1/8 | 2026-12-07 → 2026-12-07 | Planned contract date in a notice of intent, UTC. |
| *always-null keys* | null | 0/8 | always null | `dateDerniereRevisionUtc`: Last correction of the description, UTC |

#### consulter.avisResumeDocuments

Only the list of documents is public. Downloading them requires an order on SEAO.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `documents` | list of objects | 8/8 | 1–17 items per row, 51 in total | Documents of the notice. |
| `documents[].uuid` | string | 8/8 (51) | UUID (51 distinct) | UUID of this object in SEAO. |
| `documents[].avisUUID` | string | 8/8 (51) | UUID (8 distinct) | Notice UUID. |
| `documents[].titre` | string | 8/8 (51) | text, 5–68 chars, 46 distinct, e.g. `Formulaire de soumission` | Document title. |
| `documents[].typeDocument` | label | 8/8 (51) | `1 = Devis / Specifications` (43); `4 = Bordereau numérique / Bid form` (8) | Document type (label). |
| `documents[].contenu` | label | 8/8 (51) | `1 = Document principal / Main document` (43); `2 = Document de support / Substantiating document` (8) | Role of the document (label). For addenda: amendment or questions/answers. |
| `documents[].langue` | label | 8/8 (51) | `1 = Français / French` (51) | Language (label). |
| `documents[].dimension` | label | 8/8 (43) | `1 = 8 1/2 x 11 po. / 8 1/2 x 11 in.` (37); `2 = 8 1/2 x 14 po. / 8 1/2 x 14 in.` (6) | Paper size (label). |
| `documents[].nombrePages` | integer | 8/8 (51) | 1 – 98 (26 distinct) | Number of pages. |
| `documents[].peutVisualiser` | boolean | 8/8 (51) | False (51) | Whether the caller can view the document. Always false (anonymous). |
| `documents[].contenuHtml` | string | 2/8 (6) | `""` (6) | Inline HTML content. Empty. |
| `documents[].nomFichierOriginal` | string | 8/8 (51) | text, 12–86 chars, 51 distinct, e.g. `Regie - 2026-1986.pdf` | Original file name. |
| `isUserLogged` | boolean | 8/8 | False (8) | Whether the API call was made by a logged-in user. Always false (anonymous calls). |
| *always-null keys* | null | 0/8 | always null | `adresseInformationDistributionDocuments`: Where paper documents are distributed; `lienVersAvis`: Link to the notice |

#### consulter.avisResumeAddenda

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `documents` | list of objects | 2/8 | 5–7 items per row, 12 in total | Addendum documents. |
| `documents[].datePublicationUtc` | string | 2/8 (12) | 2026-10-05 → 2026-11-24 | Publication date of the addendum, UTC. |
| `documents[].uuid` | string | 2/8 (12) | UUID (12 distinct) | UUID of this object in SEAO. |
| `documents[].avisUUID` | string | 2/8 (12) | UUID (2 distinct) | Notice UUID. |
| `documents[].titre` | string | 2/8 (12) | text, 9–36 chars, 12 distinct, e.g. `Addenda 1 - CSI2627-117 - 20261103` | Document title. |
| `documents[].typeDocument` | label | 2/8 (12) | `1 = Devis / Specifications` (12) | Document type (label). |
| `documents[].contenu` | label | 2/8 (12) | `2 = Questions/Réponses / Questions/Answers` (7); `1 = Amendement / Amendment` (5) | Role of the document (label). For addenda: amendment or questions/answers. |
| `documents[].langue` | label | 2/8 (12) | `1 = Français / French` (12) | Language (label). |
| `documents[].dimension` | label | 2/8 (12) | `1 = 8 1/2 x 11 po. / 8 1/2 x 11 in.` (10); `7 = Mixte (8 1/2 x 11 po. et 8 1/2 x 14 po.) / Mixed (8 1/2 x 11 in. …` (2) | Paper size (label). |
| `documents[].nombrePages` | integer | 2/8 (12) | 2 (5); 1 (4); 3 (1); 4 (1); 31 (1) | Number of pages. |
| `documents[].peutVisualiser` | boolean | 2/8 (12) | False (12) | Whether the caller can view the document. Always false (anonymous). |
| *`documents[]` · always-null keys* | null | 0/8 | always null | `contenuHtml`: Inline HTML content; `nomFichierOriginal`: Original file name |
| `isUserLogged` | boolean | 2/8 | False (2) | Whether the API call was made by a logged-in user. Always false (anonymous calls). |

#### consulter.avisResumeGarantieSoumission

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `aucuneGarantieSoumission` | boolean | 5/8 | True (5) | True when no bid security is required. Null when not stated. |
| `naturesGaranties` | list of labels | 1/8 | 4–4 items. `1 = Cautionnement / Bond` (1); `2 = Traite bancaire / Bank draft` (1); `3 = Chèque visé (certifié) / Certified cheque` (1); `4 = Mandat postal / Money order` (1) | Accepted forms of security (labels). |
| `valeurGarantieHtml` | string | 1/8 | HTML, 94–94 chars | Required amount of the security, HTML. |

#### Other consulter blocks

Blocks that are empty for these 8 notices.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `avisResumeInformationSupplementaire` | object | 8/8 |  | Additional information block. |
| *`avisResumeInformationSupplementaire` · always-null keys* | null | 0/8 | always null | `informationSupplementaire`: Free text added by the buyer (often an explanation of a correction) |
| `avisResumeDiffusionResultat` | object | 8/8 |  | Where results are published. |
| *`avisResumeDiffusionResultat` · always-null keys* | null | 0/8 | always null | `description`: Description |
| `avisResumeDeuxEtapes` | object | 8/8 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `autreEtape`, `avisRelie`, `avisRelieUUID`, `etape`, `etape1StatutAvisId`, `nombreEntreprisesInvitees`, `rencontresPrestataires` | Two-stage process (qualification then tender). All fields null here. |
| `avisResumeModalite` | object | 8/8 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `concoursConception`, `dispositionReglementaire`, `exclusionRegimePaiementTravauxConstruction`, `reponseDispositionReglementaire`, `reponseExclusionRegimePaiementTravauxConstruction` | Terms of the process. |
| `avisResumeAutreLie` | object | 8/8 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `avisRelie`, `avisRelieUUID`, `dateDerniereRevisionUtc` | Other linked notice. |
| `avisResumeDispositionLoiReglement` | object | 8/8 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `article`, `articleSection`, `motif` | Legal provision used (mostly for contracts awarded without a public call). All null here. |
| `avisResumePlaintes` | object | 8/8 |  | Complaints. |
| *`avisResumePlaintes` · always-null keys* | null | 0/8 | always null | `plaintes`: Complaints filed |
| `avisSommaireDecisions` | list | 0/8 | always empty | Decision summaries. Always empty here. |
| `avisResumeDeclarationCommande` | object | 8/8 |  | Order declaration documents. |
| *`avisResumeDeclarationCommande` · always-null keys* | null | 0/8 | always null | `documents`: Never filled here |
| *always-null keys* | null | 0/8 | always null | `avisResumeParticipantsRegroupement`: Participants of a purchasing group |

### historique

From `GET /avis/{uuid}/consulter-avis-historique`, stored as `{"value": [...]}`. The list is empty for all 8 notices. In the filtered avis file, every history entry is a correction of a result tab (opening results, contract conclusion, contract end), which open tenders do not have yet. When filled, each entry has `champLibelleCle`, `ancienneValeurFr/En`, `nouvelleValeurFr/En`, `dateModification`, `blocConcerne`, `champContextuelFr/En` (see [filtered_avis_parquet_structure.md](filtered_avis_parquet_structure.md#historique)).

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `value` | list | 0/8 | always empty | Change log entries, one per corrected field. Empty list when the notice was never corrected. |

---

### Code lists

Values seen in this file. The full lists are in [seao_search_api.md](seao_search_api.md#field-dictionaries).

**`typeAvisId`**: 2 Avis d’intention (Notice of Intent), 3 Avis d’appel d’offres (Call for Tenders), 7 Avis d’appel d’intérêt (Request for Interest), 17 Avis d’appel d’offres régionalisé (Regionalized public call for tenders).

**`statutAvisId`**: 6 Publié (Published).

**`natureContrat`**: 8 Services de nature technique (Technical services), 9 Services professionnels (Professional services).

**`stveOption`** (electronic submission): 1 Oui, via SEAO, avec un document; 2 Oui, via SEAO, avec deux documents (separate price envelope). The filtered file also shows 3 Non.

**`accordMarchesPublics`**: 2 Accord Québec-Ontario (ACCQO), 8 Accord Canada–Union européenne (AECG / CETA), 9 Accord de libre-échange canadien (ALEC / CFTA).

**`naturesGaranties`** (forms of bid security): 1 Cautionnement (bond), 2 Traite bancaire (bank draft), 3 Chèque visé (certified cheque), 4 Mandat postal (money order).

**Conditions**: sections 1 Conditions d’admissibilité, 2 Autres conditions, 3 Conditions. Condition ids seen: 1 (no participation in preparing the contract), 2 (right to reject bidders with poor past performance), 3 (place of business in Québec), 4 (place of business in Québec or a territory covered by the agreements), 14 (Revenu Québec attestation), 15 Autres conditions, 16 and 21 Conditions de conformité.

**Documents**: `typeDocument` 1 Devis, 4 Bordereau numérique. `contenu` 1 Document principal / 2 Document de support for documents, 1 Amendement / 2 Questions/Réponses for addenda. `dimension` 1 8½×11, 2 8½×14, 7 mixed 8½×11 and 8½×14.

**UNSPSC codes seen**: 85000000 Soins de santé (5 notices), 85122000 / 85122001 dental services, 85150000 food and nutrition services, 91000000 personal and domestic services, 91101501 fitness clubs, 91111603 cooking services.

### Notes

- **Two closing dates**: `dateFermetureUtc` (search row) and `consulter.avisResumeInformation.dateLimiteReceptionOffresUtc` differ by one minute on 4 of the 8 notices (`19:00` vs `19:01`). The human-readable `limiteReceptionOffre` text gives the official wording ("Au plus tard 14:00" vs "Avant 14:00", Québec time).
- **Estimated value**: `consulter.avisResumeInformation.montantEstimeContrat` is filled for 6 of the 8 notices here (600,000 → 14,238,490.54 $), but `diffuserMontantEstime` is false and `valeurEstime` null on all of them.
- **Notice of intent** (type 2): the supplier the buyer intends to contract with and the reasons are in `avisResumeDescription.nomFournisseur`, `motifsInvoquesHtml` and `datePrevueConclusionUtc`.
- **Personal data**: buyer contact names, phone numbers and emails are in `consulter.avisResumeInformationDO.contacts`.
- `descriptionHtml` and condition `texte` are raw HTML copied from Word (inline styles). Strip tags before text analysis.
- To track a tender after it closes, fetch it again later with `python main.py avis <uuid>`: the result tabs appear once SEAO publishes them.
