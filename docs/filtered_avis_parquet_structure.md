## FILTERED AVIS DATABASE (`data/custom/filtered_avis_<suffix>.parquet`)

This file holds the **full SEAO detail** of a set of notices chosen by filtering the open-data database. One row = one SEAO notice (avis).

It is written by `fetch_filtered_avis` in [src/database/main.py](../src/database/main.py), run with `python main.py detaileddb <filters> suffix=<name>`. The file is replaced each time the same suffix is run again.

This document describes the structure of every column and of every attribute inside the JSON columns. All counts and values come from `data/custom/filtered_avis_vehicules_mtl.parquet`, analysed on 2026-11-27. Other `filtered_avis_*.parquet` files have the same columns. Their JSON attributes are the same too, but an attribute that is always empty here may be filled for other notices.

### At a glance

| | |
|---|---|
| Rows | 94 notices |
| Columns | 21 |
| Size | 295 KB, zstd compression, 1 row group |
| One row per | SEAO notice (`uuid`) |
| Primary key | `uuid` (unique). `id` is unique too |
| Link to open data | `ocid` = `ocds-ec9k95-<id>` (see [opendata_parquet_structure.md](opendata_parquet_structure.md)) |
| Fetched | 2026-11-28 01:25:19 → 01:29:34 UTC (`fetched_at`), 4 min 17 s, no failures |

### How the rows were selected

The run is logged in `data/custom/log.txt`:

```
FILTER_AVIS  filters={"buyer_contains": "montreal", "main_category": "goods", "procurement_method": "open",
             "title_contains": ["véhicule", "voiture", "moto", "pickup"],
             "title_regex": "(?i)^(?!.*(?:pièce|accessoire|location|pneu|roue|batterie|huile|lubrifiant)).*$"}
             match=all  rows=236  avis=94  fetched=94  failed=0  interrupted=False  duration=4:17
```

1. `filter_tenders` kept 236 rows (OCDS releases) of `opendata.parquet`.
2. `avis_uuids` read the notice UUID from the `ItemId=` parameter of each row's `tender.documents[].url`. Several releases of the same notice give the same UUID, so 236 rows became 94 notices.
3. For each notice, `SEAOAvisClient.get_avis_full(uuid)` called `identite`, `consulter` and `historique`, then each tab whose `consulter.section*Visible` flag is true, with 1 s between notices.
4. `avis_record` built the row. Every section is stored as JSON text.

### What the 94 notices are

| `typeAvisId` / `type_avis` | Rows | `statut` |
|---|---|---|
| 3 Avis d’appel d’offres (call for tenders) | 47 | Contrat conclu 32, Annulé 6, Terminé 5, En attente de conclusion du contrat 3, En attente des résultats d’ouverture 1 |
| 10 Contrat à la suite d'un achat mandaté ou d'un regroupement d’organismes | 46 | Contrat conclu 25, Terminé 21 |
| 17 Avis d’appel d’offres régionalisé | 1 | Contrat conclu 1 |

- Buyers: Ville de Montréal - Service du matériel roulant et des ateliers (27), Ville de Montréal - Service de l'approvisionnement (23), Société de transport de Montréal (17), Ville de Montréal - Service de police (13), Ville de Montréal - Service de l'Eau (4), Centre de services scolaire de Montréal (3, plus 2 as "... / BDA"), Université de Montréal (2), Ville de Montréal-Est, Bixi Montréal, Santé Québec Est-de-l’Île-de-Montréal (1 each).
- Publication dates (`consulter.avisResumeInformation.datePublicationUtc`): 2013-09-17 → 2026-09-23. 80 of the 94 notices are archived (`isArchive`).
- `titre` has 82 distinct values and `numero` 82: a contract notice (type 10) often reuses the number and title of its call for tenders, and two contract notices can share a number.
- 46 notices (all the type 10 ones) have a parent notice (`consulter.avisResumeInformation.avisParentUUID`). Only 10 of these parents are in the file.
- The filter is on titles, so a few notices are about vehicle equipment rather than vehicles (e.g. "Acquisition de vannes modulantes et motorisées ...").

### Columns

