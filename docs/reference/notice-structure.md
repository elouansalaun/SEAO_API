# Notice structure (detail sections)

This page describes the detail of one SEAO notice (*avis*) as the live API
returns it. The same sections appear, as JSON text columns, in every file
that holds notice details:

| File | Written by | Sections present |
|---|---|---|
| `open_tender*.parquet` | `save_open_tenders` | `identite`, `consulter`, `historique`; result tabs are almost always empty, since results only exist after closing |
| `<uuid>*.parquet` | `save_avis` | every section SEAO shows for that notice |
| `filtered_avis*.parquet` | `save_filtered_avis` | every section SEAO shows for each notice |

The dict returned by `SEAOAvisClient().get_avis_full(uuid)` has the same
sections as keys.

SEAO does not document this API. Attribute names come from the website's
code, and meanings come from the names, the values and SEAO's web pages.
**(inferred)** marks meanings that could not be checked against the data.
The structure can change without notice. This page describes the structure
only: how often an attribute is filled depends on the notices you fetch.

## Sections

| Section | Endpoint (`/prod/api/...`) | Present | Content |
|---|---|---|---|
| [`identite`](#identite) | `avis/{uuid}/get-identite` | always | Identity: number, title, type, status, buyer |
| [`consulter`](#consulter) | `avis/{uuid}/consulter` | always | The whole public page: dates, description, buyer, UNSPSC codes, documents, addenda, conditions, tab flags |
| [`historique`](#historique) | `avis/{uuid}/consulter-avis-historique` | always | Corrections made after publication |
| [`conclusion_contrat`](#conclusion_contrat) | `avis/{uuid}/consulter-conclusion-contrat` | when `sectionContratConcluVisible` | Bidders, bids, contracts awarded |
| [`resultats_ouverture`](#resultats_ouverture) | `avis/get-consulter-resultats-ouverture-publies-for-avis/{uuid}` | when `sectionResultatsOuvertureVisible` | Public bid opening: every bid with the bidder's full record |
| [`information_finale`](#information_finale) | `avis/{uuid}/consulter-information-finale-publie-by-avis` | when `sectionInfoFinaleVisible` | End of contract: amount actually paid |
| [`depenses_supplementaires`](#depenses_supplementaires) | `avis/{uuid}/depenses-supplementaires` | when `sectionDepenseSuppVisible` | Extra spending beyond the contract amount |

A result tab is fetched exactly when its flag in `consulter` is true; when
the flag is false, the column is null.

```python
import seao_api as seao

row = seao.decode_json(seao.fetch_avis(uuid)).iloc[0]
row["consulter"]["avisResumeInformation"]["datePublicationUtc"]
[c["nomOrganisation"] for c in (row.get("conclusion_contrat") or {}).get("contrats") or []]
```

## Conventions

SEAO's API returns the objects its web page uses, so the JSON has a few
recurring shapes. The tables below simplify them:

- **Path**: keys joined with `.`; `[]` means "each element of the list".
  Paths are relative to the section.
- **label**: a *label object*,
  `{"id": 3, "descriptionFr": "...", "descriptionEn": "...", "descriptionLongueFr": null, "descriptionLongueEn": null}`.
  Values are written `id = French / English`. The `descriptionLongue*` keys
  are always null. SEAO also uses this shape with `id = 0` to carry
  **formatted text**: addresses (`0 = 275, rue Notre-Dame Est ... Montréal QC CAN H2Y1C6`),
  amounts (`0 = 400308.810000 $`) and dates as displayed
  (`0 = 2024-10-10 Avant 13:30 Heure légale du Québec`).
- **†** marks a *wrapped value*: a form field
  `{"value": ..., "hasValue": ..., "hasErrors": ..., "disabled": ..., "required": ..., ...}`.
  Only `value` carries data; the tables give the type of `value`. In code,
  read `field["value"]`. Wrapped values are common in the result tabs.
- **`isValid`** appears in almost every object and is always `null` or
  `false`: a form-validation flag of the website, left out of the tables.
- **All-zero UUID** `00000000-0000-0000-0000-000000000000` means "not set".
  Some nested objects are **placeholders**: all-zero UUID, every other field
  null, 0 or false.
- **Dates** are ISO 8601 strings. Keys ending in `Utc` are UTC. A date at
  04:00 or 05:00 UTC is midnight in Québec. `1900-01-01` and `0001-01-01`
  mean "unknown" (records migrated from the old SEAO platform).
- **Rarely filled** attributes are grouped at the end of each table, in one
  row, with their meaning.

---

## identite

Compact identity of the notice. The identity columns of the Parquet files
(`id`, `numero`, `titre`, `typeAvisId`, `statutAvisId`, `nomOrganisation`,
`isArchive`, `isContrat`, `type_avis`, `statut`) are copied from it.

| Attribute | Type | Meaning |
|---|---|---|
| `id` | integer | Internal SEAO notice id. The open-data `ocid` is `ocds-ec9k95-<id>`. Old-platform ids are below 2,000,000; current-platform ids start at 20,000,000 |
| `numero` | string | Notice number given by the buyer (`23-19882`, `STM-6042-12-17-47`). **Not unique**: a contract notice often reuses the number of its call for tenders |
| `titre` | string | Title |
| `typeAvisId` | integer | Notice type ([code list](search-api.md#tpids--notice-type)) |
| `statutAvisId` | integer | Status ([code list](search-api.md#statids--status)) |
| `isContrat` | boolean | True for contract-type notices (section `CONTRAT`) |
| `isArchive` | boolean | Archived notice |
| `statut` | label | Status (id = `statutAvisId`). Source of the `statut` column |
| `type.id` | integer | Notice type id |
| `type.section` | string | `AVIS` (call for tenders or other notice) or `CONTRAT` (contract already awarded) |
| `type.descriptionFr` / `.descriptionEn` | string | Type label. Source of the `type_avis` column |
| `type.actif`, `type.ordreTri`, `type.requiredConfirmation` | boolean / integer | Configuration of the type: still usable for new notices (inferred), display order, confirmation required |
| `type.typeDonneurOuvrageIds` | string | Comma-separated buyer categories allowed to publish this type |
| `type.confirmationDonneurOuvrageIds` | string | Comma-separated buyer categories that must confirm something when publishing this type (inferred) |
| `nomOrganisation` | string | Buyer name |
| *rarely filled* | | `numeroSequentielDeRelance`: sequence number when the notice relaunches an earlier one; `etape`: stage of a two-stage notice; `type.droitOrganisationId`: permission id |

## consulter

The payload of the public detail page: blocks named `avisResume*`, plus
flags that say which tabs exist.

### Tab flags and top-level keys

| Attribute | Type | Meaning |
|---|---|---|
| `sectionContratConcluVisible` | boolean | The "Conclusion de contrat" tab exists → `conclusion_contrat` is fetched |
| `sectionResultatsOuvertureVisible` | boolean | The "Résultats d'ouverture" tab exists → `resultats_ouverture` is fetched |
| `sectionInfoFinaleVisible` | boolean | The "Information finale" tab exists → `information_finale` is fetched |
| `sectionDepenseSuppVisible` | boolean | The "Dépenses supplémentaires" tab exists → `depenses_supplementaires` is fetched |
| `sectionResultatsQualificationVisible` | boolean | "Résultats de qualification" tab (not fetched by the library) |
| `sectionResultatsHomologationVisible` | boolean | "Résultats d'homologation" tab (not fetched) |
| `sectionExecutionSurDemandeVisible` | boolean | "Exécution sur demande" tab (not fetched) |
| `sectionDistributionDocumentsVisible` | boolean | Document distribution tab |
| `sectionHistoriqueAvisVisible` | boolean | The history has entries (matches a non-empty `historique`) |
| `organisationSousTypeId` | integer | Buyer category ([code list](search-api.md#dosoustpid--buyer-category)) |
| `estAvisDeRelance` / `estAvisParentRelance` | boolean | The notice relaunches an earlier one / was relaunched by a later one |
| `afficherAlerteDo` | boolean | UI flag |
| *rarely filled* | | `avisResumeParticipantsRegroupement`: participants of a purchasing group; `sectionListeCommandesPublicVisible`: public order list tab |

### consulter.avisResumeInformation

Main information about the notice.

| Attribute | Type | Meaning |
|---|---|---|
| `uuid`, `id` | string, integer | Notice UUID and internal id |
| `titre` | string | Title |
| `typeAvis` | label | Notice type (id = `typeAvisId`) |
| `natureContrat` | label | Nature of the contract: goods (*Approvisionnement*), technical services, professional services, construction work, ... |
| `datePublicationUtc` | string | Publication date, UTC |
| `dateLimiteReceptionOffresUtc` | string | Closing date and time for bids, UTC. Null for types without a closing date (contracts) |
| `limiteReceptionOffre` | label (id 0) | Closing date **as displayed**, in Québec time: `"2026-12-03 Au plus tard 14:00 Heure légale du Québec"`. "Au plus tard" = no later than, "Avant" = before |
| `dateOuvertureSoumissions` | label (id 0) | Public bid opening date and time as displayed, Québec time |
| `dateLimiteReceptionPlaintesUtc` | string | Deadline for complaints to the buyer, UTC |
| `avisResumeAnnulation` | object | Cancellation, null when not cancelled: `typeAnnulation` (label: 1 no bid received, 2 no bid retained, 3 / 9 project cancelled), `dateAnnulationUtc`, `descriptionAnnulation` (free text), `showIn*Section` (UI flags) |
| `numeroAvisParent` | string | Parent notice, as `"<numero> / <id>"`. Set on contract notices that follow a call for tenders or a grouped purchase |
| `avisParentUUID` | string | UUID of the parent notice: fetch it with `fetch_avis` |
| `regionsLivraison` | list of labels | Delivery regions (same ids as `regIds`) |
| `regionsAdministratives` | list of labels | Administrative regions of the buyer. Rarely filled |
| `contratSurDemande` | boolean | On-demand contract (*à exécution sur demande*: quantities ordered as needed) |
| `dureePrevueSansOptions` / `dureePrevueIncluantOptions` | string | Planned duration without / with options, in months, as text (sometimes free text) |
| `sommaireOptionsRenouvellement` | string | Free-text summary of the renewal options |
| `territoireVise` | label | Territory open to bidders: 1 open to all, 3 restricted to the territories of the applicable agreements |
| `aucunAccordApplicable` | boolean | No intergovernmental trade agreement applies |
| `accordMarchesPublics` | list of labels | Trade agreements that apply (see [code lists](#code-lists)) |
| `stveOption` | label | Electronic bid submission through SEAO (*STVE*): 1 yes with one document, 2 yes with two documents (separate price envelope), 3 no |
| `montantEstimeContrat` | number | Estimated amount of the contract, CAD. Filled for some notices even when `diffuserMontantEstime` is false |
| `diffuserMontantEstime` | boolean | Whether the estimated amount is published |
| `adresseRecuperation` | label (id 0) | Where documents can be picked up / bids delivered |
| `adresseOuverture` | label (id 0) | Address of the public bid opening |
| `avisIntentionPrecedeContratGreAGre` | boolean | Notice of intent published before a mutual-agreement contract |
| `estAvisIntention`, `estDocumentNormatif` | boolean | Notice of intent (type 2); normative document (type 11) |
| `estMondeMunicipal` | boolean | Buyer is a municipal body (municipal rules apply) |
| `estApprovisionnement` | boolean | Nature is goods |
| `estSuspendu` | boolean | Notice suspended after a complaint or an intervention |
| `prevoitAdjudicationParLot` | boolean | Contract awarded by lot |
| `lots[]` | list | Lots, with their bids once results exist. Usually empty. Same fields as [`listeLots[].lot`](#resultats_ouverture) |
| `organisationSousTypeId` | integer | Buyer category |
| `diffuserQuantiteBiens`, `diffuserReserve`, `fourchettePrixEstimeLabelVisibility`, `depotStvePermis`, `estVerificateurOuSCTPiloteSSMP`, `routeRedirectionAnnulationAvis` | | Display and workflow flags of the website |
| *rarely filled* | | `precisionNatureContrat`: precision on the nature; `sousTypeFournisseur`: required supplier sub-type; `stveNomAutreSysteme` / `stveAdresseAutreSysteme`: another electronic submission system; `restrictionSupplementaire`: extra territorial restriction; `sommaireOptionsAcquisitionSupplementaire`: additional purchase options; `valeurEstime`: published estimated value; `montantEstimeContratSurDemande(AvecOptions)`: estimated amount of an on-demand contract; `etape`: stage of a two-stage notice; `avisSommaireDecision(s)`: decision summaries (complaints); `avisSuspension`: suspension details; `avisQualificationSuiviDemandePrix`, `delaiPublicationDemandePrix`, `dureePrevueDelaiPublicationDemandePrix`, `datePrevuePublicationDDPUtc`: qualification followed by price requests |

### consulter.avisResumeConditions

| Attribute | Type | Meaning |
|---|---|---|
| `conditionSections[]` | list | Groups of conditions |
| `conditionSections[].id` / `.description` | integer / label | 1 Conditions d'admissibilité (eligibility), 2 Autres conditions, 3 Conditions |
| `conditionSections[].conditions[].id` / `.description` | integer / label | Condition from SEAO's standard list; the label holds its standard text (see [code lists](#code-lists)) |
| `conditionSections[].conditions[].texte` | string (HTML) | The buyer's own text for the condition |
| `conditionSections[].conditions[].typeSaisieConditionId` | integer | How the text is entered: 1, 2 or 3 (inferred: 1 standard text only, 2 / 3 with buyer text) |
| `conditionSections[]...ordreTri` | integer | Display order |
| `estMondeMunicipal` | boolean | Buyer is a municipal body |
| `estDateEffectiveLcomAtteinte` | boolean | Whether the effective date of a legal regime SEAO calls "LCOM" has passed for this notice; it changes which conditions are shown (inferred) |
| *rarely filled* | | `conditions[].avisRelieId`, `docNormatifId`, `docNormatifUUID`: linked notice or normative document |

### consulter.avisResumeCategorieUnspsc

| Attribute | Type | Meaning |
|---|---|---|
| `unspsc` | list of labels | UNSPSC codes: id = 8-digit code, text = `"<code> - <name>"` |
| `categorie` | label | SEAO category: id = `catIds` value, text = `"<code> - <name>"` |

### consulter.avisResumeInformationDO

The buyer (*donneur d'ouvrage*).

| Attribute | Type | Meaning |
|---|---|---|
| `nomOrganisation` | string | Buyer name |
| `adresseDiffusion` | label (id 0) | Buyer's published address |
| `siteWeb` | string | Buyer website |
| `contacts[]` | list of [contacts](#contact) | Buyer contacts for the notice |
| `avisOrganismesMandants` | object | For a grouped or mandated purchase, the organisations the buyer acts for; null otherwise. `organismesMandants[]` holds each one's `organisationNom`, `organisationAdresse` (label), `organisationUUID` †, `utilisateurUUID` †, and `utilisteursOrganismeMandant[]` (*sic*): **every SEAO user account** of that organisation, with names and e-mails. The other keys (`routeSuivante`, `routePrecedente`, `checkBox`, `btn*`, ...) are UI state |

### consulter.avisResumeDescription

| Attribute | Type | Meaning |
|---|---|---|
| `descriptionHtml` | string (HTML) | Full description. Raw HTML pasted from Word (inline styles), sometimes very long |
| `calendrierLivraisonHtml` | string (HTML) | Delivery schedule |
| `dateDerniereRevisionUtc` | string | Last correction of the description |
| `nomFournisseur` | string | Notice of intent: the supplier the buyer intends to contract with |
| `motifsInvoquesHtml` | string (HTML) | Notice of intent: reasons given for the mutual agreement |
| `datePrevueConclusionUtc` | string | Notice of intent: planned contract date |

### consulter.avisResumeDocuments and avisResumeAddenda

Only the **list** of documents is public; downloading them requires an order
on SEAO. The library does not download documents.

| Attribute | Type | Meaning |
|---|---|---|
| `documents[].uuid`, `.avisUUID` | string | Document and notice UUIDs |
| `documents[].titre` | string | Document title |
| `documents[].nomFichierOriginal` | string | Original file name (documents only) |
| `documents[].typeDocument` | label | 1 Devis (specifications), 2 Plan, 4 Bordereau numérique (digital bid form) |
| `documents[].contenu` | label | Documents: 1 Document principal, 2 Document de support. Addenda: 1 Amendement, 2 Questions/Réponses |
| `documents[].langue` | label | Language (1 Français) |
| `documents[].dimension` | label | Paper size (8½×11, 8½×14, 11×17, mixed, other) |
| `documents[].nombrePages` | integer | Number of pages |
| `documents[].datePublicationUtc` | string | Publication date (addenda) |
| `documents[].peutVisualiser`, `.contenuHtml`, `isUserLogged` | | Always false or empty for anonymous calls |
| *rarely filled* | | `adresseInformationDistributionDocuments`: where paper documents are distributed; `lienVersAvis`: link to the notice |

### consulter.avisResumeGarantieSoumission

| Attribute | Type | Meaning |
|---|---|---|
| `aucuneGarantieSoumission` | boolean | No bid security required. Null when not stated |
| `naturesGaranties` | list of labels | Accepted forms of security: 1 Cautionnement (bond), 2 Traite bancaire (bank draft), 3 Chèque visé (certified cheque), 4 Mandat postal (money order) |
| `valeurGarantieHtml` | string (HTML) | Required amount of the security |

### Other consulter blocks

Often empty or placeholders.

| Block | Content |
|---|---|
| `avisResumeInformationSupplementaire.informationSupplementaire` | Free text added by the buyer, often explaining a correction |
| `avisResumeDiffusionResultat.description` | Where results are published |
| `avisResumeDeuxEtapes` | Two-stage process (qualification then tender): `etape`, `autreEtape`, `avisRelie`, `avisRelieUUID`, `etape1StatutAvisId`, `nombreEntreprisesInvitees`, `rencontresPrestataires` |
| `avisResumeModalite` | Terms: `concoursConception` (design contest), `dispositionReglementaire`, `exclusionRegimePaiementTravauxConstruction`, and their answers |
| `avisResumeAutreLie` | Other linked notice: `avisRelie`, `avisRelieUUID`, `dateDerniereRevisionUtc` |
| `avisResumeDispositionLoiReglement` | Legal provision used, mostly for contracts awarded without a public call: `article`, `articleSection`, `motif` |
| `avisResumePlaintes.plaintes` | Complaints filed |
| `avisSommaireDecisions` | Decision summaries |
| `avisResumeDeclarationCommande.documents` | Order declaration documents |

## historique

Stored as `{"value": [...]}`: one entry per field corrected after
publication. The list is empty for a notice that was never corrected.
Corrections mostly concern result tabs (bid and contract amounts, dates,
conformity), so open tenders rarely have entries.

| Attribute | Type | Meaning |
|---|---|---|
| `value[].champLibelleCle` | string | Key of the corrected field: `MontantSoumis`, `MontantContrat`, `MontantTotal`, `DateConclusionContratUtc`, `Conforme`, `InformationSupplementaire`, ... |
| `value[].ancienneValeurFr` / `.ancienneValeurEn` | string | Old value, formatted (`993 171,56 $`, `Oui` / `Yes`, dates as `YYYY-MM-DD`) |
| `value[].nouvelleValeurFr` / `.nouvelleValeurEn` | string | New value, formatted |
| `value[].dateModification` | string | Date of the correction, UTC |
| `value[].blocConcerne` | string | Tab corrected: `ResultatOuverture`, `ConclusionContrat`, `FinContrat` |
| `value[].champContextuelFr` / `.champContextuelEn` | string | Context, e.g. `Soumissionnaire: <name>` / `Tenderer: <name>` |
| `value[].descriptionFr` / `.descriptionEn`, `.modifiePar` | string | Always empty (who made the change is not public) |

## conclusion_contrat

The "Conclusion de contrat" tab: bidders, their bid, and the contract(s)
awarded.

The bidders are in **one of two places**:

- `contrats[]` for notices **without lots**. Despite the name, there is one
  entry **per bidder**, not per contract. `contractant = true` marks the
  winner(s), and only winners have `contratMontant`, `montantContrat`,
  `dateConclusionContratUtc` and `datePublicationContrat`.
- `lots[].soumissionnaires[]` for notices **awarded by lot**, with the same
  fields, one entry per bidder and lot.

Every amount appears twice: as a number (`montantSoumission`,
`contratMontant`) and as a label holding formatted text (`montantSoumis`,
`montantContrat`: `"0 = 400308.810000 $"`). **Use the numbers.**

| Attribute | Type | Meaning |
|---|---|---|
| `avisUUID` | string | Notice UUID |
| `contrats[]` | list | One entry per bidder (notices without lots). Null for notices awarded by lot |
| `contrats[].nomOrganisation` | string | Bidder name |
| `contrats[].neq` | string | Québec enterprise number (10 digits). Null for bidders without one (foreign companies, old records) |
| `contrats[].adresseOrganisation` | label (id 0) | Bidder address, one line |
| `contrats[].contact` | [contact](#contact) | Bidder contact |
| `contrats[].contractant` | boolean | **This bidder got the contract** |
| `contrats[].conforme` | label | Bid compliant: 1 Oui, 2 Non. Null when the buyer did not say |
| `contrats[].montantSoumission` | number | Bid amount (CAD unless a unit says otherwise) |
| `contrats[].contratMontant` | number | Contract amount (winners only) |
| `contrats[].montantSoumis` / `.montantContrat` / `.montantContratAvecOptions` | label (id 0) | The same amounts as formatted text; amount including options |
| `contrats[].dateConclusionContratUtc` | string | Date the contract was concluded (winners only) |
| `contrats[].datePublicationContrat` | string | Publication date of the contract (winners only) |
| `contrats[].fournisseurBordereauValide` † | boolean | Supplier's digital bid form validated |
| `lots[]` | list | Results by lot (empty list otherwise): `nomLot`, `soumissionnaires[]` (same fields as `contrats[]`), `datePublicationResultatsOuverture`, `dateConclusionContratUtc`, `datePublicationUtc`, `statutId`, `pretPourPublication` |
| `lotsSansSoumissions[]` | list | Lots that received no bid: `uuid`, `description` † |
| `datePublicationResultatsOuverture` | string | Publication date of the opening results |
| `dateConclusionContratUtc` | string | Date the contract was concluded |
| `datePublicationUtc` | string | Publication date of the contract conclusion |
| `dateDerniereRevisionUtc` | string | Last correction of the tab |
| `montantEstimeDepense` / `montantEstimeContratAvecOptions` | label (id 0) | Estimated expense; estimated amount including options |
| `conclusionContratApresPublication` † | boolean | True for calls for tenders (contract concluded after the notice), false for contract notices |
| `estFournisseur` | boolean | True for contract notices, false for calls for tenders (inferred: whether the tab lists "suppliers" or "bidders") |
| `estUnAvisAnnule` | boolean | The notice is cancelled |
| `estDiffusionResultatsAilleurs` | boolean | Results published elsewhere than SEAO |
| `informationSupplementaire` | string | Free text added by the buyer |
| `uniteMontantSoumis` | list of labels | Reference list of amount units, identical on every notice; decodes `uniteMontantSoumisId` and the open-data `bids[].valueUnit` (see [code lists](#code-lists)) |
| `avisResumeResultatsSaisieAutreOrganisation[]` | list | Grouped / mandated purchases: the contracts each participating organisation concluded, with `nomOrganisation`, `numero` (internal id of the related contract notice), `numeroReference` (its `numero`), `montantContrat`, `montantTotalOptions` |
| `avisResumeDiffusionResultat`, `avisResumeDispositionLoiReglement` | object | Same blocks as in `consulter` |
| *rarely filled* | | `contrats[].admissible`, `acceptable` (quality evaluation), `franchiPremiereEtape` (passed stage 1), `contratTi` (IT contract details), `numeroSequenceRelance`, `datePublicationRelanceUtc`; `lotsAnnules`: cancelled lots; `soumissionnaires`; `medianePrixDuMarcheProposee`: proposed market median price; `descriptionObjetContratHtml`; `avisResumeRapportVerificateur`: auditor report |

## resultats_ouverture

The "Résultats d'ouverture" tab: the result of the public bid opening, with
every bid received and the bidder's full record (address, contact, NEQ).

- `soumissions[]` for notices **without lots**;
- `listeLots[].lot.soumissions[]` for notices **with lots** (same fields).

The bidder records are much more detailed than in `conclusion_contrat`, and
include **personal contact data** of the bidders' staff.

| Attribute | Type | Meaning |
|---|---|---|
| `avisUUID` | string | Notice UUID. All-zero when the block exists but is empty |
| `titreAvis` | string | Notice title |
| `dateFermetureAvis` | string | Closing date of the notice |
| `datePublicationResultatsOuverture` | string | Publication date of the results |
| `dateDerniereRevisionUtc` | string | Last correction of the results |
| `fuseauHoraireLimiteReceptionOffres` | string | Time zone of the closing time (`EST`) |
| `delaiLimiteReceptionOffres` | string | Wording of the closing time: `1` "Au plus tard" (no later than), `2` "Avant" (before) |
| `soumissions[]` | list of [bids](#bid) | Bids received (notices without lots). Empty when the notice has lots |
| `listeLots[]` | list | Bids by lot: `lot` (see below) plus `display*Column` UI flags |
| `listeLots[].lot.description` † | string | Lot name |
| `listeLots[].lot.soumissions[]` | list of [bids](#bid) | Bids on the lot |
| `listeLots[].lot.dateLimiteReceptionDesOffres` | string | Closing date for the lot |
| `listeLots[].lot.dateConclusionContratUtc` † / `.datePrevueFinContratUtc` † / `.datePublicationUtc` | string | Contract date, planned end, publication of the lot results |
| `listeLots[].lot.statutId` / `.statutLot` | integer / label | Lot status (1 = active) |
| `organisme` | object | Buyer: `uuid`, `nom` (other fields are not filled) |
| `adresseOuvertureSoumissionAvis` | [address](#address) | Address of the public opening |
| `contacts[]` | list of [contacts](#contact) | Buyer contacts |
| `informationSupplementaire` | string | Free-text note on the results (e.g. how prices were corrected) |
| `nomFichierOriginalCaptationVideo` / `statutFichierCaptationVideo` | string / integer | Video recording of the opening: file name; status (0 none, 3 available) |
| `franchiPremiereEtape` | boolean | Two-stage flag |
| *rarely filled* | | `estUnAvisAnnule`, `montantEstimeContrat`, `lotsAnnules` |

## information_finale

The "Information finale" tab: published when a contract ends, with the total
amount actually paid.

| Attribute | Type | Meaning |
|---|---|---|
| `uuid`, `avisUUID` | string | Final-information record and notice UUIDs |
| `finContrats[]` | list | One entry per contract of the notice |
| `finContrats[].contratUUID` | string | Contract UUID (same as `contrat.uuid`) |
| `finContrats[].montantTotal` † | number | **Total amount actually paid**, CAD. Compare with `contrat.montantContrat`. 0 can mean a contract ended without payment, or not reported |
| `finContrats[].dateFinContratUtc` † | string | Actual end date |
| `finContrats[].nbOptionRenouvellement` † / `.nbOptionAcquisition` † | integer | Renewal and additional-purchase options used |
| `finContrats[].litige` † | boolean | A dispute exists on the contract |
| `finContrats[].datePublicationUtc` | string | Publication date of the final information |
| `finContrats[].soumissionnaireNom` | string | `"<numero> - <supplier name>"` |
| `finContrats[].contrat` | object | The contract as concluded: `numeroContrat` †, `montantContrat` †, `dateConclusionContratUtc` †, `datePrevueFinContratUtc` †, `datePublicationUtc`, `contratRendementInsatisfaisant` (notice of unsatisfactory performance; a placeholder when none) |
| `informationSupplementaire` | string | Free-text note (e.g. contract terminated early). Empty string when none |
| `dateDerniereRevisionUtc` | string | Last correction |
| *rarely filled* | | `finContrats[].montantTotalLitige`: amount in dispute; `receptionInfrastructure`: infrastructure acceptance details |

## depenses_supplementaires

The "Dépenses supplémentaires" tab (extra spending beyond the contract
amount). Few notices show it, and its structure has not been documented yet.
Inspect it with `SEAOAvisClient().get_depenses_supplementaires(uuid)` (or
`as_list=True` for the list variant). In the open data, extra spending
appears as `contracts[].amendments` (current platform) or
`contracts[].implementation.transactions` (old platform).

---

## Common objects

### Bid

An element of `resultats_ouverture.soumissions[]` or
`listeLots[].lot.soumissions[]`.

| Attribute | Type | Meaning |
|---|---|---|
| `uuid` | string | Bid record UUID |
| `soumissionnaire` | [bidder](#bidder) | The bidder |
| `adresseSoumissionnaire` | label (id 0) | Bidder address, one line |
| `montantSoumis` † | number | Bid amount (CAD when the unit is 1). 0 in lot results = this lot was not priced by the bidder |
| `uniteMontantSoumisId` † | integer | Unit of the amount (see [code lists](#code-lists)) |
| `contractant` † | boolean | Winning bid, once the contract is concluded; null before |
| `conforme` †, `admissible` † | integer | Bid compliant / eligible (1 = yes). Often null |
| `arqId` † | integer | Status of the bidder's Revenu Québec attestation (*ARQ*) (inferred; labels unknown) |
| `lotId` † | integer | Lot id (lot results) |
| `fournisseurId` | integer | Internal id of the bidder record |
| `dateCreationUtc` | string | Creation date of the record (`1900-01-01` = unknown) |
| `natureContratId` | integer | Nature of the contract (1 = goods) |
| `franchiPremiereEtape` † | boolean | Bid passed the first stage of a two-stage process |
| `estMondeMunicipal`, `estDDPMunicipal`, `estDateEffectiveLcomAtteinte` | boolean | Municipal body; municipal price request; LCOM regime (inferred) |
| `contrat`, `lot`, `soumissionNonRetenue` | object | Usually placeholders: contract created from the bid; the lot; rejection-letter workflow (`raison`, `dateTransmissionUtc`, ...) |
| `organisationSousTypeId`, `typeAvisId`, `pretPourPublication` †, `montantSoumisEstEditable`, `rangObtenuQualiteSeulementVisible`, `fournisseurBordereauValide` † | | Workflow and display flags; ids are 0 in placeholders |
| *rarely filled* | | `acceptable` (quality evaluation), `rangObtenu` (rank, quality-only awards), `negociationAEuLieu`, `dateEnvoiAvisEcritUtc`, `dateAdjudicationUtc`, `estAdmissibleContractant`, `aSoumissionne` |

### Bidder

`soumissionnaire` in a [bid](#bid).

| Attribute | Type | Meaning |
|---|---|---|
| `uuid` | string | Bidder record UUID **for this notice** (not stable across notices) |
| `organisationId` | integer | Internal SEAO id of the supplier organisation. **Stable across notices** |
| `organisationUUID` | string | Supplier organisation UUID. Filled in lot results, all-zero in `soumissions[]` |
| `nomOrganisation` | string | Organisation name |
| `numeroEntrepriseQuebec` | string | NEQ (10 digits). Empty for foreign companies |
| `sousTypeId` | integer | 1 company with a NEQ (Québec-registered), 2 company without NEQ (foreign), 0 not set |
| `siteWeb` | string | Website |
| `adresse` | [address](#address) | Structured address |
| `contact` | [contact](#contact) | Contact person |
| `dateAjoutUtc` | string | Date the supplier was added to the notice (`1900-01-01` = unknown) |
| `actif` | boolean | Record active in SEAO |
| `juridiquementForme` | boolean | Legal-form flag (inferred) |
| `confirmerInformationFournisseur` †, `copie` †, `isContactFormHidden`, `fournisseurFrequentOrganisationUUID`, `nomEtNeqEntreprise` | | Workflow flags; "frequent supplier" link of the buyer (inferred); display string (empty) |

### Address

| Attribute | Type | Meaning |
|---|---|---|
| `adresseLigne1` / `adresseLigne2` | string | Street address; suite or floor |
| `positionGeographiqueCode` | string | `CAN`, `USA` or `OTHER`: which of the fields below is used |
| `villeId` | integer | SEAO city id, for Québec cities (420 = Montréal, ...). Null elsewhere |
| `ville` | string | City name, when `villeId` is null (outside Québec) |
| `provinceCanadienneCode` | string | Province code (`QC`, `ON`, ...), in Canada |
| `etatAmericainCode` | string | US state code, in the US |
| `paysCode` | string | Country code (`CAN`, `USA`, `FR`, `GB`, ...) |
| `codePostal` | string | Postal code, without space |
| `adressePrincipale` / `adresseAcheteur` | boolean | Main address / purchasing (billing) address (inferred) |
| `uuid`, `organisationUUID`, `actif`, `adresseLivraisonOptionAchatRapide`, `listeOptionAchatRapide` | | Record ids and SEAO document-ordering options |

### Contact

| Attribute | Type | Meaning |
|---|---|---|
| `prenom` / `nom` | string | First and last name. Generic mailboxes use role words (`Approvisionnement`, `Mandataire`, `Appro`) |
| `fonction` | string | Job title |
| `telephone` / `telephoneExtension` / `cellulaire` | string | Phone (usually 10 digits, no separators), extension (`""` when none), mobile |
| `courriel` | string | E-mail address |
| `langueCorrespondanceId` | integer | 1 French, 2 English |
| `uuid`, `organisationUUID`, `actif`, `salutation` | | Record ids, active flag, courtesy title (rarely filled) |

---

## Code lists

Values that appear inside the sections. The search code lists (statuses,
notice types, regions, categories, buyer categories) are in the
[search API reference](search-api.md#field-dictionaries).

**Amount units** (`uniteMontantSoumis`, `uniteMontantSoumisId`, open-data `bids[].valueUnit`):

| id | Unit | id | Unit | id | Unit |
|---|---|---|---|---|---|
| 1 | `$` | 6 | `$US` | 11 | `$/m³` |
| 2 | `$/AN` (per year) | 7 | `%` | 12 | `$/m²` |
| 3 | `$/KM` | 8 | `$/TM` (per metric ton) | 13 | `$/lb` |
| 4 | `$/L` | 9 | `$/h` | 14 | `$/kg` |
| 5 | `$CH` (each) | 10 | `points` | 300000 | `$/m lin` (per linear metre) |

**Trade agreements** (`accordMarchesPublics`): 1 Accord sur le commerce
intérieur (AIT), 2 Accord Québec-Ontario (ACCQO), 3 Accord
Québec–Nouveau-Brunswick (AQNB), 4 Accord Québec-New York (AQNY), 6 Accord
sur les marchés publics de l'OMC (AMP-OMC), 8 Accord Canada–Union européenne
(AECG / CETA), 9 Accord de libre-échange canadien (ALEC / CFTA). Other ids
may appear.

**Standard conditions** (`conditionSections[].conditions[].id`), as seen:
1 no participation in preparing the contract; 2 right to reject bidders with
poor past performance; 3 place of business in Québec; 4 place of business in
Québec or in a territory covered by the agreements; 13 and 14 Revenu Québec
attestation; 15 Autres conditions; 16 and 21 Conditions de conformité;
17 Sommaire des critères de sélection; 18 Conditions de conformité et autres
conditions. The label of each condition holds its full standard text.

**Other labels:** `stveOption` 1 / 2 / 3 (see above); `territoireVise` 1 open
to all, 3 restricted to the agreements' territories; `typeAnnulation` 1 no
bid received, 2 no bid retained, 3 and 9 project cancelled; `conforme`
(label) 1 Oui, 2 Non; `sousTypeId` 1 with NEQ, 2 without NEQ, 0 not set;
`langueCorrespondanceId` 1 French, 2 English; `delaiLimiteReceptionOffres`
1 "Au plus tard", 2 "Avant".

## Joins and relationships

- **Open data → notice**: the open-data row's `tender.documents[].url` ends
  with `ItemId=<uuid>`, the notice `uuid`. The open-data `ocid` is
  `ocds-ec9k95-<id>`, so `ocid` and `id` link the two too.
- **Parent notice**: `consulter.avisResumeInformation.avisParentUUID` (and
  `numeroAvisParent` = `"<numero> / <id>"`) points from a contract notice to
  the call for tenders or grouped purchase it comes from.
- **Grouped purchases**:
  `conclusion_contrat.avisResumeResultatsSaisieAutreOrganisation[]` lists the
  contracts concluded by participating organisations, with the related notice
  number (`numeroReference`).
- **Suppliers across notices**: in `resultats_ouverture`, the bidder's
  `organisationId` and `numeroEntrepriseQuebec` (NEQ) identify a supplier
  across notices; its `uuid` does not. In `conclusion_contrat`, use `neq`.
- **Contract end**: `information_finale.finContrats[].contratUUID` matches
  the contract UUID; `soumissionnaireNom` repeats the notice number and the
  supplier.

## Data quality and privacy notes

- Amounts are stored twice (number and formatted text with 6 decimals and
  `$`): parse the numeric field.
- Two closing dates exist: `dateFermetureUtc` in search rows and
  `consulter.avisResumeInformation.dateLimiteReceptionOffresUtc` can differ by
  a minute. The displayed `limiteReceptionOffre` text gives the official
  wording.
- `descriptionHtml` and condition `texte` are raw HTML pasted from Word:
  strip tags before text analysis.
- `1900-01-01` / `0001-01-01` dates are placeholders for records migrated
  from the old platform.
- **Personal data**: names, phone numbers and e-mails of buyer and bidder
  staff are in `consulter.avisResumeInformationDO` (including every user
  account of mandating organisations), `conclusion_contrat` and
  `resultats_ouverture`. Read the [legal notice](../legal.md#5-personal-information)
  before sharing these files.