| Column | Arrow type | Non-null | Content |
|---|---|---|---|
| `uuid` | large_string | 94 | Notice UUID, lowercase. Key for `SEAOAvisClient` and for the page `https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>` |
| `ocid` | large_string | 94 | Open-data `ocid`(s) the notice was found in, comma-separated if several. Here always one value, `ocds-ec9k95-<id>` |
| `id` | int64 | 94 | Internal SEAO notice id (672,556 → 20,171,111). In the open data, ids of the old SEAO platform go up to about 1,850,000 and ids of the current platform start at 20,000,000 |
| `numero` | large_string | 94 | Notice number given by the buyer (`23-19882`, `STM-6042-12-17-47`, ...). Not unique |
| `titre` | large_string | 94 | Title, 41–239 characters |
| `typeAvisId` | int64 | 94 | Notice type id: 3, 10, 17 here. See [code lists](#code-lists) |
| `statutAvisId` | int64 | 94 | Status id: 7, 8, 9, 10, 12 here |
| `nomOrganisation` | large_string | 94 | Buyer name |
| `isArchive` | bool | 94 | Archived notice: true 80, false 14 |
| `isContrat` | bool | 94 | True for contract-type notices (type 10: 46), false for calls for tenders (48) |
| `type_avis` | large_string | 94 | French label of `typeAvisId` (from `identite.type.descriptionFr`) |
| `statut` | large_string | 94 | French label of `statutAvisId` (from `identite.statut.descriptionFr`) |
| `identite` | large_string (JSON) | 94 | [identite](#identite) section |
| `consulter` | large_string (JSON) | 94 | [consulter](#consulter) section |
| `historique` | large_string (JSON) | 94 | [historique](#historique) section |
| `conclusion_contrat` | large_string (JSON) | 86 | [conclusion_contrat](#conclusion_contrat) tab. Null when `sectionContratConcluVisible` is false |
| `resultats_ouverture` | large_string (JSON) | 45 | [resultats_ouverture](#resultats_ouverture) tab. Null when `sectionResultatsOuvertureVisible` is false |
| `information_finale` | large_string (JSON) | 26 | [information_finale](#information_finale) tab. Null when `sectionInfoFinaleVisible` is false |
| `depenses_supplementaires` | null | 0 | "Dépenses supplémentaires" tab. No notice here has `sectionDepenseSuppVisible = true`, so the column is all null and Parquet stores it with type `null` |
| `fetched_at` | timestamp[us, UTC] | 94 | When this notice was fetched |
| `fetch_error` | null | 0 | `"<ExceptionType>: <message>"` when the details could not be fetched (then only `uuid`, `ocid`, `fetched_at` and `fetch_error` are filled). No failure here |

The first twelve columns are copies of fields of `identite`, kept as plain columns so the file can be filtered without parsing JSON. `id`, `typeAvisId` and `statutAvisId` are nullable integers (`Int64`) and `isArchive`, `isContrat` nullable booleans, so a failed row does not change the column types.

The tab columns are filled exactly when the matching flag is true: checked on all 94 rows for `conclusion_contrat`, `resultats_ouverture` and `information_finale`.

### Reading the JSON columns

```python
import json
import pandas as pd

df = pd.read_parquet("data/custom/filtered_avis_vehicules_mtl.parquet")
consulter = df["consulter"].map(json.loads)
df["date_publication"] = pd.to_datetime(consulter.map(lambda c: c["avisResumeInformation"]["datePublicationUtc"]))

# Winning bids (notices without lots)
def winners(cell):
    cc = json.loads(cell) if cell else {}
    return [(c["nomOrganisation"], c["contratMontant"]) for c in cc.get("contrats") or [] if c["contractant"]]
df["gagnants"] = df["conclusion_contrat"].map(winners)
```

### Conventions in the tables below

SEAO's API returns the objects its web page uses, so the JSON has a few recurring shapes. The tables simplify them:

- **Path**: keys joined with `.`. `[]` means "each element of the list". Paths are relative to the section.
- **Label object**: `{"id": 3, "descriptionFr": "...", "descriptionEn": "...", "descriptionLongueFr": null, "descriptionLongueEn": null}`. Shown as one attribute of type `label`, with values written `id = French / English` (English left out when identical). The `descriptionLongue*` keys are always null. SEAO also uses this shape with `id = 0` to carry formatted text: addresses (`0 = 275, rue Notre-Dame Est ... Montréal QC CAN H2Y1C6`), amounts (`0 = 400308.810000 $`) and dates as displayed (`0 = 2024-10-10 Avant 13:30 Heure légale du Québec`).
- **Wrapped value (†)**: in the result tabs, many fields are form fields: `{"value": ..., "hasValue": true, "hasErrors": false, "disabled": false, "hidden": false, "required": false, "confidential": false, "conditionalRules": [...], "errors": [], "maxLength": null, ...}`. Only `value` carries data. The tables show the type and values of `value`. In code, read `field["value"]`.
- **`isValid`**: present in almost every object, always `null` or `false`. It is a form-validation flag of the website. Left out of the tables (5,311 occurrences in this file).
- **All-zero UUID** `00000000-0000-0000-0000-000000000000`: means "not set". Some nested objects are only placeholders (all-zero UUID, every other field null, 0 or false). They are shown as one row marked *placeholder*.
- **Dates**: ISO 8601 strings. Keys ending in `Utc` are UTC. A date at 04:00 or 05:00 UTC is midnight in Québec. `1900-01-01` and `0001-01-01` mean "unknown" (records migrated from the old SEAO platform).
- **Filled**: number of rows where the attribute has a non-null, non-empty value. For attributes inside lists, the number in brackets is the number of non-null values over all elements.
- **Values seen**: distinct values with their counts (count of elements for list attributes), or a range / summary when there are many.
- ***always-null keys***: attributes that are null in every row of this file are grouped in one row per object, with their meaning.
- **(inferred)**: SEAO does not document this API. Meanings come from the field names, the values, and the SEAO web pages. "(inferred)" marks the ones that could not be checked against the data.

---

### identite

From `GET /avis/{uuid}/get-identite`. Present in every row. It is the source of the first twelve columns.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `id` | integer | 94/94 | 672 556 – 20 171 111 (94 distinct) | Internal SEAO notice id. Same as the `id` column. |
| `numero` | string | 94/94 | text, 7–18 chars, 82 distinct, e.g. `23-19882` | Notice number given by the buyer. Same as the `numero` column. |
| `typeAvisId` | integer | 94/94 | 3 (47); 10 (46); 17 (1) | Notice type id (code list). Same as `typeAvisId`. |
| `titre` | string | 94/94 | text, 41–239 chars, 82 distinct, e.g. `Acquisition de véhicules électriques et de wagons pour…` | Title. Same as `titre`. |
| `isContrat` | boolean | 94/94 | False (48); True (46) | True for contract-type notices. Same as `isContrat`. |
| `statutAvisId` | integer | 94/94 | 10 (58); 12 (26); 7 (6); 9 (3); 8 (1) | Status id. Same as `statutAvisId`. |
| `isArchive` | boolean | 94/94 | True (80); False (14) | Archived notice. Same as `isArchive`. |
| `statut` | label | 94/94 | `10 = Contrat conclu / Contract awarded` (58); `12 = Terminé / Finished` (26); `7 = Annulé / Cancelled` (6); `9 = En attente de conclusion du contrat / Waiting for contract awardi…` (3); `8 = En attente des résultats d’ouverture / Waiting for opening results` (1) | Status as a bilingual label (id = statutAvisId). Source of the `statut` column. |
| `type` | object | 94/94 |  | Notice type with its configuration. |
| `type.id` | integer | 94/94 | 3 (47); 10 (46); 17 (1) | Notice type id. |
| `type.section` | string | 94/94 | `AVIS` (48); `CONTRAT` (46) | `AVIS` (call for tenders or other notice) or `CONTRAT` (contract already awarded). |
| `type.descriptionFr` | string | 94/94 | text, 21–71 chars, 3 distinct, e.g. `Avis d’appel d’offres` | French label of the type. Source of the `type_avis` column. |
| `type.descriptionEn` | string | 94/94 | text, 16–66 chars, 3 distinct, e.g. `Call for Tenders` | English label of the type. |
| `type.actif` | boolean | 94/94 | False (94) | Whether the type can still be used for new notices (inferred). Always false in the payload. |
| `type.ordreTri` | integer | 94/94 | 3 (47); 11 (46); 17 (1) | Display order of the type. |
| `type.typeDonneurOuvrageIds` | string | 94/94 | `1,3,4,5,6,7,8,9,10,11` (93); `1,3,4,5,6` (1) | Comma-separated buyer category ids allowed to publish this type. |
| `type.confirmationDonneurOuvrageIds` | string | 47/94 | `1,3,4,5,6` (47) | Comma-separated buyer category ids that must confirm something when publishing this type (inferred). |
| `type.requiredConfirmation` | boolean | 94/94 | False (94) | Whether a confirmation is required. Always false. |
| *`type` · always-null keys* | null | 0/94 | always null | `droitOrganisationId`: Permission id |
| `nomOrganisation` | string | 94/94 | text, 13–63 chars, 11 distinct, e.g. `Ville de Montréal - Service du matériel roulant et des…` | Buyer name. Same as `nomOrganisation`. |
| *always-null keys* | null | 0/94 | always null | `numeroSequentielDeRelance`: Sequence number when the notice relaunches an earlier one; `etape`: Stage of a two-stage notice |

### consulter

From `GET /avis/{uuid}/consulter`, the payload of the public detail page. Present in every row. It is made of blocks named `avisResume*`, plus flags that say which tabs exist.

#### Tab flags and top-level keys

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `sectionContratConcluVisible` | boolean | 94/94 | True (86); False (8) | The "Conclusion de contrat" tab exists. When true, `conclusion_contrat` is fetched. |
| `sectionResultatsQualificationVisible` | boolean | 94/94 | False (94) | The "Résultats de qualification" tab exists (not fetched by the client). |
| `sectionResultatsHomologationVisible` | boolean | 94/94 | False (94) | The "Résultats d'homologation" tab exists (not fetched by the client). |
| `sectionResultatsOuvertureVisible` | boolean | 94/94 | False (49); True (45) | The "Résultats d'ouverture" tab exists. When true, `resultats_ouverture` is fetched. |
| `sectionExecutionSurDemandeVisible` | boolean | 94/94 | False (94) | The "Exécution sur demande" tab exists (not fetched by the client). |
| `sectionDepenseSuppVisible` | boolean | 94/94 | False (94) | The "Dépenses supplémentaires" tab exists. When true, `depenses_supplementaires` is fetched. |
| `sectionInfoFinaleVisible` | boolean | 94/94 | False (68); True (26) | The "Information finale" tab exists. When true, `information_finale` is fetched. |
| `sectionDistributionDocumentsVisible` | boolean | 94/94 | True (94) | The document distribution tab exists. |
| `sectionHistoriqueAvisVisible` | boolean | 94/94 | False (86); True (8) | The history tab has entries (matches a non-empty `historique`). |
| `organisationSousTypeId` | integer | 94/94 | 7 (86); 3 (5); 5 (2); 6 (1) | Buyer category id. |
| `afficherAlerteDo` | boolean | 94/94 | False (94) | UI flag: show an alert to the buyer. Always false. |
| `estAvisDeRelance` | boolean | 94/94 | False (94) | Notice relaunches an earlier one. Always false here. |
| `estAvisParentRelance` | boolean | 94/94 | False (94) | Notice was relaunched by a later one. Always false here. |
| *always-null keys* | null | 0/94 | always null | `avisResumeParticipantsRegroupement`: Participants of a purchasing group; `sectionListeCommandesPublicVisible`: The public order list tab exists |

#### consulter.avisResumeInformation

Main information about the notice.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `uuid` | string | 94/94 | UUID (94 distinct) | Notice UUID. |
| `id` | integer | 94/94 | 672 556 – 20 171 111 (94 distinct) | Internal notice id. |
| `dateLimiteReceptionOffresUtc` | string | 59/94 | 2013-10-10 → 2026-11-05 | Closing date and time for bids, UTC. Null for notice types without a closing date (contracts). |
| `avisResumeAnnulation` | object | 6/94 |  | Cancellation details. Null when the notice is not cancelled. |
| `avisResumeAnnulation.typeAnnulation` | label | 6/94 | `3 = Projet annulé / Project cancelled` (2); `1 = Aucune soumission reçue / No tender received` (2); `2 = Aucune soumission retenue / No successful tender` (1); `9 = Projet annulé / Project cancelled` (1) | Reason of the cancellation (label). |
| `avisResumeAnnulation.dateAnnulationUtc` | string | 6/94 | 2024-02-08 → 2026-09-30 | Cancellation date, UTC. |
| `avisResumeAnnulation.descriptionAnnulation` | string | 1/94 | `'Projet annulé'` (1) | Free-text explanation of the cancellation. |
| `avisResumeAnnulation.showInResumeSection` | boolean | 6/94 | True (6) | UI flag: show the cancellation in the summary tab. |
| `avisResumeAnnulation.showInResultSection` | boolean | 6/94 | True (4); False (2) | UI flag: show the cancellation in the results tab. |
| `avisResumeAnnulation.showInContratSection` | boolean | 6/94 | False (4); True (2) | UI flag: show the cancellation in the contract tab. |
| `numeroAvisParent` | string | 46/94 | text, 17–19 chars, 44 distinct, e.g. `18-17235 / 1186422` | Parent notice, as `"<numero> / <id>"`. Set on contract notices that follow a call for tenders or a mandated purchase. |
| `avisParentUUID` | string | 46/94 | UUID (44 distinct) | UUID of the parent notice. Can be used with `SEAOAvisClient` to fetch it. |
| `datePublicationUtc` | string | 94/94 | 2013-09-17 → 2026-09-23 | Publication date of the notice, UTC. |
| `titre` | string | 94/94 | text, 41–239 chars, 82 distinct, e.g. `Acquisition de véhicules électriques et de wagons pour…` | Title. |
| `typeAvis` | label | 94/94 | `3 = Avis d’appel d’offres / Call for Tenders` (47); `10 = Contrat à la suite d'un achat mandaté ou d'un regroupement d’org…` (46); `17 = Avis d’appel d’offres régionalisé / Regionalized public call for…` (1) | Notice type (label). Same id as `typeAvisId`. |
| `natureContrat` | label | 94/94 | `1 = Approvisionnement (biens) / Procurement (goods)` (94) | Nature of the contract (label): goods, technical services, professional services, construction work, ... |
| `contratSurDemande` | boolean | 3/94 | False (2); True (1) | True for an on-demand contract (contrat à exécution sur demande: quantities ordered as needed). |
| `diffuserQuantiteBiens` | boolean | 94/94 | True (48); False (46) | Whether quantities of goods are published (inferred). |
| `limiteReceptionOffre` | label | 59/94 | 49 distinct, e.g. `0 = 2021-10-05 Au plus tard 13:30 Heure légale du Québec / …`; `0 = 2024-10-10 Avant 13:30 Heure légale du Québec / 2024-10…`; `0 = 2024-04-16 Avant 13:30 Heure légale du Québec / 2024-04…` | Closing date as displayed: `"2026-12-03 Au plus tard 14:00 Heure légale du Québec"` (label object, id 0). Local time, unlike `dateLimiteReceptionOffresUtc`. |
| `dateOuvertureSoumissions` | label | 1/94 | `0 = 2026-11-05 13:30 Heure légale du Québec / 2026-11-05 13:30 Quebec…` (1) | Public bid opening date and time as displayed (label object, id 0), Québec time. |
| `estDocumentNormatif` | boolean | 94/94 | False (94) | Notice is a normative document (type 11). |
| `estAvisIntention` | boolean | 94/94 | False (94) | Notice is a notice of intent (type 2). |
| `dateLimiteReceptionPlaintesUtc` | string | 41/94 | 2021-06-24 → 2026-10-15 | Deadline for complaints to the buyer (plaintes), UTC. |
| `stveOption` | label | 43/94 | `3 = Non / No` (23); `1 = Oui, via SEAO, avec un document / Yes, via SEAO, with a document` (20) | Electronic bid submission through SEAO (STVE, "système de transmission électronique"): 1 = yes with one document, 2 = yes with two documents (separate price envelope), 3 = no. |
| `regionsLivraison` | list of labels | 94/94 | 1–17 items. 17 distinct, e.g. `6 = Montréal`; `1 = Bas-Saint-Laurent`; `2 = Saguenay–Lac-Saint-Jean` | Delivery regions (labels, same ids as `regIds`). |
| `regionsAdministratives` | list of labels | 1/94 | 1–1 items. `6 = Montréal` (1) | Administrative regions of the buyer (labels). Rarely filled. |
| `diffuserReserve` | boolean | 94/94 | True (48); False (46) | Publication flag ("diffuser réserve") (unclear). |
| `dureePrevueSansOptions` | string | 50/94 | text, 1–39 chars, 16 distinct, e.g. `12` | Planned duration of the contract without options, in months, as text. Sometimes free text. |
| `sommaireOptionsRenouvellement` | string | 10/94 | text, 1–62 chars, 7 distinct, e.g. `2 x 12 mois` | Free-text summary of the renewal options. |
| `dureePrevueIncluantOptions` | string | 10/94 | `84` (3); `60` (2); `48` (2); `132` (2); `36` (1) | Planned duration including options, in months, as text. |
| `territoireVise` | label | 18/94 | `3 = Restreint aux territoires prévus dans les accords applicables / R…` (11); `1 = Ouvert à tous, sans limites territoriales / Open to all, without …` (7) | Territory open to bidders (label): 1 = open to all, 3 = restricted to the territories of the applicable agreements. |
| `aucunAccordApplicable` | boolean | 94/94 | False (80); True (14) | True when no intergovernmental trade agreement applies. |
| `accordMarchesPublics` | list of labels | 34/94 | 2–6 items. `2 = Accord Québec-Ontario (ACCQO) / Québec-Ontario Agreement (OQTCA)` (34); `9 = Accord de libre-échange canadien (ALEC) / Canadian Free Trade Agr…` (30); `8 = Accord économique et commercial global entre le Canada et l’Union…` (21); `3 = Accord Québec–Nouveau-Brunswick (AQNB) / Québec-New Brunswick Agr…` (10); `1 = Accord sur le commerce intérieur / Agreement on Internal Trade` (4); `4 = Accord Québec-New York (AQNY) / Québec-New York Agreement (AQNY)` (1); `6 = Accord sur les marchés publics de l’Organisation mondiale du comm…` (1) | Intergovernmental trade agreements that apply (labels). |
| `adresseRecuperation` | label | 37/94 | 12 distinct, e.g. `0 = 275, rue Notre-Dame Est rez-de-chaussée Montréal QC CAN…`; `0 = 5100, rue Sherbrooke Est, 1er étage Montréal QC CAN H1V…`; `0 = 800 rue de la Gauchetière Ouest Bureau 1170, portail No…` | Address where tender documents can be picked up / bids delivered (label object, id 0). |
| `adresseOuverture` | label | 37/94 | 12 distinct, e.g. `0 = 275, rue Notre-Dame Est rez-de-chaussée Montréal QC CAN…`; `0 = 155, rue Notre-Dame Est rez-de-chaussée Montréal QC CAN…`; `0 = 5100, rue Sherbrooke Est, 1er étage Montréal QC CAN H1V…` | Address of the public bid opening (label object, id 0). |
| `diffuserMontantEstime` | boolean | 94/94 | False (94) | Whether the estimated amount is published. Always false here. |
| `fourchettePrixEstimeLabelVisibility` | boolean | 94/94 | False (86); True (8) | UI flag: show the estimated price range label. |
| `montantEstimeContrat` | number | 4/94 | 202350.0 (1); 398593.49 (1); 104370.51 (1); 1200000 (1) | Estimated amount of the contract, CAD. Filled for some notices. |
| `depotStvePermis` | boolean | 94/94 | False (94) | Electronic deposit allowed. Always false in this block (the search row has its own `depotStvePermis`). |
| `routeRedirectionAnnulationAvis` | string | 6/94 | `AvisResultatsOuverture` (6) | UI route to show for a cancelled notice (`AvisResultatsOuverture`). |
| `estSuspendu` | boolean | 94/94 | False (94) | Notice suspended (after a complaint or intervention). |
| `avisSommaireDecisions` | list | 0/94 | always empty | List of decision summaries. Always empty here. |
| `organisationSousTypeId` | integer | 94/94 | 7 (86); 3 (5); 5 (2); 6 (1) | Buyer category id (code list). |
| `estMondeMunicipal` | boolean | 94/94 | True (86); False (8) | True when the buyer is a municipal body (municipal rules apply). |
| `estApprovisionnement` | boolean | 94/94 | True (94) | True when the nature is goods (approvisionnement). |
| `estVerificateurOuSCTPiloteSSMP` | boolean | 94/94 | False (94) | Internal flag (auditor / Treasury Board pilot). Always false. |
| `prevoitAdjudicationParLot` | boolean | 11/94 | False (10); True (1) | True when the contract is awarded by lot. |
| `lots` | list of objects | 1/94 | 0–3 items per row, 3 in total | Lots of the notice, with the bids per lot when results exist. Usually empty or null. |
| `lots[].uuid` | string | 1/94 (3) | UUID (3 distinct) | UUID of this object in SEAO. |
| `lots[].avisUUID` | string | 1/94 (3) | UUID (1 distinct) | UUID of the notice this object belongs to (same as the row `uuid`). |
| `lots[].description` | string † | 1/94 (3) | `Lot 01` (1); `Lot 02` (1); `Lot 03` (1) | Lot name. |
| `lots[].soumissions` | list of objects | 1/94 (3) | 7–7 items per row, 21 in total | Bids on the lot. |
| `lots[].soumissions[].uuid` | string | 1/94 (21) | UUID (21 distinct) | UUID of this object in SEAO. |
| `lots[].soumissions[].soumissionnaire` | object | 1/94 (21) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `actif`, `adresse`, `bordereauSoumission`, `confirmerInformationFournisseur`, `contact`, `copie`, `dateAjoutUtc`, `datePublicationRelanceUtc`, `fournisseurBordereauValide`, `fournisseurFrequentOrganisationUUID`, `isContactFormHidden`, `juridiquementForme`, `nomEtNeqEntreprise`, `nomOrganisation`, `numeroEntrepriseQuebec`, `numeroSequenceRelance`, `organisationId`, `organisationNumeroBordereauSoumission`, `organisationUUID`, `siteWeb`, `soumissionnaireCreeAvecFournisseurFrequent`, `soumissionsParLots`, `sousTypeId`, `uuid` | Full bidder record (organisation, address, contact). |
| `lots[].soumissions[].adresseSoumissionnaire` | label | 1/94 (21) | `0 = None` (21) | Bidder address, as one formatted line (label object, id 0). |
| `lots[].soumissions[].montantSoumis` | number † | 1/94 (21) | 11 976.95 – 197 075.77 (21 distinct) | Bid amount, number (CAD). |
| `lots[].soumissions[].uniteMontantSoumisId` | integer † | 1/94 (21) | 1 (21) | Unit of the amount (1 = `$`). |
| `lots[].soumissions[].franchiPremiereEtape` | boolean † | 1/94 (21) | False (21) | Bid passed the first stage of a two-stage process. Always false here. |
| `lots[].soumissions[].contrat` | object | 1/94 (21) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `acceptable`, `admissible`, `arqId`, `boutonEffectuerCorrectif`, `conforme`, `contractant`, `contratRendementInsatisfaisant`, `contratTi`, `dateConclusionContratUtc`, `datePrevueFinContratUtc`, `datePublicationUtc`, `fournisseurBordereauValide`, `montantContrat`, `montantContratAvecOptions`, `montantContratAvecOptionsVisibilite`, `montantSoumis`, `numeroContrat`, `organisationSousTypeId`, `pretPourPublication`, `soumissionnaire`, `typeAvisId`, `uuid` | Contract created from this bid. |
| `lots[].soumissions[].lotId` | integer † | 1/94 (21) | 20025629 (7); 20025630 (7); 20025631 (7) | Lot id. Null when the notice has no lots. |
| `lots[].soumissions[].lot` | object | 1/94 (21) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `annulationMenuAvisId`, `avisUUID`, `boutonEffectuerCorrectif`, `contrats`, `dateAnnulationUtc`, `dateConclusionContratUtc`, `dateLimiteReceptionDesOffres`, `datePrevueFinContratUtc`, `datePublicationRelanceUtc`, `datePublicationUtc`, `description`, `divulguerAcceptabilite`, `divulguerAdmissibilite`, `divulguerConformite`, `gestionLotMenuAvisId`, `numeroSequenceRelance`, `organisationSousTypeId`, `peutSupprimer`, `populerSoumissions`, `pretPourPublication`, `raisonAnnulationId`, `soumissions`, `statutId`, `statutLot`, `typeAvisId`, `uuid` | Lot the bid belongs to. |
| `lots[].soumissions[].soumissionNonRetenue` | object | 1/94 (21) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `actif`, `aviserFournisseur`, `boutonAviserFournisseur`, `boutonEffectuerCorrectif`, `contractant`, `dateModificationRaisonUtc`, `dateTransmissionUtc`, `lu`, `raison`, `uuid` | Notice of bid not retained (rejection letter workflow). |
| `lots[].soumissions[].organisationSousTypeId` | integer | 1/94 (21) | 7 (21) | Buyer category id (see code list). 0 in placeholder objects. |
| `lots[].soumissions[].typeAvisId` | integer | 1/94 (21) | 3 (21) | Notice type id (see code list). 0 in placeholder objects. |
| `lots[].soumissions[].montantSoumisEstEditable` | boolean | 1/94 (21) | False (21) | UI flag: amount can be edited. Always false. |
| `lots[].soumissions[].fournisseurId` | integer | 1/94 (21) | 20 184 104 – 20 184 110 (7 distinct) | Internal SEAO id of the supplier (bidder) record. |
| `lots[].soumissions[].dateCreationUtc` | string | 1/94 (21) | 2026-01-13 → 2026-01-13 (+ `1900-01-01`/`0001-01-01` placeholders) | Creation date of the record, UTC. `1900-01-01` or `0001-01-01` = unknown (records migrated from the old SEAO). |
| `lots[].soumissions[].natureContratId` | integer | 1/94 (21) | 1 (21) | Nature of the contract id: 1 = Approvisionnement (biens). |
| `lots[].soumissions[].rangObtenuQualiteSeulementVisible` | boolean | 1/94 (21) | False (21) | UI flag: show the rank column (quality-only award). Always false. |
| `lots[].soumissions[].pretPourPublication` | boolean † | 1/94 (21) | True (21) | Internal workflow flag: object ready to be published. |
| `lots[].soumissions[].estDDPMunicipal` | boolean | 1/94 (21) | False (21) | Notice is a municipal "demande de prix" (price request). Always false here. |
| *`lots[].soumissions[]` · always-null keys* | null | 0/94 | always null | `admissible`: Bid declared eligible (admissible); `conforme`: Bid declared compliant (conforme); `arqId`: Status of the bidder's Revenu Québec attestation (ARQ); `contractant`: True for the winning bidder, once the contract is concluded; `aSoumissionne`: Whether the supplier submitted a bid; `acceptable`: Bid declared acceptable (quality evaluation); `boutonEffectuerCorrectif`: UI button state ("make a correction"); `fournisseurBordereauValide`: Whether the supplier's digital bid form (bordereau); `estMondeMunicipal`: True when the buyer is a municipal body (municipal rules apply); `estDateEffectiveLcomAtteinte`: Whether the effective date of a legal regime SEAO calls "LCOM" has been reached for this notice; `rangObtenu`: Rank obtained (quality-only awards); `negociationAEuLieu`: Whether a negotiation took place; `dateEnvoiAvisEcritUtc`: Date the written notice was sent to the bidder; `dateAdjudicationUtc`: Award date; `estAdmissibleContractant`: Bidder eligible to contract |
| `lots[].dateLimiteReceptionDesOffres` | string | 1/94 (3) | 2025-12-11 → 2025-12-11 | Closing date for bids on this lot, UTC. |
| `lots[].organisationSousTypeId` | integer | 1/94 (3) | 7 (3) | Buyer category id (see code list). 0 in placeholder objects. |
| `lots[].typeAvisId` | integer | 1/94 (3) | 3 (3) | Notice type id (see code list). 0 in placeholder objects. |
| `lots[].statutId` | integer | 1/94 (3) | 1 (3) | Lot status id (1 = active). |
| `lots[].statutLot` | label | 1/94 (3) | `1 = Actif / Active` (3) | Lot status (label). |
| `lots[].pretPourPublication` | boolean † | 1/94 (3) | True (3) | Internal workflow flag: object ready to be published. |
| `lots[].numeroSequenceRelance` | string | 1/94 (3) | `""` (3) | Sequence number when the notice is a relaunch ("relance") of an earlier one. Empty string otherwise. |
| *`lots[]` · always-null keys* | null | 0/94 | always null | `dateConclusionContratUtc`: Date the contract was concluded (signed), UTC; `datePrevueFinContratUtc`: Planned end date of the contract, UTC; `datePublicationUtc`: Publication date of the lot results, UTC; `contrats`: Contracts of the lot; `boutonEffectuerCorrectif`: UI button state ("make a correction"); `populerSoumissions`: UI flag; `divulguerAdmissibilite`: Whether eligibility results are disclosed for the lot; `divulguerConformite`: Whether compliance results are disclosed for the lot; `divulguerAcceptabilite`: Whether acceptability results are disclosed for the lot; `raisonAnnulationId`: Lot cancellation reason id; `dateAnnulationUtc`: Cancellation date, UTC; `peutSupprimer`: UI permission ("can delete"); `annulationMenuAvisId`: Internal menu id (UI); `gestionLotMenuAvisId`: Internal menu id (UI); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| *always-null keys* | null | 0/94 | always null | `precisionNatureContrat`: Precision on the nature of the contract; `sousTypeFournisseur`: Required supplier sub-type; `stveNomAutreSysteme`: Name of another electronic submission system, when not SEAO; `stveAdresseAutreSysteme`: Address of that other system; `restrictionSupplementaire`: Additional territorial restriction; `sommaireOptionsAcquisitionSupplementaire`: Free-text summary of additional purchase options; `valeurEstime`: Published estimated value; `avisIntentionPrecedeContratGreAGre`: Notice of intent published before a mutual-agreement (gré à gré); `montantEstimeContratSurDemande`: Estimated amount for an on-demand contract; `montantEstimeContratSurDemandeAvecOptions`: Estimated amount of an on-demand contract with options; `etape`: Stage of a two-stage notice; `avisSommaireDecision`: Summary of decisions (complaints); `avisSuspension`: Suspension details; `avisQualificationSuiviDemandePrix`: Qualification notice followed by price requests; `delaiPublicationDemandePrix`: Delay before price requests are published; `dureePrevueDelaiPublicationDemandePrix`: Planned duration of that delay; `datePrevuePublicationDDPUtc`: Planned publication date of the price request (DDP) |

#### consulter.avisResumeConditions

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `conditionSections` | list of objects | 16/94 | 0–2 items per row, 18 in total | Groups of conditions. |
| `conditionSections[].id` | integer | 16/94 (18) | 1 (16); 2 (2) | Section id: 1 = eligibility conditions, 2 = other conditions, 3 = conditions. |
| `conditionSections[].description` | label | 16/94 (18) | `1 = Conditions d’admissibilité / Eligibility Requirements` (16); `2 = Autres conditions / Other Requirements` (2) | Section title (label). |
| `conditionSections[].conditions` | list of objects | 16/94 (18) | 1–4 items per row, 27 in total | Conditions of the section. |
| `conditionSections[].conditions[].id` | integer | 16/94 (27) | 1 – 18 (10 distinct) | Condition id in SEAO's standard list (same as `description.id`). |
| `conditionSections[].conditions[].typeSaisieConditionId` | integer | 16/94 (27) | 1 (13); 2 (11); 3 (3) | How the condition text is entered: 1, 2 or 3 (inferred: 1 = standard text only, 2/3 = with buyer text). Labels unknown. |
| `conditionSections[].conditions[].description` | label | 16/94 (27) | `18 = Conditions de conformité et autres conditions / Compliance and o…` (8); `14 = Le fournisseur doit déposer avec sa soumission une attestation v…` (6); `1 = Le fournisseur ne doit pas être une personne qui a participé à la…` (3); `4 = L’offre doit être présentée par un fournisseur ayant un établisse…` (3); `2 = L’organisme public se réserve le droit de rejeter la soumission d…` (2); `16 = Conditions de conformité / Compliance requirements` (1); `17 = Sommaire des critères de sélection / Summary of selection criter…` (1); `3 = L’offre doit être présentée par un fournisseur ayant un établisse…` (1); `13 = Le fournisseur doit déposer avec sa soumission une attestation d…` (1); `15 = Autres conditions / Other requirements` (1) | Standard text of the condition (label; the label id is the condition id). |
| `conditionSections[].conditions[].texte` | string | 13/94 (16) | HTML, 0–2443 chars | Buyer's own text for the condition, often HTML. |
| `conditionSections[].conditions[].ordreTri` | integer | 16/94 (27) | 10 – 150 (7 distinct) | Display order. |
| *`conditionSections[].conditions[]` · always-null keys* | null | 0/94 | always null | `avisRelieId`: Linked notice; `docNormatifId`: Linked normative document id; `docNormatifUUID`: Linked normative document UUID |
| `conditionSections[].ordreTri` | integer | 16/94 (18) | 10 (16); 20 (2) | Display order. |
| `estMondeMunicipal` | boolean | 94/94 | True (86); False (8) | True when the buyer is a municipal body (municipal rules apply). |
| `estDateEffectiveLcomAtteinte` | boolean | 94/94 | False (88); True (6) | Whether the effective date of a legal regime SEAO calls "LCOM" has been reached for this notice. Affects which conditions are shown (inferred, not documented). |

#### consulter.avisResumeCategorieUnspsc

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `unspsc` | list of labels | 94/94 | 1–6 items. 81 distinct, e.g. `25101503 = 25101503 - Automobiles / 25101503 - Automobiles …`; `25101500 = 25101500 - Véhicules de passagers / 25101500 - P…`; `25101702 = 25101702 - Véhicules de police / 25101702 - Poli…` | UNSPSC codes (labels: id = 8-digit code, text = `"<code> - <name>"`). |
| `categorie` | label | 94/94 | 13 distinct, e.g. `11 = G31 - Équipement de transport et pièces de rechange / …`; `31 = G28 - Véhicules spéciaux / G28 - Special Purpose Vehic…`; `16 = G19 - Machinerie et outils / G19 - Machinery and Tools` | SEAO category (label: id = `catIds` value, text = `"<code> - <name>"`). |

#### consulter.avisResumeInformationDO

Buyer ("donneur d'ouvrage").

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `nomOrganisation` | string | 94/94 | text, 13–65 chars, 13 distinct, e.g. `Ville de Montréal - Service du matériel roulant et des…` | Buyer name. |
| `adresseDiffusion` | label | 58/94 | 15 distinct, e.g. `0 = 2269, rue Viau Montréal Montréal QC CAN H1V3H8`; `0 = 255, boul. Crémazie Est 4e étage, bureau 400 Montréal Q…`; `0 = 255 Crémazie Est Montréal QC CAN H2M1L5` | Buyer's published address (label object, id 0). |
| `siteWeb` | string | 94/94 | URL (8 distinct) | Buyer website. |
| `contacts` | list of objects | 76/94 | 0–3 items per row, 123 in total | Buyer contacts for the notice. |
| `contacts[].uuid` | string | 76/94 (123) | UUID (52 distinct) | UUID of this object in SEAO. |
| `contacts[].prenom` | string | 76/94 (123) | text, 4–17 chars, 39 distinct, e.g. `Approvisionnement` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `contacts[].nom` | string | 76/94 (123) | text, 3–17 chars, 39 distinct, e.g. `Mandaté` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `contacts[].telephone` | string | 29/94 (32) | text, 10–10 chars, 14 distinct, e.g. `5143500800` | Phone number, usually 10 digits without separators. |
| `contacts[].telephoneExtension` | string | 29/94 (32) | `""` (21); `80258` (5); `85543` (4); `84907` (1); `85469` (1) | Phone extension. Empty string when none. |
| `contacts[].courriel` | string | 74/94 (117) | email (40 distinct) | Email address. |
| *`contacts[]` · always-null keys* | null | 0/94 | always null | `salutation`: Courtesy title (M., Mme) |
| `avisOrganismesMandants` | object | 35/94 |  | Mandating bodies: for a grouped or mandated purchase, the organisations the buyer acts for. Null otherwise. |
| `avisOrganismesMandants.avisUUID` | string | 35/94 | UUID (35 distinct) | Notice UUID. |
| `avisOrganismesMandants.organismesMandants` | list of objects | 35/94 | 1–2 items per row, 36 in total | Mandating organisations. |
| `avisOrganismesMandants.organismesMandants[].id` | integer | 35/94 (36) | 5 559 – 20 001 081 (36 distinct) | Internal id of the mandate record. |
| `avisOrganismesMandants.organismesMandants[].organisationUUID` | string † | 35/94 (36) | UUID (5 distinct) | UUID of the mandating organisation. |
| `avisOrganismesMandants.organismesMandants[].utilisateurUUID` | string † | 35/94 (36) | UUID (9 distinct) | UUID of the user who represents it. |
| `avisOrganismesMandants.organismesMandants[].organisationNom` | string | 35/94 (36) | text, 36–65 chars, 5 distinct, e.g. `Ville de Montréal - Service du matériel roulant et des…` | Name of the mandating organisation. |
| `avisOrganismesMandants.organismesMandants[].organisationAdresse` | label | 35/94 (36) | `0 = 1611 Boul Crémazie Est, 8e étage Montréal QC CAN H2M2P2` (31); `0 = 801, rue Brennan 9e étage - Bureau 9119.02 Montréal QC CAN H3C0G4` (2); `0 = 801, rue Brennan 3e étage Montréal QC CAN H3C0G4` (1); `0 = 465 rue Saint-Jean Suite 200 Montréal QC CAN H2Y2R6` (1); `0 = 801 rue Brennan Montréal QC CAN H3C0G4` (1) | Its address (label object, id 0). |
| `avisOrganismesMandants.organismesMandants[].checkBox` | boolean † | 35/94 (36) | False (36) | UI checkbox state. Always false. |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant` | list of objects | 35/94 (36) | 7–39 items per row, 386 in total | All SEAO user accounts of the mandating organisation (sic: "utilisteurs"). Exposes names and emails of buyer staff. |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant[].courriel` | string | 35/94 (386) | email (62 distinct) | Email address. |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant[].organisationUUID` | string | 35/94 (386) | UUID (5 distinct) | UUID of the organisation this object belongs to. All-zero when not filled. |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant[].uuid` | string | 35/94 (386) | UUID (77 distinct) | UUID of this object in SEAO. |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant[].prenom` | string | 35/94 (386) | text, 4–17 chars, 60 distinct, e.g. `Approvisionnement` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `avisOrganismesMandants.organismesMandants[].utilisteursOrganismeMandant[].nom` | string | 35/94 (386) | text, 3–17 chars, 61 distinct, e.g. `Mandaté` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `avisOrganismesMandants.avisOrganisationUuid` | string | 35/94 | UUID (2 distinct) | UUID of the organisation that published the notice. |
| `avisOrganismesMandants.routeSuivante` | string † | 35/94 | `AvisDescription` (35) | Name of the next page in the buyer's editing wizard (UI). |
| `avisOrganismesMandants.routePrecedente` | string † | 35/94 | `AvisInformation` (35) | Name of the previous page in the buyer's editing wizard (UI). |
| `avisOrganismesMandants.organisationTypeId` | integer | 35/94 | 0 (35) | Organisation type. Always 0. |
| `avisOrganismesMandants.organisationSousTypeId` | integer | 35/94 | 7 (35) | Buyer category id. Always 7 (municipal) here. |
| `avisOrganismesMandants.typeAvisId` | integer | 35/94 | 3 (19); 10 (16) | Notice type id. |
| *`avisOrganismesMandants` · always-null keys* | null | 0/94 | always null | `peutChercherOrganisation`: UI permission; `boutonSupprimer`: UI button state ("delete"); `checkBoxAll`: UI checkbox state; `btnEnregistrer`: UI button state ("save") |

#### consulter.avisResumeDescription

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `descriptionHtml` | string | 48/94 | HTML, 29–122782 chars | Full description of the notice, HTML (can exceed 100,000 characters). |
| `calendrierLivraisonHtml` | string | 2/94 | HTML, 29–42 chars | Delivery schedule, HTML. |
| `dateDerniereRevisionUtc` | string | 2/94 | 2026-01-13 → 2026-04-15 | Last correction of the description, UTC. |
| *always-null keys* | null | 0/94 | always null | `motifsInvoquesHtml`: Reasons given for a mutual-agreement contract (notice of intent), HTML; `nomFournisseur`: Supplier named in a notice of intent; `datePrevueConclusionUtc`: Planned contract date in a notice of intent, UTC |

#### consulter.avisResumeDocuments

Only the list of documents is public. Downloading them requires an order on SEAO.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `documents` | list of objects | 48/94 | 1–14 items per row, 304 in total | Documents of the notice. |
| `documents[].uuid` | string | 48/94 (304) | UUID (304 distinct) | UUID of this object in SEAO. |
| `documents[].avisUUID` | string | 48/94 (304) | UUID (48 distinct) | Notice UUID. |
| `documents[].titre` | string | 48/94 (304) | text, 5–88 chars, 248 distinct, e.g. `Contrat` | Document title. |
| `documents[].typeDocument` | label | 48/94 (304) | `1 = Devis / Specifications` (235); `4 = Bordereau numérique / Bid form` (49); `2 = Plan` (20) | Document type (label). |
| `documents[].contenu` | label | 48/94 (304) | `1 = Document principal / Main document` (250); `2 = Document de support / Substantiating document` (54) | Role of the document (label). For addenda: amendment or questions/answers. |
| `documents[].langue` | label | 48/94 (304) | `1 = Français / French` (304) | Language (label). |
| `documents[].dimension` | label | 48/94 (255) | `1 = 8 1/2 x 11 po. / 8 1/2 x 11 in.` (218); `3 = 11 x 17 po. / 11 x 17 in.` (15); `2 = 8 1/2 x 14 po. / 8 1/2 x 14 in.` (7); `14 = Autre / Other` (7); `10 = Mixte (8 1/2 x 11 po., 8 1/2 x 14 po. et 11 x 17 po.) / Mixed (8…` (3); `8 = Mixte (8 1/2 x 11 po. et 11 x 17 po.) / Mixed (8 1/2 x 11 in. and…` (3); `7 = Mixte (8 1/2 x 11 po. et 8 1/2 x 14 po.) / Mixed (8 1/2 x 11 in. …` (2) | Paper size (label). |
| `documents[].nombrePages` | integer | 48/94 (304) | 1 – 165 (73 distinct) | Number of pages. |
| `documents[].peutVisualiser` | boolean | 48/94 (304) | False (304) | Whether the caller can view the document. Always false (anonymous). |
| `documents[].contenuHtml` | string | 6/94 (9) | `""` (9) | Inline HTML content. Empty. |
| `documents[].nomFichierOriginal` | string | 48/94 (304) | text, 13–115 chars, 303 distinct, e.g. `24-20695 Bordereau de prix_Numérique.xlsx` | Original file name. |
| `isUserLogged` | boolean | 48/94 | False (48) | Whether the API call was made by a logged-in user. Always false (anonymous calls). |
| *always-null keys* | null | 0/94 | always null | `adresseInformationDistributionDocuments`: Where paper documents are distributed; `lienVersAvis`: Link to the notice |

#### consulter.avisResumeAddenda

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `documents` | list of objects | 40/94 | 1–13 items per row, 128 in total | Addendum documents. |
| `documents[].datePublicationUtc` | string | 40/94 (128) | 2013-10-04 → 2026-10-09 | Publication date of the addendum, UTC. |
| `documents[].uuid` | string | 40/94 (128) | UUID (128 distinct) | UUID of this object in SEAO. |
| `documents[].avisUUID` | string | 40/94 (128) | UUID (40 distinct) | Notice UUID. |
| `documents[].titre` | string | 40/94 (128) | text, 9–93 chars, 100 distinct, e.g. `Addenda 1` | Document title. |
| `documents[].typeDocument` | label | 40/94 (128) | `1 = Devis / Specifications` (112); `4 = Bordereau numérique / Bid form` (10); `2 = Plan` (6) | Document type (label). |
| `documents[].contenu` | label | 40/94 (128) | `1 = Amendement / Amendment` (96); `2 = Questions/Réponses / Questions/Answers` (32) | Role of the document (label). For addenda: amendment or questions/answers. |
| `documents[].langue` | label | 40/94 (128) | `1 = Français / French` (128) | Language (label). |
| `documents[].dimension` | label | 40/94 (118) | `1 = 8 1/2 x 11 po. / 8 1/2 x 11 in.` (106); `14 = Autre / Other` (5); `7 = Mixte (8 1/2 x 11 po. et 8 1/2 x 14 po.) / Mixed (8 1/2 x 11 in. …` (3); `10 = Mixte (8 1/2 x 11 po., 8 1/2 x 14 po. et 11 x 17 po.) / Mixed (8…` (1); `8 = Mixte (8 1/2 x 11 po. et 11 x 17 po.) / Mixed (8 1/2 x 11 in. and…` (1); `2 = 8 1/2 x 14 po. / 8 1/2 x 14 in.` (1); `3 = 11 x 17 po. / 11 x 17 in.` (1) | Paper size (label). |
| `documents[].nombrePages` | integer | 40/94 (128) | 1 – 54 (13 distinct) | Number of pages. |
| `documents[].peutVisualiser` | boolean | 40/94 (128) | False (128) | Whether the caller can view the document. Always false (anonymous). |
| *`documents[]` · always-null keys* | null | 0/94 | always null | `contenuHtml`: Inline HTML content; `nomFichierOriginal`: Original file name |
| `isUserLogged` | boolean | 40/94 | False (40) | Whether the API call was made by a logged-in user. Always false (anonymous calls). |

#### Other consulter blocks

Blocks that are small or empty in this file.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `avisResumeInformationSupplementaire` | object | 94/94 |  | Additional information block. |
| `avisResumeInformationSupplementaire.informationSupplementaire` | string | 8/94 | text, 47–776 chars, 8 distinct, e.g. `NOM DE LA SECTION: Statut de l’avis SOUSTRACTION: Cont…` | Free text added by the buyer (often an explanation of a correction). |
| `avisResumeDiffusionResultat` | object | 94/94 |  | Where results are published. |
| *`avisResumeDiffusionResultat` · always-null keys* | null | 0/94 | always null | `description`: Description |
| `avisResumeDeuxEtapes` | object | 94/94 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `autreEtape`, `avisRelie`, `avisRelieUUID`, `etape`, `etape1StatutAvisId`, `nombreEntreprisesInvitees`, `rencontresPrestataires` | Two-stage process (qualification then tender). All fields null here. |
| `avisResumeModalite` | object | 94/94 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `concoursConception`, `dispositionReglementaire`, `exclusionRegimePaiementTravauxConstruction`, `reponseDispositionReglementaire`, `reponseExclusionRegimePaiementTravauxConstruction` | Terms of the process. |
| `avisResumeAutreLie` | object | 94/94 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `avisRelie`, `avisRelieUUID`, `dateDerniereRevisionUtc` | Other linked notice. |
| `avisResumeGarantieSoumission` | object | 94/94 |  | Bid security (guarantee) required. |
| `avisResumeGarantieSoumission.aucuneGarantieSoumission` | boolean | 7/94 | True (7) | True when no bid security is required. Null when not stated. |
| *`avisResumeGarantieSoumission` · always-null keys* | null | 0/94 | always null | `naturesGaranties`: Accepted forms of security (labels); `valeurGarantieHtml`: Required amount of the security, HTML |
| `avisResumeDispositionLoiReglement` | object | 94/94 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `article`, `articleSection`, `motif` | Legal provision used (mostly for contracts awarded without a public call). All null here. |
| `avisResumePlaintes` | object | 94/94 |  | Complaints. |
| *`avisResumePlaintes` · always-null keys* | null | 0/94 | always null | `plaintes`: Complaints filed |
| `avisSommaireDecisions` | list | 0/94 | always empty | Decision summaries. Always empty here. |
| `avisResumeDeclarationCommande` | object | 94/94 |  | Order declaration documents. |
| *`avisResumeDeclarationCommande` · always-null keys* | null | 0/94 | always null | `documents`: Never filled here |
| *always-null keys* | null | 0/94 | always null | `avisResumeParticipantsRegroupement`: Participants of a purchasing group |

### historique

From `GET /avis/{uuid}/consulter-avis-historique`. Present in every row as `{"value": [...]}`. The list is empty for 86 notices and has 1–3 entries for 8 (16 entries in total). It records corrections made after publication, mostly to bid and contract amounts.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `value` | list of objects | 8/94 | 0–3 items per row, 16 in total | Change log entries, one per corrected field. Empty list when the notice was never corrected. |
| `value[].champLibelleCle` | string | 8/94 (16) | `MontantSoumis` (8); `MontantContrat` (3); `InformationSupplementaire` (2); `DateConclusionContratUtc` (1); `Conforme` (1); `MontantTotal` (1) | Key of the corrected field (`MontantSoumis`, `MontantContrat`, `InformationSupplementaire`, `DateConclusionContratUtc`, ...). |
| `value[].ancienneValeurFr` | string | 6/94 (13) | 112 675,00 → Non | Old value, formatted in French (`993 171,56 $`, dates as `YYYY-MM-DD`). |
| `value[].ancienneValeurEn` | string | 6/94 (13) | 112 675,00 → No | Old value, formatted in English. |
| `value[].nouvelleValeurFr` | string | 8/94 (16) | 115 900,00 → Oui | New value, formatted in French. |
| `value[].nouvelleValeurEn` | string | 8/94 (16) | 115 900,00 → Yes | New value, formatted in English. |
| `value[].descriptionFr` | string | 8/94 (16) | `""` (16) | Description of the change. Always empty. |
| `value[].descriptionEn` | string | 8/94 (16) | `""` (16) | Description of the change. Always empty. |
| `value[].modifiePar` | string | 8/94 (16) | `""` (16) | Who made the change. Always empty (hidden from the public). |
| `value[].dateModification` | string | 8/94 (16) | 2021-12-09 → 2026-11-09 | Date of the change, UTC. |
| `value[].blocConcerne` | string | 8/94 (16) | `ResultatOuverture` (9); `ConclusionContrat` (6); `FinContrat` (1) | Tab that was corrected: `ResultatOuverture`, `ConclusionContrat`, `FinContrat`. |
| `value[].champContextuelFr` | string | 8/94 (16) | text, 0–66 chars, 14 distinct, e.g. `Soumissionnaire: DISTRIBUTIONS MARANDA INC.`; `""` (2) | Context of the change, e.g. `Soumissionnaire: <name>`. |
| `value[].champContextuelEn` | string | 8/94 (16) | text, 0–59 chars, 14 distinct, e.g. `Tenderer: DISTRIBUTIONS MARANDA INC.`; `""` (2) | Context in English, e.g. `Tenderer: <name>`. |

### conclusion_contrat

From `GET /avis/{uuid}/consulter-conclusion-contrat`. Present in 86 rows. It lists the bidders, their bid, and the contract(s) awarded.

The bidders are in one of two places:

- `contrats[]` for notices without lots (68 rows, 202 bidders). Despite the name, there is one entry **per bidder**. `contractant = true` marks the 65 winners, and only the winners have `contratMontant`, `montantContrat`, `dateConclusionContratUtc` and `datePublicationContrat`.
- `lots[].soumissionnaires[]` for notices awarded by lot (18 rows, 110 lots, 358 bidder × lot entries).

Every amount appears twice: as a number (`montantSoumission`, `contratMontant`) and as a label object holding formatted text (`montantSoumis`, `montantContrat`: `"0 = 400308.810000 $"`). Use the numbers.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `avisUUID` | string | 86/94 | UUID (86 distinct) | Notice UUID. |
| `datePublicationResultatsOuverture` | string | 33/94 | 2014-03-04 → 2026-10-07 | Publication date of the opening results, UTC. |
| `dateConclusionContratUtc` | string | 61/94 | 2013-11-29 → 2026-11-10 | Date the contract was concluded, UTC. |
| `datePublicationUtc` | string | 75/94 | 2014-04-22 → 2026-11-17 | Publication date of the contract conclusion, UTC. |
| `dateDerniereRevisionUtc` | string | 16/94 | 2019-03-25 → 2026-11-18 | Date of the last correction of the tab, UTC. |
| `montantEstimeDepense` | label | 14/94 | 13 distinct, e.g. `0 = 3712701.440000 $`; `0 = 6244428.430000 $`; `0 = 865761.750000 $` | Estimated expense, formatted text `"3712701.440000 $"` (label object, id 0). |
| `montantEstimeContratAvecOptions` | label | 4/94 | `0 = 1436253.320000 $` (1); `0 = 2416843.940000 $` (1); `0 = 1503448.620000 $` (1); `0 = 7029674.980000 $` (1) | Estimated contract amount including options, formatted text (label object, id 0). |
| `lots` | list of objects | 18/94 | 0–24 items per row, 110 in total | Results by lot, for notices awarded by lot. Empty list otherwise. |
| `lots[].uuid` | string | 18/94 (110) | UUID (110 distinct) | UUID of this object in SEAO. |
| `lots[].nomLot` | string | 18/94 (110) | text, 6–50 chars, 56 distinct, e.g. `Lot 01` | Lot name. |
| `lots[].datePublicationResultatsOuverture` | string | 15/94 (60) | 2019-04-24 → 2025-04-15 | Publication date of the lot's opening results, UTC. |
| `lots[].dateConclusionContratUtc` | string | 15/94 (56) | 2019-03-20 → 2024-12-23 | Date the contract was concluded (signed), UTC. Usually midnight Québec time (04:00 or 05:00 UTC). |
| `lots[].soumissionnaires` | list of objects | 18/94 (110) | 1–5 items per row, 358 in total | Bidders on the lot, same fields as `contrats[]`. |
| `lots[].soumissionnaires[].uuid` | string | 18/94 (358) | UUID (358 distinct) | UUID of this object in SEAO. |
| `lots[].soumissionnaires[].nomOrganisation` | string | 18/94 (358) | text, 3–32 chars, 33 distinct, e.g. `911PRO INC.` | Bidder name. |
| `lots[].soumissionnaires[].adresseOrganisation` | label | 18/94 (358) | 28 distinct, e.g. `0 = 1240 rue Labadie Longueuil QC CAN J4B1C7`; `0 = 109 Tsse Pierre Sainte-Sophie QC CAN J5J1A4`; `0 = 3026 rue Anderson 202 Terrebonne QC CAN J6Y1W1` | Organisation address, as one formatted line (label object, id 0). |
| `lots[].soumissionnaires[].neq` | string | 18/94 (355) | text, 10–10 chars, 25 distinct, e.g. `1149634850` | Québec enterprise number (NEQ, 10 digits). Null for bidders without one (foreign companies). |
| `lots[].soumissionnaires[].contact` | object | 18/94 (358) |  | Contact person of the organisation. |
| `lots[].soumissionnaires[].contact.uuid` | string | 18/94 (358) | UUID (46 distinct) | UUID of this object in SEAO. |
| `lots[].soumissionnaires[].contact.prenom` | string | 18/94 (358) | text, 3–14 chars, 28 distinct, e.g. `Jonathan` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `lots[].soumissionnaires[].contact.nom` | string | 18/94 (358) | text, 4–10 chars, 28 distinct, e.g. `Bouffard` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `lots[].soumissionnaires[].contact.telephone` | string | 18/94 (358) | text, 10–12 chars, 29 distinct, e.g. `4506559111` | Phone number, usually 10 digits without separators. |
| `lots[].soumissionnaires[].contact.telephoneExtension` | string | 14/94 (149) | text, 0–6 chars, 15 distinct, e.g. `103`; `""` (94) | Phone extension. Empty string when none. |
| `lots[].soumissionnaires[].contact.courriel` | string | 18/94 (358) | email (30 distinct) | Email address. |
| *`lots[].soumissionnaires[].contact` · always-null keys* | null | 0/94 | always null | `salutation`: Courtesy title (M., Mme) |
| `lots[].soumissionnaires[].contractant` | boolean | 18/94 (358) | False (302); True (56) | True when this bidder got the contract (winner). |
| `lots[].soumissionnaires[].conforme` | label | 11/94 (142) | `1 = Oui / Yes` (136); `2 = Non / No` (6) | Bid compliant (label: 1 = Oui, 2 = Non). |
| `lots[].soumissionnaires[].montantSoumission` | number | 18/94 (358) | 0.0 – 11 578 189.46 (233 distinct) | Bid amount, number. 0.0 seen: a bidder that did not price this lot. |
| `lots[].soumissionnaires[].contratMontant` | number | 15/94 (55) | 14 872.02 – 11 400 533.94 (55 distinct) | Amount of the awarded contract, as a number. Filled only for the winning bidder(s). |
| `lots[].soumissionnaires[].montantSoumis` | label | 18/94 (358) | 233 distinct, e.g. `0 = 27333.870000 $`; `0 = 27374.970000 $`; `0 = 31522.700000 $` | Bid amount, formatted text (label object, id 0). |
| `lots[].soumissionnaires[].montantContrat` | label | 15/94 (55) | 55 distinct, e.g. `0 = 169868.660000 $`; `0 = 431541.290000 $`; `0 = 53897.980000 $` | Contract amount, formatted text (label object, id 0). |
| `lots[].soumissionnaires[].montantContratAvecOptions` | label | 1/94 (3) | `0 = 288811.12 $` (1); `0 = 574673.88 $` (1); `0 = 488954.96 $` (1) | Contract amount with options, formatted text. |
| `lots[].soumissionnaires[].dateConclusionContratUtc` | string | 15/94 (56) | 2019-03-20 → 2024-12-23 | Date the contract was concluded (signed), UTC. Usually midnight Québec time (04:00 or 05:00 UTC). |
| `lots[].soumissionnaires[].datePublicationContrat` | string | 15/94 (56) | 2019-04-24 → 2025-04-15 | Publication date of the contract, UTC. |
| `lots[].soumissionnaires[].fournisseurBordereauValide` | boolean † | 18/94 (358) | False (358) | Whether the supplier's digital bid form (bordereau) was validated. Almost always false. |
| *`lots[].soumissionnaires[]` · always-null keys* | null | 0/94 | always null | `admissible`: Bid declared eligible (admissible); `acceptable`: Bid declared acceptable (quality evaluation); `franchiPremiereEtape`: Bid passed the first stage of a two-stage process; `contratTi`: IT contract details (contrat TI); `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| `lots[].statutId` | integer | 18/94 (110) | 1 (110) | Lot status id (1 = active). |
| `lots[].pretPourPublication` | boolean | 18/94 (110) | False (110) | Internal workflow flag: object ready to be published. |
| `lots[].datePublicationUtc` | string | 15/94 (60) | 2019-04-24 → 2025-04-15 | Publication date of the lot results, UTC. |
| *`lots[]` · always-null keys* | null | 0/94 | always null | `dateAnnulationUtc`: Cancellation date, UTC; `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| `lotsSansSoumissions` | list of objects | 2/94 | 1–5 items per row, 6 in total | Lots that received no bid. |
| `lotsSansSoumissions[].uuid` | string | 2/94 (6) | UUID (6 distinct) | UUID of this object in SEAO. |
| `lotsSansSoumissions[].avisUUID` | string | 2/94 (6) | always the all-zero UUID | Always all-zero (not filled). |
| `lotsSansSoumissions[].description` | string † | 2/94 (6) | `Lot 04 - Véhicule Hyundai` (1); `Lot 05 - Véhicule Nissan` (1); `Lot 06 - Véhicule Subaru` (1); `Lot 07 - Véhicule Toyota` (1); `Lot 08 - Véhicule Volkswagen` (1); `Lot 02 - Fourgonnette à motorisation diesel »` (1) | Lot name. |
| `lotsSansSoumissions[].organisationSousTypeId` | integer | 2/94 (6) | 0 (6) | Buyer category id (see code list). 0 in placeholder objects. |
| `lotsSansSoumissions[].typeAvisId` | integer | 2/94 (6) | 0 (6) | Notice type id (see code list). 0 in placeholder objects. |
| `lotsSansSoumissions[].statutId` | integer | 2/94 (6) | 0 (6) | Status id of the object (1 = active for lots). 0 in placeholder objects. |
| *`lotsSansSoumissions[]` · always-null keys* | null | 0/94 | always null | `dateConclusionContratUtc`: Date the contract was concluded (signed), UTC; `datePrevueFinContratUtc`: Planned end date of the contract, UTC; `datePublicationUtc`: Publication date in SEAO, UTC; `soumissions`: Bids received; `contrats`: Contracts; `dateLimiteReceptionDesOffres`: Closing date for bids on this lot, UTC; `boutonEffectuerCorrectif`: UI button state ("make a correction"); `populerSoumissions`: UI flag; `divulguerAdmissibilite`: Whether eligibility results are disclosed for the lot; `divulguerConformite`: Whether compliance results are disclosed for the lot; `divulguerAcceptabilite`: Whether acceptability results are disclosed for the lot; `raisonAnnulationId`: Lot cancellation reason id; `dateAnnulationUtc`: Cancellation date, UTC; `statutLot`: Lot status (label); `peutSupprimer`: UI permission ("can delete"); `annulationMenuAvisId`: Internal menu id (UI); `gestionLotMenuAvisId`: Internal menu id (UI); `pretPourPublication`: Internal workflow flag: object ready to be published; `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| `conclusionContratApresPublication` | boolean † | 86/94 | False (46); True (40) | True for calls for tenders (contract concluded after the notice was published), false for contract notices (type 10). Checked: it splits exactly by type in this file. |
| `contrats` | list of objects | 68/94 | 1–12 items per row, 202 in total | One entry per bidder (not only the winner). `contractant = true` marks the winner(s). Null for notices awarded by lot (see `lots`). |
| `contrats[].uuid` | string | 68/94 (202) | UUID (202 distinct) | UUID of this object in SEAO. |
| `contrats[].nomOrganisation` | string | 68/94 (202) | text, 3–67 chars, 147 distinct, e.g. `911PRO INC.` | Bidder name. |
| `contrats[].adresseOrganisation` | label | 68/94 (201) | 139 distinct, e.g. `0 = 1575 boul. Lionel-Boulet Varennes QC CAN J3X1P7`; `0 = 109 Tsse Pierre Sainte-Sophie QC CAN J5J1A4`; `0 = 1240 rue Labadie Longueuil QC CAN J4B1C7` | Organisation address, as one formatted line (label object, id 0). |
| `contrats[].neq` | string | 68/94 (180) | text, 10–10 chars, 116 distinct, e.g. `1149543804` | Québec enterprise number (NEQ, 10 digits). Null for bidders without one (foreign companies). |
| `contrats[].contact` | object | 68/94 (202) |  | Contact person of the organisation. |
| `contrats[].contact.uuid` | string | 68/94 (202) | UUID (184 distinct) | UUID of this object in SEAO. |
| `contrats[].contact.prenom` | string | 67/94 (192) | text, 3–22 chars, 110 distinct, e.g. `Pierre` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `contrats[].contact.nom` | string | 67/94 (192) | text, 3–15 chars, 125 distinct, e.g. `Malo` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `contrats[].contact.telephone` | string | 67/94 (191) | text, 10–17 chars, 131 distinct, e.g. `5147127777` | Phone number, usually 10 digits without separators. |
| `contrats[].contact.telephoneExtension` | string | 46/94 (89) | text, 0–7 chars, 47 distinct, e.g. `226`; `""` (25) | Phone extension. Empty string when none. |
| `contrats[].contact.courriel` | string | 67/94 (190) | email (128 distinct) | Email address. |
| *`contrats[].contact` · always-null keys* | null | 0/94 | always null | `salutation`: Courtesy title (M., Mme) |
| `contrats[].contractant` | boolean | 68/94 (202) | False (137); True (65) | True when this bidder got the contract (winner). |
| `contrats[].conforme` | label | 38/94 (112) | `1 = Oui / Yes` (107); `2 = Non / No` (5) | Bid compliant (label: 1 = Oui, 2 = Non). Null when the buyer did not say. |
| `contrats[].montantSoumission` | number | 66/94 (198) | 2 270.76 – 37 744 299.06 (173 distinct) | Amount of the bid, as a number (CAD unless the unit says otherwise). |
| `contrats[].contratMontant` | number | 60/94 (65) | 5 619.25 – 16 203 062.28 (63 distinct) | Amount of the awarded contract, as a number. Filled only for the winning bidder(s). |
| `contrats[].montantSoumis` | label | 66/94 (198) | 173 distinct, e.g. `0 = 400308.810000 $`; `0 = 247598.660000 $`; `0 = 372461.510000 $` | Bid amount, formatted text `"400308.810000 $"` (label object, id 0). Same value as `montantSoumission`. |
| `contrats[].montantContrat` | label | 60/94 (65) | 63 distinct, e.g. `0 = 400308.810000 $`; `0 = 3712701.440000 $`; `0 = 2163450.080000 $` | Contract amount, formatted text (label object, id 0). Same value as `contratMontant`. |
| `contrats[].montantContratAvecOptions` | label | 5/94 (6) | `0 = 13636.79 $` (1); `0 = 1463785.51 $` (1); `0 = 7001287.65 $` (1); `0 = 459579.26 $` (1); `0 = 2075807.05 $` (1); `0 = 17539932.81 $` (1) | Contract amount including options, formatted text. |
| `contrats[].dateConclusionContratUtc` | string | 60/94 (65) | 2013-11-29 → 2026-11-10 | Date the contract was concluded (signed), UTC. Usually midnight Québec time (04:00 or 05:00 UTC). |
| `contrats[].datePublicationContrat` | string | 60/94 (65) | 2014-04-22 → 2026-11-17 | Publication date of the contract, UTC. |
| `contrats[].fournisseurBordereauValide` | boolean † | 68/94 (202) | False (196); True (6) | Whether the supplier's digital bid form (bordereau) was validated. Almost always false. |
| *`contrats[]` · always-null keys* | null | 0/94 | always null | `admissible`: Bid eligible; `acceptable`: Bid declared acceptable (quality evaluation); `franchiPremiereEtape`: Bid passed the first stage of a two-stage process; `contratTi`: IT contract details (contrat TI); `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| `informationSupplementaire` | string | 8/94 | text, 47–776 chars, 8 distinct, e.g. `NOM DE LA SECTION: Statut de l’avis SOUSTRACTION: Cont…` | Free-text information added by the buyer. |
| `avisResumeDiffusionResultat` | object | 86/94 |  | Where results are published (same block as in `consulter`). |
| *`avisResumeDiffusionResultat` · always-null keys* | null | 0/94 | always null | `description`: Description |
| `avisResumeDispositionLoiReglement` | object | 86/94 | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `article`, `articleSection`, `motif` | Legal provision (same block as in `consulter`). All null here. |
| `uniteMontantSoumis` | list of labels | 86/94 | 15–15 items. 15 distinct, e.g. `1 = $`; `2 = $/AN / $/YEAR`; `3 = $/KM` | Reference list of the 15 amount units (identical on every notice). Decodes `uniteMontantSoumisId` and the open-data `bids[].valueUnit`. |
| `avisResumeResultatsSaisieAutreOrganisation` | list of objects | 10/94 | 1–3 items per row, 14 in total | Results entered by other organisations: for a grouped / mandated purchase, the contracts each participating organisation concluded under it. |
| `avisResumeResultatsSaisieAutreOrganisation[].uuid` | string | 10/94 (14) | UUID (10 distinct) | UUID of this object in SEAO. |
| `avisResumeResultatsSaisieAutreOrganisation[].nomOrganisation` | string | 10/94 (14) | text, 36–63 chars, 3 distinct, e.g. `Ville de Montréal - Service du matériel roulant et des…` | Organisation that concluded the contract. |
| `avisResumeResultatsSaisieAutreOrganisation[].numero` | string | 10/94 (14) | text, 7–8 chars, 10 distinct, e.g. `20062481` | Internal id of the related contract notice (same numbering as `id`). |
| `avisResumeResultatsSaisieAutreOrganisation[].numeroReference` | string | 10/94 (14) | text, 8–8 chars, 10 distinct, e.g. `24-20746` | Notice number (`numero`) of the related contract notice. |
| `avisResumeResultatsSaisieAutreOrganisation[].montantContrat` | number | 10/94 (14) | 76 076.66 – 14 350 854.12 (14 distinct) | Contract amount, CAD. |
| `avisResumeResultatsSaisieAutreOrganisation[].montantTotalOptions` | number | 3/94 (5) | 288811.12 (1); 574673.88 (1); 488954.96 (1); 2075807.05 (1); 17539932.81 (1) | Total amount of the options, CAD. |
| `estUnAvisAnnule` | boolean | 86/94 | False (84); True (2) | True when the notice is cancelled. |
| `estFournisseur` | boolean | 86/94 | True (46); False (40) | True for contract notices (type 10), false for calls for tenders (checked: splits exactly by type here). Probably decides whether the tab lists "suppliers" or "bidders". |
| `estDiffusionResultatsAilleurs` | boolean | 86/94 | False (86) | Results published elsewhere than SEAO. Always false here. |
| *always-null keys* | null | 0/94 | always null | `lotsAnnules`: Cancelled lots (wrapped); `soumissionnaires`: Bidders (top level); `montantSoumis`: Never filled here; `medianePrixDuMarcheProposee`: Proposed market median price; `descriptionObjetContratHtml`: Description of the contract object, HTML; `avisResumeRapportVerificateur`: Auditor report |

### resultats_ouverture

From `GET /avis/get-consulter-resultats-ouverture-publies-for-avis/{uuid}`. Present in 45 rows. It is the result of the public bid opening: every bid received, with the bidder's full record (address, contact, NEQ).

- `soumissions[]` for notices without lots (35 rows with bids, 91 bids).
- `listeLots[].lot.soumissions[]` for notices with lots (8 rows, 43 lots, 149 bids).

The bidder records are much more detailed than in `conclusion_contrat`. They include personal contact data (names, phone numbers, emails) of the bidders' staff.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `avisUUID` | string | 45/94 | UUID (44 distinct) incl. all-zero | Notice UUID. All-zero on 2 notices (block present but not filled). |
| `soumissions` | list of objects | 35/94 | 0–12 items per row, 91 in total | Bids received, for notices not split into lots. Empty list when the notice has lots (see `listeLots`). |
| `soumissions[].uuid` | string | 35/94 (91) | UUID (91 distinct) | UUID of this object in SEAO. |
| `soumissions[].soumissionnaire` | object | 35/94 (91) |  | Full bidder record (organisation, address, contact). |
| `soumissions[].soumissionnaire.uuid` | string | 35/94 (91) | UUID (91 distinct) | UUID of the bidder record for this notice. |
| `soumissions[].soumissionnaire.sousTypeId` | integer | 35/94 (91) | 1 (69); 2 (14); 0 (7); 8 (1) | Supplier sub-type: 1 = company with a NEQ (Québec-registered), 2 = company without NEQ (foreign), 0 = not set (checked against NEQ and country). 8 seen once, meaning unknown. |
| `soumissions[].soumissionnaire.juridiquementForme` | boolean | 19/94 (47) | False (47) | Legal-form flag of the supplier (inferred). Always false when set. |
| `soumissions[].soumissionnaire.numeroEntrepriseQuebec` | string | 35/94 (80) | text, 0–10 chars, 60 distinct, e.g. `1171530869`; `""` (6) | Québec enterprise number (NEQ, 10 digits). Empty for foreign companies. |
| `soumissions[].soumissionnaire.nomEtNeqEntreprise` | string | 9/94 (21) | `""` (21) | Combined "name + NEQ" display string. Always empty. |
| `soumissions[].soumissionnaire.organisationId` | integer | 34/94 (90) | 4 935 – 20 034 426 (75 distinct) | Internal SEAO id of the supplier organisation. Stable across notices (unlike `uuid`). |
| `soumissions[].soumissionnaire.nomOrganisation` | string | 35/94 (91) | text, 8–67 chars, 80 distinct, e.g. `911PRO INC.` | Organisation name. |
| `soumissions[].soumissionnaire.siteWeb` | string | 29/94 (58) | URL (42 distinct) | Bidder website. |
| `soumissions[].soumissionnaire.adresse` | object | 35/94 (91) |  | Structured address. |
| `soumissions[].soumissionnaire.adresse.uuid` | string | 35/94 (91) | UUID (91 distinct) | UUID of this object in SEAO. |
| `soumissions[].soumissionnaire.adresse.adresseLigne1` | string | 35/94 (91) | text, 4–42 chars, 78 distinct, e.g. `109 Tsse Pierre` | Street address, line 1. |
| `soumissions[].soumissionnaire.adresse.adresseLigne2` | string | 8/94 (14) | text, 4–25 chars, 14 distinct, e.g. `30e étage` | Street address, line 2 (suite, floor). |
| `soumissions[].soumissionnaire.adresse.positionGeographiqueCode` | string | 35/94 (91) | `CAN` (82); `OTHER` (8); `USA` (1) | `CAN`, `USA` or `OTHER`: decides which of province / state / free city is used. |
| `soumissions[].soumissionnaire.adresse.ville` | string | 13/94 (22) | text, 4–16 chars, 15 distinct, e.g. `Mississauga` | City name, filled only when `villeId` is null (cities outside Québec). |
| `soumissions[].soumissionnaire.adresse.villeId` | integer | 31/94 (69) | 231 – 1 340 (25 distinct) | SEAO city id (420 = Montréal, 1091 = Longueuil, 946 = Terrebonne). Null for cities outside Québec. |
| `soumissions[].soumissionnaire.adresse.provinceCanadienneCode` | string | 34/94 (82) | `QC` (69); `ON` (12); `AB` (1) | Canadian province code (`QC`, `ON`, `AB`). Null outside Canada. |
| `soumissions[].soumissionnaire.adresse.etatAmericainCode` | string | 2/94 | `PA` (1); `AK` (1) | US state code. Filled only for US addresses. |
| `soumissions[].soumissionnaire.adresse.paysCode` | string | 35/94 (91) | `CAN` (82); `FR` (4); `GB` (2); `CH` (1); `USA` (1); `IT` (1) | Country code (`CAN`, `FR`, `GB`, `CH`, `USA`, `IT`). |
| `soumissions[].soumissionnaire.adresse.adressePrincipale` | boolean | 35/94 (91) | True (57); False (34) | True when this is the organisation's main address. |
| `soumissions[].soumissionnaire.adresse.adresseAcheteur` | boolean | 35/94 (91) | True (51); False (40) | True when this is the organisation's purchasing (billing) address (inferred). |
| `soumissions[].soumissionnaire.adresse.organisationUUID` | string | 35/94 (91) | always the all-zero UUID | UUID of the organisation this object belongs to. All-zero when not filled. |
| `soumissions[].soumissionnaire.adresse.adresseLivraisonOptionAchatRapide` | boolean | 35/94 (91) | False (91) | Delivery address for SEAO's quick purchase option (document ordering). Always false. |
| `soumissions[].soumissionnaire.adresse.listeOptionAchatRapide` | list | 0/94 | always empty | Quick purchase options of the address. Never filled. |
| `soumissions[].soumissionnaire.adresse.actif` | boolean | 35/94 (91) | True (80); False (11) | Record is active in SEAO. |
| `soumissions[].soumissionnaire.adresse.codePostal` | string | 35/94 (91) | text, 4–7 chars, 77 distinct, e.g. `J5J1A4` | Postal code, without space. |
| `soumissions[].soumissionnaire.contact` | object | 35/94 (91) |  | Contact person of the organisation. |
| `soumissions[].soumissionnaire.contact.uuid` | string | 35/94 (91) | UUID (91 distinct) | UUID of this object in SEAO. |
| `soumissions[].soumissionnaire.contact.organisationUUID` | string | 35/94 (91) | always the all-zero UUID | UUID of the organisation this object belongs to. All-zero when not filled. |
| `soumissions[].soumissionnaire.contact.prenom` | string | 35/94 (91) | text, 0–22 chars, 64 distinct, e.g. `Jonathan`; `""` (5) | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `soumissions[].soumissionnaire.contact.nom` | string | 35/94 (91) | text, 0–15 chars, 69 distinct, e.g. `Lapointe`; `""` (5) | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `soumissions[].soumissionnaire.contact.fonction` | string | 35/94 (91) | text, 0–44 chars, 51 distinct, e.g. `Président`; `""` (18) | Job title of the contact. |
| `soumissions[].soumissionnaire.contact.langueCorrespondanceId` | integer | 33/94 (83) | 1 (67); 2 (16) | Language of correspondence: 1 = French, 2 = English (checked against addresses: all Alberta contacts are 2). |
| `soumissions[].soumissionnaire.contact.telephone` | string | 35/94 (91) | text, 0–17 chars, 76 distinct, e.g. `5142965413`; `""` (5) | Phone number, usually 10 digits without separators. |
| `soumissions[].soumissionnaire.contact.telephoneExtension` | string | 35/94 (91) | text, 0–5 chars, 21 distinct, e.g. `226`; `""` (68) | Phone extension. Empty string when none. |
| `soumissions[].soumissionnaire.contact.courriel` | string | 35/94 (91) | email (75 distinct) | Email address. |
| `soumissions[].soumissionnaire.contact.cellulaire` | string | 35/94 (91) | text, 0–13 chars, 35 distinct, e.g. `5148206986`; `""` (50) | Mobile phone number. Mostly empty. |
| `soumissions[].soumissionnaire.contact.actif` | boolean | 35/94 (91) | True (83); False (8) | Record is active in SEAO. |
| `soumissions[].soumissionnaire.fournisseurFrequentOrganisationUUID` | string | 35/94 (91) | UUID (2 distinct) incl. all-zero | UUID of the buyer for which this bidder is a saved "frequent supplier" (inferred). All-zero when not used. |
| `soumissions[].soumissionnaire.organisationUUID` | string | 35/94 (91) | always the all-zero UUID | UUID of the supplier organisation. Filled in `listeLots`, all-zero in `soumissions`. |
| `soumissions[].soumissionnaire.isContactFormHidden` | boolean | 35/94 (91) | False (91) | UI flag. Always false. |
| `soumissions[].soumissionnaire.actif` | boolean | 35/94 (91) | True (81); False (10) | Bidder record active. |
| `soumissions[].soumissionnaire.dateAjoutUtc` | string | 35/94 (91) | 2024-06-28 → 2026-11-09 (+ `1900-01-01`/`0001-01-01` placeholders) | Date the supplier was added to the notice, UTC. `1900-01-01` = unknown (migrated records). |
| `soumissions[].soumissionnaire.copie` | boolean † | 35/94 (91) | False (91) | Internal flag. Always false. |
| `soumissions[].soumissionnaire.confirmerInformationFournisseur` | boolean † | 35/94 (91) | True (91) | Supplier information confirmed by the buyer. Always true. |
| *`soumissions[].soumissionnaire` · always-null keys* | null | 0/94 | always null | `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice; `soumissionnaireCreeAvecFournisseurFrequent`: Bidder created from the buyer's frequent-supplier list; `fournisseurBordereauValide`: Whether the supplier's digital bid form (bordereau); `organisationNumeroBordereauSoumission`: Bid form number of the organisation; `bordereauSoumission`: Digital bid form; `soumissionsParLots`: Bids by lot |
| `soumissions[].adresseSoumissionnaire` | label | 35/94 (91) | 78 distinct, e.g. `0 = 109 Tsse Pierre Sainte-Sophie QC CAN J5J1A4`; `0 = 1240 rue Labadie Longueuil QC CAN J4B1C7`; `0 = 11701 rue sherbrooke Est Montréal QC CAN H1B1C3` | Bidder address, as one formatted line (label object, id 0). |
| `soumissions[].arqId` | integer † | 9/94 (21) | 1 (17); 3 (4) | Status of the bidder's Revenu Québec attestation (ARQ) (inferred from the name and the `displayArqColumn` flag). Values 1 and 3 seen, labels unknown. |
| `soumissions[].montantSoumis` | number † | 33/94 (87) | 37 895.76 – 14 350 854.12 (87 distinct) | Bid amount, number (CAD). |
| `soumissions[].uniteMontantSoumisId` | integer † | 35/94 (91) | 1 (91) | Unit of the amount (1 = `$`). |
| `soumissions[].franchiPremiereEtape` | boolean † | 35/94 (91) | False (91) | Bid passed the first stage of a two-stage process. Always false here. |
| `soumissions[].contractant` | boolean † | 28/94 (75) | False (47); True (28) | True for the winning bidder, once the contract is concluded. Null before. |
| `soumissions[].fournisseurBordereauValide` | boolean † | 35/94 (91) | False (91) | Whether the supplier's digital bid form (bordereau) was validated. Almost always false. |
| `soumissions[].organisationSousTypeId` | integer | 35/94 (91) | 0 (91) | Buyer category id (see code list). 0 in placeholder objects. |
| `soumissions[].typeAvisId` | integer | 35/94 (91) | 0 (91) | Notice type id (see code list). 0 in placeholder objects. |
| `soumissions[].montantSoumisEstEditable` | boolean | 35/94 (91) | False (91) | UI flag: amount can be edited. Always false. |
| `soumissions[].fournisseurId` | integer | 35/94 (91) | 825 827 – 20 293 606 (91 distinct) | Internal SEAO id of the supplier (bidder) record. |
| `soumissions[].dateCreationUtc` | string | 35/94 (91) | 2024-06-28 → 2026-11-09 (+ `1900-01-01`/`0001-01-01` placeholders) | Creation date of the record, UTC. `1900-01-01` or `0001-01-01` = unknown (records migrated from the old SEAO). |
| `soumissions[].rangObtenuQualiteSeulementVisible` | boolean | 35/94 (91) | False (91) | UI flag: show the rank column (quality-only award). Always false. |
| `soumissions[].estDDPMunicipal` | boolean | 35/94 (91) | False (91) | Notice is a municipal "demande de prix" (price request). Always false here. |
| *`soumissions[]` · always-null keys* | null | 0/94 | always null | `admissible`: Bid declared eligible (admissible); `conforme`: Bid declared compliant (conforme); `contrat`: Contract created from this bid; `lotId`: Lot id; `lot`: Lot the bid belongs to; `aSoumissionne`: Whether the supplier submitted a bid; `acceptable`: Bid declared acceptable (quality evaluation); `boutonEffectuerCorrectif`: UI button state ("make a correction"); `soumissionNonRetenue`: Notice of bid not retained (rejection letter workflow); `natureContratId`: Nature of the contract id: 1 = Approvisionnement (biens); `estMondeMunicipal`: True when the buyer is a municipal body (municipal rules apply); `estDateEffectiveLcomAtteinte`: Whether the effective date of a legal regime SEAO calls "LCOM" has been reached for this notice; `rangObtenu`: Rank obtained (quality-only awards); `negociationAEuLieu`: Whether a negotiation took place; `dateEnvoiAvisEcritUtc`: Date the written notice was sent to the bidder; `dateAdjudicationUtc`: Award date; `pretPourPublication`: Internal workflow flag: object ready to be published; `estAdmissibleContractant`: Bidder eligible to contract |
| `datePublicationResultatsOuverture` | string | 43/94 | 2014-03-04 → 2026-11-09 | Publication date of the opening results, UTC. |
| `dateDerniereRevisionUtc` | string | 18/94 | 2019-03-25 → 2026-11-09 | Date of the last correction of the results, UTC. |
| `dateFermetureAvis` | string | 43/94 | 2013-10-10 → 2026-11-05 | Closing date of the notice, UTC. |
| `titreAvis` | string | 43/94 | text, 41–182 chars, 43 distinct, e.g. `Acquisition de deux (2) vérins hydrauliques du type pl…` | Notice title. |
| `organisme` | object | 43/94 |  | Buyer organisation (mostly empty fields). |
| `organisme.id` | integer | 43/94 | 0 (43) | Always 0 (not filled). |
| `organisme.uuid` | string | 43/94 | UUID (7 distinct) | Buyer organisation UUID. |
| `organisme.actif` | boolean | 43/94 | False (43) | Always false (not filled). |
| `organisme.typeOrganisationId` | integer | 43/94 | 0 (43) | Always 0. |
| `organisme.nom` | string | 43/94 | text, 21–53 chars, 7 distinct, e.g. `Société de transport de Montréal` | Buyer name. |
| `organisme.exemptionTaxes` | boolean | 43/94 | False (43) | Tax exemption. Always false. |
| `organisme.niveau` | integer | 43/94 | 0 (43) | Level in the organisation tree. Always 0. |
| *`organisme` · always-null keys* | null | 0/94 | always null | `sousTypeId`: Supplier sub-type: 1 = company with a NEQ (Québec-registered), 2 = company without NEQ (foreign), 0 = not set (checked against NEQ and country); `neq`: Québec enterprise number (NEQ, 10 digits); `abreviation`: Abbreviation of the organisation name; `telephone`: Phone number, usually 10 digits without separators; `telephoneExtension`: Phone extension; `siteWeb`: Website URL; `juridiquementForme`: Legal-form flag of the supplier (inferred); `nomEtNeqEntreprise`: Combined "name + NEQ" display string; `adresses`: List of addresses; `adressePrincipale`: True when this is the organisation's main address; `compteFacturation`: Billing account; `nomOrganisationParent`: Parent organisation name; `sousType`: Organisation sub-type object; `adresse`: Structured address; `numeroBordereauSoumission`: Bid form number; `dateDerniereCommande`: Date of the last document order; `dateDerniereTache`: Date of the last task |
| `adresseOuvertureSoumissionAvis` | object | 32/94 |  | Address of the public bid opening (structured). |
| `adresseOuvertureSoumissionAvis.uuid` | string | 32/94 | UUID (13 distinct) | UUID of this object in SEAO. |
| `adresseOuvertureSoumissionAvis.adresseLigne1` | string | 32/94 | text, 19–60 chars, 12 distinct, e.g. `275, rue Notre-Dame Est` | Street address, line 1. |
| `adresseOuvertureSoumissionAvis.adresseLigne2` | string | 22/94 | `rez-de-chaussée` (14); `Bureau 1170, portail Nord-Ouest, rez-de-chaussée` (5); `155, rue Notre-Dame Est, Rez-de-chaussée` (1); `2041` (1); `Pavillon Lahaise, 5e étage, aile 505 : bureau LA-505-19` (1) | Street address, line 2 (suite, floor). |
| `adresseOuvertureSoumissionAvis.positionGeographiqueCode` | string | 32/94 | `CAN` (32) | `CAN`, `USA` or `OTHER`: decides which of province / state / free city is used. |
| `adresseOuvertureSoumissionAvis.villeId` | integer | 32/94 | 420 (31); 1348 (1) | SEAO city id (420 = Montréal, 1091 = Longueuil, 946 = Terrebonne). Null for cities outside Québec. |
| `adresseOuvertureSoumissionAvis.provinceCanadienneCode` | string | 32/94 | `QC` (32) | Canadian province code (`QC`, `ON`, `AB`). Null outside Canada. |
| `adresseOuvertureSoumissionAvis.paysCode` | string | 32/94 | `CAN` (32) | Country code (`CAN`, `FR`, `GB`, `CH`, `USA`, `IT`). |
| `adresseOuvertureSoumissionAvis.adressePrincipale` | boolean | 32/94 | True (17); False (15) | True when this is the organisation's main address. |
| `adresseOuvertureSoumissionAvis.adresseAcheteur` | boolean | 32/94 | False (32) | True when this is the organisation's purchasing (billing) address (inferred). |
| `adresseOuvertureSoumissionAvis.organisationUUID` | string | 32/94 | UUID (7 distinct) | UUID of the organisation this object belongs to. All-zero when not filled. |
| `adresseOuvertureSoumissionAvis.adresseLivraisonOptionAchatRapide` | boolean | 32/94 | False (32) | Delivery address for SEAO's quick purchase option (document ordering). Always false. |
| `adresseOuvertureSoumissionAvis.listeOptionAchatRapide` | list | 0/94 | always empty | Quick purchase options of the address. Never filled. |
| `adresseOuvertureSoumissionAvis.actif` | boolean | 32/94 | True (29); False (3) | Record is active in SEAO. |
| `adresseOuvertureSoumissionAvis.codePostal` | string | 32/94 | text, 6–6 chars, 9 distinct, e.g. `H2Y1C6` | Postal code, without space. |
| *`adresseOuvertureSoumissionAvis` · always-null keys* | null | 0/94 | always null | `ville`: City name, filled only when `villeId` is null (cities outside Québec); `etatAmericainCode`: US state code |
| `contacts` | list of objects | 43/94 | 1–3 items per row, 76 in total | Buyer contacts. |
| `contacts[].uuid` | string | 43/94 (76) | UUID (35 distinct) | UUID of this object in SEAO. |
| `contacts[].organisationUUID` | string | 43/94 (76) | UUID (7 distinct) | UUID of the organisation this object belongs to. All-zero when not filled. |
| `contacts[].prenom` | string | 43/94 (76) | text, 5–12 chars, 29 distinct, e.g. `Mandataire` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `contacts[].nom` | string | 43/94 (76) | text, 3–17 chars, 28 distinct, e.g. `Appro` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `contacts[].fonction` | string | 31/94 (40) | `""` (19); `Administrateur de contrats` (12); `Agente d'approvisionnement II` (5); `Agente d'approvisionnement` (2); `Agente d'approvisionnement 2` (1); `Acheteure` (1) | Job title of the contact. |
| `contacts[].langueCorrespondanceId` | integer | 43/94 (76) | 1 (76) | Language of correspondence: 1 = French, 2 = English (checked against addresses: all Alberta contacts are 2). |
| `contacts[].telephone` | string | 43/94 (76) | text, 10–10 chars, 19 distinct, e.g. `5143500800` | Phone number, usually 10 digits without separators. |
| `contacts[].telephoneExtension` | string | 40/94 (62) | text, 0–5 chars, 9 distinct, e.g. `80258`; `""` (45) | Phone extension. Empty string when none. |
| `contacts[].courriel` | string | 40/94 (67) | email (28 distinct) | Email address. |
| `contacts[].cellulaire` | string | 40/94 (62) | `""` (62) | Mobile phone number. Mostly empty. |
| `contacts[].actif` | boolean | 43/94 (76) | True (69); False (7) | Record is active in SEAO. |
| `fuseauHoraireLimiteReceptionOffres` | string | 43/94 | `EST` (43) | Time zone of the closing time. Always `EST`. |
| `delaiLimiteReceptionOffres` | string | 43/94 | `2` (22); `1` (21) | How the closing time is worded: `1` = "Au plus tard" (no later than), `2` = "Avant" (before). Checked against `limiteReceptionOffre`. |
| `listeLots` | list of objects | 8/94 | 1–24 items per row, 43 in total | Bids by lot, for notices split into lots. |
| `listeLots[].avisUUID` | string | 8/94 (43) | UUID (8 distinct) | Notice UUID. |
| `listeLots[].lot` | object | 8/94 (43) |  | The lot and its bids. |
| `listeLots[].lot.uuid` | string | 8/94 (43) | UUID (43 distinct) | UUID of this object in SEAO. |
| `listeLots[].lot.avisUUID` | string | 8/94 (43) | UUID (8 distinct) | UUID of the notice this object belongs to (same as the row `uuid`). |
| `listeLots[].lot.description` | string † | 8/94 (43) | text, 6–47 chars, 29 distinct, e.g. `Lot 01` | Lot name. |
| `listeLots[].lot.dateConclusionContratUtc` | string † | 4/94 (11) | 2019-03-20 → 2023-03-22 | Contract date for the lot, UTC. |
| `listeLots[].lot.datePrevueFinContratUtc` | string † | 3/94 (10) | 2023-12-24 → 2026-03-19 | Planned end of the lot's contract, UTC. |
| `listeLots[].lot.datePublicationUtc` | string | 4/94 (11) | 2019-04-24 → 2023-03-22 | Publication date of the lot results, UTC. |
| `listeLots[].lot.soumissions` | list of objects | 8/94 (43) | 1–7 items per row, 149 in total | Bids on the lot (same fields as `soumissions[]`). |
| `listeLots[].lot.soumissions[].uuid` | string | 8/94 (149) | UUID (149 distinct) | UUID of this object in SEAO. |
| `listeLots[].lot.soumissions[].soumissionnaire` | object | 8/94 (149) |  | Full bidder record (organisation, address, contact). |
| `listeLots[].lot.soumissions[].soumissionnaire.uuid` | string | 8/94 (149) | UUID (25 distinct) | UUID of the bidder record for this notice. |
| `listeLots[].lot.soumissions[].soumissionnaire.sousTypeId` | integer | 8/94 (149) | 1 (149) | Supplier sub-type: 1 = company with a NEQ (Québec-registered), 2 = company without NEQ (foreign), 0 = not set (checked against NEQ and country). 8 seen once, meaning unknown. |
| `listeLots[].lot.soumissions[].soumissionnaire.juridiquementForme` | boolean | 6/94 (120) | False (120) | Legal-form flag of the supplier (inferred). Always false when set. |
| `listeLots[].lot.soumissions[].soumissionnaire.numeroEntrepriseQuebec` | string | 8/94 (149) | text, 10–10 chars, 18 distinct, e.g. `1165698441` | Québec enterprise number (NEQ, 10 digits). Empty for foreign companies. |
| `listeLots[].lot.soumissions[].soumissionnaire.nomEtNeqEntreprise` | string | 1/94 (21) | `""` (21) | Combined "name + NEQ" display string. Always empty. |
| `listeLots[].lot.soumissions[].soumissionnaire.organisationId` | integer | 8/94 (149) | 7 563 – 20 001 685 (19 distinct) | Internal SEAO id of the supplier organisation. Stable across notices (unlike `uuid`). |
| `listeLots[].lot.soumissions[].soumissionnaire.nomOrganisation` | string | 8/94 (149) | text, 3–30 chars, 20 distinct, e.g. `MEGA TECHNICAL HOLDINGS LTD.` | Organisation name. |
| `listeLots[].lot.soumissions[].soumissionnaire.siteWeb` | string | 6/94 (136) | URL (15 distinct) | Bidder website. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse` | object | 8/94 (149) |  | Structured address. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.uuid` | string | 8/94 (149) | UUID (25 distinct) | UUID of this object in SEAO. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.adresseLigne1` | string | 8/94 (149) | text, 11–31 chars, 20 distinct, e.g. `7116 - 67 Street` | Street address, line 1. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.adresseLigne2` | string | 2/94 (26) | `202` (26) | Street address, line 2 (suite, floor). |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.positionGeographiqueCode` | string | 8/94 (149) | `CAN` (149) | `CAN`, `USA` or `OTHER`: decides which of province / state / free city is used. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.ville` | string | 2/94 (27) | `Edmonton` (27) | City name, filled only when `villeId` is null (cities outside Québec). |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.villeId` | integer | 8/94 (122) | 231 – 1 310 (11 distinct) | SEAO city id (420 = Montréal, 1091 = Longueuil, 946 = Terrebonne). Null for cities outside Québec. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.provinceCanadienneCode` | string | 8/94 (149) | `QC` (122); `AB` (27) | Canadian province code (`QC`, `ON`, `AB`). Null outside Canada. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.paysCode` | string | 8/94 (149) | `CAN` (149) | Country code (`CAN`, `FR`, `GB`, `CH`, `USA`, `IT`). |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.adressePrincipale` | boolean | 8/94 (149) | False (103); True (46) | True when this is the organisation's main address. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.adresseAcheteur` | boolean | 8/94 (149) | False (125); True (24) | True when this is the organisation's purchasing (billing) address (inferred). |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.organisationUUID` | string | 8/94 (149) | always the all-zero UUID | UUID of the organisation this object belongs to. All-zero when not filled. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.adresseLivraisonOptionAchatRapide` | boolean | 8/94 (149) | False (149) | Delivery address for SEAO's quick purchase option (document ordering). Always false. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.actif` | boolean | 8/94 (149) | True (145); False (4) | Record is active in SEAO. |
| `listeLots[].lot.soumissions[].soumissionnaire.adresse.codePostal` | string | 8/94 (149) | text, 6–6 chars, 20 distinct, e.g. `T6B3A6` | Postal code, without space. |
| *`listeLots[].lot.soumissions[].soumissionnaire.adresse` · always-null keys* | null | 0/94 | always null | `etatAmericainCode`: US state code; `listeOptionAchatRapide`: Quick purchase options of the address |
| `listeLots[].lot.soumissions[].soumissionnaire.contact` | object | 8/94 (149) |  | Contact person of the organisation. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.uuid` | string | 8/94 (149) | UUID (25 distinct) | UUID of this object in SEAO. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.organisationUUID` | string | 8/94 (149) | always the all-zero UUID | UUID of the organisation this object belongs to. All-zero when not filled. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.prenom` | string | 8/94 (149) | text, 4–9 chars, 19 distinct, e.g. `Jonathan` | First name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`). |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.nom` | string | 8/94 (149) | text, 4–10 chars, 19 distinct, e.g. `Amyotte` | Last name, or a role word for generic mailboxes (`Mandaté`, `Appro`). |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.fonction` | string | 8/94 (122) | text, 6–28 chars, 19 distinct, e.g. `Président` | Job title of the contact. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.langueCorrespondanceId` | integer | 8/94 (149) | 1 (119); 2 (30) | Language of correspondence: 1 = French, 2 = English (checked against addresses: all Alberta contacts are 2). |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.telephone` | string | 8/94 (149) | text, 10–12 chars, 20 distinct, e.g. `7804389330` | Phone number, usually 10 digits without separators. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.telephoneExtension` | string | 7/94 (89) | text, 0–6 chars, 11 distinct, e.g. `108247`; `""` (62) | Phone extension. Empty string when none. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.courriel` | string | 8/94 (149) | email (20 distinct) | Email address. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.cellulaire` | string | 7/94 (80) | text, 0–12 chars, 12 distinct, e.g. `5142693352`; `""` (4) | Mobile phone number. Mostly empty. |
| `listeLots[].lot.soumissions[].soumissionnaire.contact.actif` | boolean | 8/94 (149) | True (149) | Record is active in SEAO. |
| `listeLots[].lot.soumissions[].soumissionnaire.fournisseurFrequentOrganisationUUID` | string | 8/94 (149) | always the all-zero UUID | UUID of the buyer for which this bidder is a saved "frequent supplier" (inferred). All-zero when not used. |
| `listeLots[].lot.soumissions[].soumissionnaire.organisationUUID` | string | 8/94 (149) | UUID (19 distinct) | UUID of the supplier organisation. Filled in `listeLots`, all-zero in `soumissions`. |
| `listeLots[].lot.soumissions[].soumissionnaire.isContactFormHidden` | boolean | 8/94 (149) | False (149) | UI flag. Always false. |
| `listeLots[].lot.soumissions[].soumissionnaire.actif` | boolean | 8/94 (149) | True (149) | Bidder record active. |
| `listeLots[].lot.soumissions[].soumissionnaire.dateAjoutUtc` | string | 8/94 (149) | 2024-11-27 → 2026-01-13 (+ `1900-01-01`/`0001-01-01` placeholders) | Date the supplier was added to the notice, UTC. `1900-01-01` = unknown (migrated records). |
| `listeLots[].lot.soumissions[].soumissionnaire.copie` | boolean † | 8/94 (149) | False (149) | Internal flag. Always false. |
| `listeLots[].lot.soumissions[].soumissionnaire.confirmerInformationFournisseur` | boolean † | 8/94 (149) | True (149) | Supplier information confirmed by the buyer. Always true. |
| *`listeLots[].lot.soumissions[].soumissionnaire` · always-null keys* | null | 0/94 | always null | `numeroSequenceRelance`: Sequence number when the notice is a relaunch ("relance"); `datePublicationRelanceUtc`: Publication date of the relaunch notice; `soumissionnaireCreeAvecFournisseurFrequent`: Bidder created from the buyer's frequent-supplier list; `fournisseurBordereauValide`: Whether the supplier's digital bid form (bordereau); `organisationNumeroBordereauSoumission`: Bid form number of the organisation; `bordereauSoumission`: Digital bid form; `soumissionsParLots`: Bids by lot |
| `listeLots[].lot.soumissions[].adresseSoumissionnaire` | label | 8/94 (149) | 20 distinct, e.g. `0 = 7116 - 67 Street Edmonton AB CAN T6B3A6`; `0 = 109 Tsse Pierre Sainte-Sophie QC CAN J5J1A4`; `0 = 3026 rue Anderson 202 Terrebonne QC CAN J6Y1W1` | Bidder address, as one formatted line (label object, id 0). |
| `listeLots[].lot.soumissions[].admissible` | integer † | 1/94 (8) | 1 (8) | Bid eligible (1 = yes). Mostly null. |
| `listeLots[].lot.soumissions[].conforme` | integer † | 4/94 (24) | 1 (24) | Bid compliant (1 = yes). Mostly null. |
| `listeLots[].lot.soumissions[].arqId` | integer † | 2/94 (16) | 1 (8); 3 (8) | Status of the bidder's Revenu Québec attestation (ARQ) (inferred from the name and the `displayArqColumn` flag). Values 1 and 3 seen, labels unknown. |
| `listeLots[].lot.soumissions[].montantSoumis` | number † | 8/94 (149) | 0.0 – 2 346 219.14 (134 distinct) | Bid amount, number (CAD). 0.0 = lot not priced by this bidder. |
| `listeLots[].lot.soumissions[].uniteMontantSoumisId` | integer † | 8/94 (149) | 1 (149) | Unit of the amount (1 = `$`). |
| `listeLots[].lot.soumissions[].franchiPremiereEtape` | boolean † | 8/94 (149) | False (149) | Bid passed the first stage of a two-stage process. Always false here. |
| `listeLots[].lot.soumissions[].contrat` | object | 8/94 (149) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `acceptable`, `admissible`, `arqId`, `boutonEffectuerCorrectif`, `conforme`, `contractant`, `contratRendementInsatisfaisant`, `contratTi`, `dateConclusionContratUtc`, `datePrevueFinContratUtc`, `datePublicationUtc`, `fournisseurBordereauValide`, `montantContrat`, `montantContratAvecOptions`, `montantContratAvecOptionsVisibilite`, `montantSoumis`, `numeroContrat`, `organisationSousTypeId`, `pretPourPublication`, `soumissionnaire`, `typeAvisId`, `uuid` | Contract created from this bid. |
| `listeLots[].lot.soumissions[].contractant` | boolean † | 5/94 (31) | False (20); True (11) | True for the winner of the lot. Mostly null. |
| `listeLots[].lot.soumissions[].lotId` | integer † | 8/94 (149) | 57 823 – 20 025 631 (43 distinct) | Internal lot id. |
| `listeLots[].lot.soumissions[].lot` | object | 8/94 (149) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `annulationMenuAvisId`, `avisUUID`, `boutonEffectuerCorrectif`, `contrats`, `dateAnnulationUtc`, `dateConclusionContratUtc`, `dateLimiteReceptionDesOffres`, `datePrevueFinContratUtc`, `datePublicationRelanceUtc`, `datePublicationUtc`, `description`, `divulguerAcceptabilite`, `divulguerAdmissibilite`, `divulguerConformite`, `gestionLotMenuAvisId`, `numeroSequenceRelance`, `organisationSousTypeId`, `peutSupprimer`, `populerSoumissions`, `pretPourPublication`, `raisonAnnulationId`, `soumissions`, `statutId`, `statutLot`, `typeAvisId`, `uuid` | Lot the bid belongs to. |
| `listeLots[].lot.soumissions[].fournisseurBordereauValide` | boolean † | 8/94 (149) | False (149) | Whether the supplier's digital bid form (bordereau) was validated. Almost always false. |
| `listeLots[].lot.soumissions[].soumissionNonRetenue` | object | 8/94 (149) |  | Notice of bid not retained (rejection letter workflow). |
| `listeLots[].lot.soumissions[].soumissionNonRetenue.uuid` | string | 8/94 (149) | always the all-zero UUID | UUID of this object in SEAO. |
| `listeLots[].lot.soumissions[].soumissionNonRetenue.contractant` | boolean † | 5/94 (31) | False (20); True (11) | Copy of the bid's `contractant` value. |
| `listeLots[].lot.soumissions[].soumissionNonRetenue.lu` | boolean | 8/94 (149) | False (149) | Read flag. Always false. |
| `listeLots[].lot.soumissions[].soumissionNonRetenue.actif` | boolean | 8/94 (149) | False (149) | Record is active in SEAO. |
| `listeLots[].lot.soumissions[].soumissionNonRetenue.aviserFournisseur` | boolean † | 8/94 (149) | False (149) | Notify the supplier. Always false. |
| *`listeLots[].lot.soumissions[].soumissionNonRetenue` · always-null keys* | null | 0/94 | always null | `raison`: Reason the bid was not retained; `dateTransmissionUtc`: Transmission date; `dateModificationRaisonUtc`: Date the reason was changed; `boutonAviserFournisseur`: UI button state ("notify supplier"); `boutonEffectuerCorrectif`: UI button state ("make a correction") |
| `listeLots[].lot.soumissions[].organisationSousTypeId` | integer | 8/94 (149) | 7 (141); 3 (8) | Buyer category id (see code list). 0 in placeholder objects. |
| `listeLots[].lot.soumissions[].typeAvisId` | integer | 8/94 (149) | 3 (149) | Notice type id (see code list). 0 in placeholder objects. |
| `listeLots[].lot.soumissions[].montantSoumisEstEditable` | boolean | 8/94 (149) | False (149) | UI flag: amount can be edited. Always false. |
| `listeLots[].lot.soumissions[].fournisseurId` | integer | 8/94 (149) | 1 160 839 – 20 184 110 (25 distinct) | Internal SEAO id of the supplier (bidder) record. |
| `listeLots[].lot.soumissions[].dateCreationUtc` | string | 8/94 (149) | 2024-11-27 → 2026-01-13 (+ `1900-01-01`/`0001-01-01` placeholders) | Creation date of the record, UTC. `1900-01-01` or `0001-01-01` = unknown (records migrated from the old SEAO). |
| `listeLots[].lot.soumissions[].natureContratId` | integer | 8/94 (149) | 1 (149) | Nature of the contract id: 1 = Approvisionnement (biens). |
| `listeLots[].lot.soumissions[].rangObtenuQualiteSeulementVisible` | boolean | 8/94 (149) | False (149) | UI flag: show the rank column (quality-only award). Always false. |
| `listeLots[].lot.soumissions[].estMondeMunicipal` | boolean | 8/94 (149) | True (141); False (8) | True when the buyer is a municipal body (municipal rules apply). |
| `listeLots[].lot.soumissions[].estDateEffectiveLcomAtteinte` | boolean | 8/94 (149) | False (149) | Whether the effective date of a legal regime SEAO calls "LCOM" has been reached for this notice. Affects which conditions are shown (inferred, not documented). |
| `listeLots[].lot.soumissions[].pretPourPublication` | boolean † | 8/94 (149) | False (105); True (44) | Workflow flag. |
| `listeLots[].lot.soumissions[].estDDPMunicipal` | boolean | 8/94 (149) | False (149) | Notice is a municipal "demande de prix" (price request). Always false here. |
| *`listeLots[].lot.soumissions[]` · always-null keys* | null | 0/94 | always null | `aSoumissionne`: Whether the supplier submitted a bid; `acceptable`: Bid declared acceptable (quality evaluation); `boutonEffectuerCorrectif`: UI button state ("make a correction"); `rangObtenu`: Rank obtained (quality-only awards); `negociationAEuLieu`: Whether a negotiation took place; `dateEnvoiAvisEcritUtc`: Date the written notice was sent to the bidder; `dateAdjudicationUtc`: Award date; `estAdmissibleContractant`: Bidder eligible to contract |
| `listeLots[].lot.dateLimiteReceptionDesOffres` | string | 8/94 (43) | 2019-01-24 → 2025-12-11 | Closing date for bids on this lot, UTC. |
| `listeLots[].lot.organisationSousTypeId` | integer | 8/94 (43) | 7 (39); 3 (4) | Buyer category id (see code list). 0 in placeholder objects. |
| `listeLots[].lot.typeAvisId` | integer | 8/94 (43) | 3 (43) | Notice type id (see code list). 0 in placeholder objects. |
| `listeLots[].lot.statutId` | integer | 8/94 (43) | 1 (43) | Status id of the object (1 = active for lots). 0 in placeholder objects. |
| `listeLots[].lot.statutLot` | label | 8/94 (43) | `0 = None` (43) | Lot status. Always `0 = None` here. |
| `listeLots[].lot.pretPourPublication` | boolean † | 8/94 (43) | False (29); True (14) | Internal workflow flag: object ready to be published. |
| `listeLots[].lot.numeroSequenceRelance` | string | 8/94 (43) | `""` (43) | Sequence number when the notice is a relaunch ("relance") of an earlier one. Empty string otherwise. |
| *`listeLots[].lot` · always-null keys* | null | 0/94 | always null | `contrats`: Contracts; `boutonEffectuerCorrectif`: UI button state ("make a correction"); `populerSoumissions`: UI flag; `divulguerAdmissibilite`: Whether eligibility results are disclosed for the lot; `divulguerConformite`: Whether compliance results are disclosed for the lot; `divulguerAcceptabilite`: Whether acceptability results are disclosed for the lot; `raisonAnnulationId`: Lot cancellation reason id; `dateAnnulationUtc`: Cancellation date, UTC; `peutSupprimer`: UI permission ("can delete"); `annulationMenuAvisId`: Internal menu id (UI); `gestionLotMenuAvisId`: Internal menu id (UI); `datePublicationRelanceUtc`: Publication date of the relaunch notice |
| `listeLots[].displayMontantContratAvecOptionsColumn` | boolean | 8/94 (43) | False (43) | UI flag: show the "amount with options" column. |
| `listeLots[].displayContratColumns` | boolean | 8/94 (43) | True (40); False (3) | UI flag: show the contract columns. |
| `listeLots[].displayContratTiColumns` | boolean | 8/94 (43) | False (43) | UI flag: show the IT-contract columns. |
| `listeLots[].displayAdjudicationQualiteSeulementColumns` | boolean | 8/94 (43) | False (43) | UI flag: show the quality-only award columns. |
| `listeLots[].displayRangObtenuQualiteSeulementColumn` | boolean | 8/94 (43) | False (43) | UI flag: show the rank column. |
| `listeLots[].displayAcceptableColumn` | boolean | 8/94 (43) | False (43) | UI flag: show the acceptable column. |
| `listeLots[].displayConformeColumn` | boolean | 8/94 (43) | True (43) | UI flag: show the compliant column. |
| `listeLots[].displayAdmissibleColumn` | boolean | 8/94 (43) | False (39); True (4) | UI flag: show the eligible column. |
| `listeLots[].displayArqColumn` | boolean | 8/94 (43) | True (43) | UI flag: show the ARQ (Revenu Québec attestation) column. |
| `listeLots[].conformeColumnIsRequired` | boolean | 8/94 (43) | False (39); True (4) | UI flag: compliance must be filled. |
| `listeLots[].displayFranchiPremiereEtape` | boolean | 8/94 (43) | False (43) | UI flag: show the first-stage column. |
| `listeLots[].montantSoumisEstEditable` | boolean | 8/94 (43) | False (43) | UI flag. Always false. |
| `listeLots[].afficherMessageConclusionContratAvisRelance` | boolean | 8/94 (43) | False (43) | UI flag: show a relaunch message. Always false. |
| *`listeLots[]` · always-null keys* | null | 0/94 | always null | `boutonEffectuerCorrectif`: UI button state; `rappelAviserFournisseur`: UI reminder flag |
| `informationSupplementaire` | string | 4/94 | text, 122–255 chars, 4 distinct, e.g. `Le montant indiqué sont les prix divulgués à la séance…` | Free-text note on the results (e.g. how prices were corrected). |
| `nomFichierOriginalCaptationVideo` | string | 1/94 | text, 84–84 chars, 1 distinct, e.g. `Ouverture de soumission de UDEM2640-20250924_153345-En…` | File name of the video recording of the bid opening. |
| `statutFichierCaptationVideo` | integer | 45/94 | 0 (44); 3 (1) | Status of that video: 0 = none, 3 = available (only value seen with a file name). |
| `franchiPremiereEtape` | boolean | 45/94 | False (45) | Two-stage flag. Always false. |
| *always-null keys* | null | 0/94 | always null | `estUnAvisAnnule`: Cancelled notice; `montantEstimeContrat`: Estimated amount; `lotsAnnules`: Cancelled lots (wrapped) |

### information_finale

From `GET /avis/{uuid}/consulter-information-finale-publie-by-avis`. Present in 26 rows. It is published when a contract ends and gives the total amount actually paid.

| Attribute | Type | Filled | Values seen | Meaning |
|---|---|---|---|---|
| `uuid` | string | 26/94 | UUID (26 distinct) | UUID of the final-information record. |
| `avisUUID` | string | 26/94 | UUID (26 distinct) | Notice UUID. |
| `finContrats` | list of objects | 26/94 | 1–4 items per row, 33 in total | One entry per contract of the notice. |
| `finContrats[].id` | integer | 26/94 (33) | 164 531 – 20 021 324 (33 distinct) | Internal id of the contract-end record. |
| `finContrats[].uuid` | string | 26/94 (33) | UUID (33 distinct) | UUID of this object in SEAO. |
| `finContrats[].informationFinaleUUID` | string | 26/94 (33) | UUID (26 distinct) | UUID of the parent final-information record. |
| `finContrats[].contratUUID` | string | 26/94 (33) | UUID (33 distinct) | UUID of the contract (same as `contrat.uuid`). |
| `finContrats[].dateFinContratUtc` | string † | 26/94 (33) | 2015-06-26 → 2026-01-13 | Actual end date of the contract, UTC. |
| `finContrats[].nbOptionRenouvellement` | integer † | 26/94 (33) | 0 (33) | Number of renewal options used. Always 0 here. |
| `finContrats[].nbOptionAcquisition` | integer † | 26/94 (33) | 0 (33) | Number of additional-purchase options used. Always 0 here. |
| `finContrats[].montantTotal` | number † | 26/94 (33) | 0 – 2 662 869.54 (29 distinct) | Total amount actually paid under the contract, CAD. 0 seen (contract cancelled or nothing paid). Compare with `contrat.montantContrat`. |
| `finContrats[].litige` | boolean † | 25/94 (32) | False (32) | A dispute (litige) exists on the contract. |
| `finContrats[].datePublicationUtc` | string | 26/94 (33) | 2021-04-07 → 2026-10-26 | Publication date of the final information, UTC. |
| `finContrats[].contrat` | object | 26/94 (33) |  | The contract as concluded. |
| `finContrats[].contrat.uuid` | string | 26/94 (33) | UUID (33 distinct) | UUID of this object in SEAO. |
| `finContrats[].contrat.numeroContrat` | string † | 21/94 (25) | text, 7–13 chars, 25 distinct, e.g. `15-14162` | Contract number. |
| `finContrats[].contrat.montantContrat` | number † | 26/94 (33) | 33 630.19 – 3 712 701.44 (33 distinct) | Contract amount at conclusion, CAD. |
| `finContrats[].contrat.dateConclusionContratUtc` | string † | 26/94 (33) | 2014-04-22 → 2023-01-31 | Date the contract was concluded (signed), UTC. Usually midnight Québec time (04:00 or 05:00 UTC). |
| `finContrats[].contrat.datePrevueFinContratUtc` | string † | 23/94 (30) | 2015-06-26 → 2026-03-19 | Planned end date of the contract, UTC. |
| `finContrats[].contrat.datePublicationUtc` | string | 26/94 (33) | 2014-04-22 → 2025-09-26 | Publication date in SEAO, UTC. |
| `finContrats[].contrat.fournisseurBordereauValide` | boolean † | 26/94 (33) | False (33) | Whether the supplier's digital bid form (bordereau) was validated. Almost always false. |
| `finContrats[].contrat.contratRendementInsatisfaisant` | object | 26/94 (33) | placeholder: all-zero UUID, other fields null / 0 / false. Keys: `actif`, `aviserFournisseur`, `boutonAviserFournisseur`, `boutonEffectuerCorrectif`, `dateModificationRaisonUtc`, `dateTransmissionUtc`, `lu`, `raison`, `uuid` | Notice of unsatisfactory performance on the contract. Placeholder when none. |
| `finContrats[].contrat.organisationSousTypeId` | integer | 26/94 (33) | 0 (33) | Buyer category id (see code list). 0 in placeholder objects. |
| `finContrats[].contrat.typeAvisId` | integer | 26/94 (33) | 0 (33) | Notice type id (see code list). 0 in placeholder objects. |
| *`finContrats[].contrat` · always-null keys* | null | 0/94 | always null | `montantContratAvecOptions`: Amount of the contract including options; `contractant`: True when this bidder got the contract (winner); `contratTi`: IT contract details (contrat TI); `soumissionnaire`: The bidder (supplier organisation); `boutonEffectuerCorrectif`: UI button state ("make a correction"); `arqId`: Status of the bidder's Revenu Québec attestation (ARQ); `admissible`: Bid declared eligible (admissible); `conforme`: Bid declared compliant (conforme); `acceptable`: Bid declared acceptable (quality evaluation); `montantSoumis`: Amount of the bid; `montantContratAvecOptionsVisibilite`: UI flag; `pretPourPublication`: Internal workflow flag: object ready to be published |
| `finContrats[].pretPublier` | boolean † | 26/94 (33) | True (33) | Internal workflow flag: ready to be published. |
| `finContrats[].soumissionnaireNom` | string | 26/94 (33) | text, 11–55 chars, 33 distinct, e.g. `15-14162 - Circuit Ford Lincoln Ltée` | `"<numero> - <supplier name>"` of the contractor. |
| `finContrats[].numeroSequenceRelance` | string | 26/94 (33) | `""` (33) | Sequence number when the notice is a relaunch ("relance") of an earlier one. Empty string otherwise. |
| *`finContrats[]` · always-null keys* | null | 0/94 | always null | `montantTotalLitige`: Amount in dispute; `receptionInfrastructure`: Infrastructure acceptance details; `datePublicationRelanceUtc`: Publication date of the relaunch notice; `boutonEffectuerCorrectif`: UI button state ("make a correction") |
| `informationSupplementaire` | string | 26/94 | text, 0–157 chars, 2 distinct, e.g. `Ce contrat a été resilié depuis le 21 décembre 2022. L…`; `""` (25) | Free-text note (e.g. contract terminated early). Empty string when none. |
| `dateDerniereRevisionUtc` | string | 1/94 | 2024-01-22 → 2024-01-22 | Last correction, UTC. |

### depenses_supplementaires

From `GET /avis/{uuid}/depenses-supplementaires` ("Dépenses supplémentaires": extra spending beyond the contract amount). Null in every row of this file because no notice has `sectionDepenseSuppVisible = true`, so its structure is not known yet.

---

### Code lists

Values seen in this file. The full lists are in [seao_search_api.md](seao_search_api.md#field-dictionaries).

**`typeAvisId`**: 3 Avis d’appel d’offres (Call for Tenders), 10 Contrat à la suite d'un achat mandaté ou d'un regroupement d’organismes (Contract for mandated purchases or for a grouping of organizations), 17 Avis d’appel d’offres régionalisé (Regionalized public call for tenders).

**`statutAvisId`**: 7 Annulé (Cancelled), 8 En attente des résultats d’ouverture (Waiting for opening results), 9 En attente de conclusion du contrat (Waiting for contract awarding), 10 Contrat conclu (Contract awarded), 12 Terminé (Finished).

**`organisationSousTypeId`** (buyer category): 3 Centres de services scolaires, 5 Universités, 6 Réseau de la santé et des services sociaux, 7 Organismes municipaux.

**`uniteMontantSoumis`** (amount units, decodes `uniteMontantSoumisId` and the open-data `bids[].valueUnit`):

| id | Unit | id | Unit | id | Unit |
|---|---|---|---|---|---|
| 1 | `$` | 6 | `$US` | 11 | `$/m³` |
| 2 | `$/AN` (per year) | 7 | `%` | 12 | `$/m²` |
| 3 | `$/KM` | 8 | `$/TM` (per metric ton) | 13 | `$/lb` |
| 4 | `$/L` | 9 | `$/h` | 14 | `$/kg` |
| 5 | `$CH` (each, `$EA`) | 10 | `points` | 300000 | `$/m lin` (per linear metre) |

**`accordMarchesPublics`** (trade agreements): 1 Accord sur le commerce intérieur (AIT), 2 Accord Québec-Ontario (ACCQO), 3 Accord Québec–Nouveau-Brunswick (AQNB), 4 Accord Québec-New York (AQNY), 6 Accord sur les marchés publics de l’OMC (AMP-OMC), 8 Accord Canada–Union européenne (AECG / CETA), 9 Accord de libre-échange canadien (ALEC / CFTA).

**`territoireVise`**: 1 Ouvert à tous, sans limites territoriales; 3 Restreint aux territoires prévus dans les accords applicables.

**`stveOption`** (electronic submission): 1 Oui, via SEAO, avec un document; 2 Oui, via SEAO, avec deux documents; 3 Non.

**`typeAnnulation`**: 1 Aucune soumission reçue (no bid received), 2 Aucune soumission retenue (no bid retained), 3 and 9 Projet annulé (project cancelled).

**Documents**: `typeDocument` 1 Devis (specifications), 2 Plan, 4 Bordereau numérique (digital bid form). `contenu` 1 Document principal / 2 Document de support for documents, 1 Amendement / 2 Questions/Réponses for addenda. `langue` 1 Français. `dimension` 1 8½×11, 2 8½×14, 3 11×17, 7/8/10 mixed sizes, 14 Autre.

**Conditions** (`conditionSections[].id`): 1 Conditions d’admissibilité, 2 Autres conditions. Condition ids seen: 1 (no participation in preparing the contract), 2 (right to reject bidders with poor past performance), 3 (place of business in Québec), 4 (place of business in Québec or a territory covered by the agreements), 13 and 14 (Revenu Québec attestation), 15 Autres conditions, 16 Conditions de conformité, 17 Sommaire des critères de sélection, 18 Conditions de conformité et autres conditions.

**`conforme`** (label): 1 Oui, 2 Non.

**`sousTypeId`** (bidder): 1 company with a NEQ, 2 company without NEQ (foreign), 0 not set.

**`langueCorrespondanceId`**: 1 French, 2 English.

**`delaiLimiteReceptionOffres`**: `1` "Au plus tard" (no later than), `2` "Avant" (before).

### Joins and relationships

- **Open data → this file**: the open-data row's `tender.documents[].url` ends with `ItemId=<uuid>`. That UUID is this file's `uuid`. The open-data `ocid` is `ocds-ec9k95-<id>`, so `ocid` and `id` link the two files too (checked on all 94 rows).
- **Parent notice**: `consulter.avisResumeInformation.avisParentUUID` (and `numeroAvisParent` = `"<numero> / <id>"`) points from a contract notice to the call for tenders or grouped purchase it comes from.
- **Grouped purchases**: `conclusion_contrat.avisResumeResultatsSaisieAutreOrganisation[]` lists the contracts concluded by the participating organisations, with the related notice number (`numeroReference`).
- **Suppliers across notices**: in `resultats_ouverture`, `soumissionnaire.organisationId` and `numeroEntrepriseQuebec` (NEQ) identify a supplier across notices. `soumissionnaire.uuid` does not: it is a per-notice record. In `conclusion_contrat` use `neq`.
- **Contract end**: `information_finale.finContrats[].contratUUID` matches the contract UUID; `soumissionnaireNom` repeats the notice number and the supplier.

### Data quality notes

- Amounts are stored twice (number and formatted label text). The text form has 6 decimals and a `$`; parse the numeric field instead.
- `resultats_ouverture.avisUUID` is the all-zero UUID on 2 notices whose results block exists but is empty.
- `contrats[].neq` is null for 22 of 202 bidders (foreign companies or old records).
- Bid amounts of `0.0` in lot results mean the bidder did not price that lot.
- `dateCreationUtc` / `dateAjoutUtc` = `1900-01-01` for records migrated from the old SEAO.
- `information_finale.finContrats[].montantTotal = 0` on 5 contracts (ended without payment, or not reported).
- Personal data: contact names, phone numbers and emails of buyer and supplier staff are in `consulter.avisResumeInformationDO`, `avisOrganismesMandants`, `conclusion_contrat` and `resultats_ouverture`. Keep that in mind before sharing the file.
- `descriptionHtml` and condition `texte` are raw HTML copied from Word (inline styles). Strip tags before text analysis.
