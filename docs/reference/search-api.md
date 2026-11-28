# SEAO search API

`seao_api.SEAOSearchClient` (module `seao_api.clients.search`) calls the endpoint that SEAO's advanced search page uses. `seao_api.SEAOFieldsClient` (module `seao_api.clients.fields`) fetches the id → label dictionaries for every search field.

SEAO does not document this API. It was found by reading the site's JavaScript (`assets/index-*.js`, `assets/RechercheAvancee-*.js`, `assets/ResultatsRecherche-*.js`), so it can change without notice. The behaviour below was checked against the production API on 2026-11-27; hit counts quoted as examples are from that day and will differ when you try them.

## Endpoint

```
GET https://api.seao.gouv.qc.ca/prod/api/recherche?<query-string>
```

- No login, token or cookie is needed. The client identifies itself with `User-Agent: seao-api/<version>`; it does not imitate a browser.
- Every response is wrapped as `{"apiData": ..., "messages": ..., "redirectTo": ...}`. The client returns `apiData`.
- The website refuses query strings longer than **2,048 characters** (`MAX_QUERYSTRING_LENGTH`). The API itself returns HTTP 500 when `flTxtAnyWrds` holds more than about 130 terms, which is why `search_chunked` splits long keyword lists into batches of 100.

## Query parameters

The site builds the query string from the object below (`ag` in the bundle). Empty strings, `false`, `null` and empty lists are left out. Lists are joined with commas.

| Parameter | Type | Meaning | Values |
|---|---|---|---|
| `flTxtAllWrds` | text | All of these words | [keyword syntax](#keyword-syntax) |
| `flTxtAnyWrds` | text | Any of these words | same |
| `flTxtNoWrds` | text | None of these words | same |
| `searchDoc` | bool | Also search inside the tender documents | `true`. [Works without login](#full-text-search-in-documents) |
| `statIds` | int list | Notice status | [statIds](#statids--status) |
| `tpIds` | int list | Notice or contract type | [tpIds](#tpids--notice-type) |
| `regIds` | int list | Delivery region | [regIds](#regids--region) |
| `catIds` | int list | SEAO category | [catIds](#catids--category) |
| `unIds` | int list | UNSPSC code | [unIds](#unids--unspsc-code) |
| `doSousTpId` | int | Buyer category | [doSousTpId](#dosoustpid--buyer-category) |
| `doAffilieSanteQuebec` | bool | Buyers affiliated with Santé Québec | cannot be combined with `doSousTpId` |
| `doAutresOrganismesRsss` | bool | Other health-network (RSSS) bodies | cannot be combined with `doSousTpId` |
| `flTxtAllWrdsDo` | text | Buyer name contains | e.g. `Hydro-Québec` |
| `exactDo` | bool | Use the buyers listed in `selDoIds` | `true` |
| `selDoIds` | uuid list | Chosen buyers | [selDoIds](#seldoids--selcontids--buyers-and-contractors) |
| `doId` | int | One buyer by internal id | not set by the search page |
| `flTxtAllWrdsCntrct` | text | Contractor name contains | |
| `flTxtAllWrdsNeqCntrct` | text | Contractor NEQ (Québec enterprise number) | |
| `exactCont` | bool | Use the contractors listed in `selContIds` | `true` |
| `selContIds` | uuid list | Chosen contractors | [selContIds](#seldoids--selcontids--buyers-and-contractors) |
| `dtePubFrm` / `dtePubTo` | date | Publication date | [dates](#dates) |
| `dteFermFrm` / `dteFermTo` | date | Closing date | |
| `dteCcFrm` / `dteCcTo` | date | Contract award date | |
| `dteFcFrm` / `dteFcTo` | date | Contract end date | |
| `dtePubCcFrm` / `dtePubCcTo` | date | Publication of the awarded contract | not on the search page |
| `isArchive` | bool | Include archived notices | |

The search page shows only one date range at a time. The API accepts several together.

### Keyword syntax

Checked with `statIds=6`:

| Query | Hits | What it shows |
|---|---|---|
| `"services informatiques"` | 4 | Quotes match the exact phrase |
| `services informatiques` | 22 | Without quotes, each word is matched on its own |
| `"pompe"` / `"pompes"` | 6 / 13 | The search does not reduce words to a common root, so singular and plural give different results |
| `pomp*` | 48 | `*` matches any ending. Use it to cover word variants |
| `"72017"` | 1 | Notice numbers can be searched |

`SEAOSearchClient._format_words` puts quotes around every term, so a term with several words becomes an exact phrase. Two exceptions: a term that already has quotes is left as is, and a term containing `*` is sent without quotes, because the API ignores the wildcard inside quotes (`"pomp*"` gives 0 hits, `pomp*` gives 48).

The search covers more than the title: only 7 of the 13 notices found for `"pompes"` have the word in their title. Filtering titles on your side is therefore not equivalent to the server search.

### Full-text search in documents

`searchDoc=true` extends the keyword search to the text of the tender documents. On the website this option is hidden unless the user has a supplier subscription. The API applies it without login:

| Query (`statIds=6`) | Without `searchDoc` | With `searchDoc=true` |
|---|---|---|
| `"SIEM"` | 0 | 18 |
| `"cybersécurité"` | 8 | 115 |
| `"pompe"` | 6 | 600 |
| `"zzqxwv"` (no such word) | 0 | 0 |
| no keyword | 1,641 | 1,641 |

Because SEAO hides this option on its own site for users without a subscription, it could stop working at any time.

### Dates

`YYYY-MM-DD` and full ISO 8601 timestamps both work:

- `dtePubFrm=2026-11-27&dtePubTo=2026-11-27`: 45 notices, the whole day.
- `dtePubFrm=2026-11-27T12:00:00Z`: 44 notices, all published after 12:00 UTC.

A timestamp can therefore be used to fetch only the notices published since the last run.

## Field dictionaries

`SEAOFieldsClient` fetches each list below from the API. All of them are anonymous. Labels are in French by default; pass `SEAOFieldsClient(lang="en")` for English.

```python
from seao_api import SEAOFieldsClient

with SEAOFieldsClient() as f:
    f.all()                      # all fixed lists, keyed by parameter name
    f.unspsc([21])               # UNSPSC codes of category G8
    f.find_buyers("hydro")       # {uuid: name}
    f.open_tender_criteria()     # SEAO's own "open tender" filter
```

| Parameter | Method | Endpoint (`/prod/api/...`) |
|---|---|---|
| `statIds` | `statuses()` | `parameter/avis-statut-recherche` |
| `tpIds` | `notice_types()`, `notice_type_sections()` | `parameter/types-avis-et-contrat/fr` |
| `regIds` | `regions()` | `parameter/get-regions-avis?fetchAll=true` |
| `catIds` | `categories()`, `categories_by_nature()` | `parameter/nature-contrat-fusionnee-with-categories?fetchAll=true` |
| `unIds` | `unspsc(cat_ids)`, `unspsc_tree(cat_ids)` | `Parameter/unspsc-list-by-categories/{catIds}` |
| `doSousTpId` | `buyer_subtypes()` | `Parameter/get-sous-types-organisation-donneur-ouvrage` |
| date parameters | `date_types()` | `parameter/get-types-recherche-date-avis` |
| `selDoIds` | `find_buyers(text)` | `recherche/get-donneurs-ouvrage/{text}` |
| `selContIds` | `find_contractors(text)`, `find_contractors_by_neq(neq)` | `recherche/get-contractants/{text}`, `recherche/get-contractants-neq/{neq}` |
| `statutAvisId` (results only) | `all_statuses()` | `Parameter/get-avis-statut` |
| `organisationSousTypeId` (results only) | `buyer_types()` | `Parameter/types-donneur-ouvrage` |
| `raisonSuspensionId` (results only) | `suspension_reasons()` | `parameter/get-raisons-suspension` |

The tables below are a copy taken on 2026-11-27. Use the client when you need the current values.

### statIds — status

| id | Français | English |
|---|---|---|
| 6 | Publié | Published |
| 7 | Annulé | Cancelled |
| 8 | En attente des résultats d’ouverture | Waiting for opening results |
| 9 | En attente de conclusion du contrat | Waiting for contract awarding |
| 10 | Contrat conclu | Contract awarded |
| 11 | Liste disponible | List available |
| 12 | Terminé | Finished |

`statutAvisId` in results uses the same ids. It also has internal statuses that never appear in public results: 1 Brouillon, 2 En attente d'approbation pour publication, 3 En attente de publication, 5 En publication différée.

### tpIds — notice type

Section `AVIS` is a call for bids or a notice. Section `CONTRAT` is a contract that has already been awarded. "Open" marks the types in SEAO's own open-tender filter.

| id | Section | Français | English | Open |
|---|---|---|---|---|
| 2 | AVIS | Avis d’intention | Notice of Intent | ✓ |
| 3 | AVIS | Avis d’appel d’offres | Call for Tenders | ✓ |
| 13 | AVIS | Avis d’appel d’offres sur invitation | Invitation to Tender | |
| 5 | AVIS | Avis de qualification | Request for Qualification | ✓ |
| 6 | AVIS | Avis d’homologation de produits (Approvisionnements) | Request for Certification of Goods | ✓ |
| 7 | AVIS | Avis d’appel d’intérêt | Request for Interest | ✓ |
| 8 | CONTRAT | Contrat de gré à gré | Contract by mutual agreement | ✓ |
| 9 | CONTRAT | Contrat à la suite d'un appel d’offres sur invitation | Contract following an Invitation to Tender | |
| 10 | CONTRAT | Contrat à la suite d'un achat mandaté ou d'un regroupement d’organismes | Contract for mandated purchases or for a grouping of organizations | ✓ |
| 11 | AVIS | Documents normatifs | Normative documents | |
| 14 | AVIS | Avis de qualification d’entrepreneurs (infrastructures de transport) | Notice of contractor qualification (transport infrastructure) | ✓ |
| 15 | CONTRAT | Contrat relatif aux infrastructures de transport | Contract related to transport infrastructure | ✓ |
| 16 | CONTRAT | Contrat conclu - Appel d’offres public non publié au SEAO | Contract concluded - Call for tenders not published on SEAO | |
| 17 | AVIS | Avis d’appel d’offres régionalisé | Regionalized public call for tenders | ✓ |
| 18 | AVIS | Avis d’appel d’offres réservé aux petites entreprises du Québec et à celles d’ailleurs au Canada | Public call for tenders reserved for small enterprises in Québec and elsewhere in Canada | ✓ |
| 19 | AVIS | Avis de demande de prix auprès des entreprises qualifiées | Notice of request for prices from qualified companies | ✓ |

`Parameter/types-avis` also lists 1 Avis d’attribution, 4 Demande d’information and 12 Avis d’accréditation. These three types are no longer offered in the search.

### regIds — region

| id | Région | id | Région |
|---|---|---|---|
| 1 | Bas-Saint-Laurent | 10 | Nord-du-Québec |
| 2 | Saguenay–Lac-Saint-Jean | 11 | Gaspésie–Îles-de-la-Madeleine |
| 3 | Capitale-Nationale | 12 | Chaudière-Appalaches |
| 4 | Mauricie | 13 | Laval |
| 5 | Estrie | 14 | Lanaudière |
| 6 | Montréal | 15 | Laurentides |
| 7 | Outaouais | 16 | Montérégie |
| 8 | Abitibi-Témiscamingue | 17 | Centre-du-Québec |
| 9 | Côte-Nord | 18 | Hors Québec (outside Québec) |

When the user clicks "select all", the site leaves out 18 (Hors Québec).

### catIds — category

Categories are SEAO's own list. They are not UNSPSC codes. Each category belongs to a nature of contract. `categorieId` in results uses the same ids.

**Approvisionnement (biens)**

| id | Code | Catégorie | id | Code | Catégorie |
|---|---|---|---|---|---|
| 1 | G1 | Aérospatiale | 2 | G15 | Alimentation |
| 20 | G2 | Matériel de climatisation et de réfrigération | 24 | G16 | Préparation alimentaire et équipement de service |
| 4 | G3 | Armement | 3 | G17 | Ameublement |
| 27 | G4 | Produits et spécialités chimiques | 12 | G18 | Équipement industriel |
| 5 | G5 | Communication, détection et fibres optiques | 16 | G19 | Machinerie et outils |
| 18 | G6 | Matériaux de construction | 17 | G20 | Marine |
| 7 | G7 | Cosmétiques et articles de toilette | 13 | G21 | Fourniture et équipement médicaux et produits pharmaceutiques |
| 21 | G8 | Matériel informatique et logiciel | 25 | G22 | Produits divers |
| 9 | G9 | Entretien d’équipement de bureau et d’informatique | 19 | G23 | Matériel de bureau |
| 26 | G10 | Produits électriques et électroniques | 23 | G24 | Papeterie et fournitures de bureau |
| 8 | G11 | Énergie | 6 | G25 | Constructions préfabriquées |
| 22 | G12 | Moteurs, turbines, composants et accessoires connexes | 29 | G26 | Publications, formulaires et articles en papier |
| 28 | G13 | Produits finis | 14 | G27 | Instruments scientifiques |
| 10 | G14 | Équipement de lutte contre l’incendie, de sécurité et de protection | 31 | G28 | Véhicules spéciaux |
| | | | 15 | G29 | Intégration de systèmes |
| | | | 30 | G30 | Textiles et vêtements |
| | | | 11 | G31 | Équipement de transport et pièces de rechange |

**Services**

| id | Code | Catégorie |
|---|---|---|
| 38 | S1 | Recherche et développement (R et D) |
| 34 | S2 | Études spéciales et analyses |
| 39 | S3 | Services d’architecture et d’ingénierie |
| 50 | S4 | Traitement de l’information et services de télécommunications connexes |
| 46 | S5 | Services environnementaux |
| 42 | S6 | Services de ressources naturelles |
| 43 | S7 | Services de santé et services sociaux |
| 32 | S8 | Contrôle de la qualité, essais et inspections et services de représentants techniques |
| 33 | S9 | Entretien, réparation, modification, réfection et installation de biens et d’équipement |
| 41 | S10 | Services de garde et autres services connexes |
| 47 | S11 | Services financiers et autres services connexes |
| 35 | S12 | Exploitation des installations gouvernementales |
| 44 | S13 | Services de soutien professionnel et administratif et services de soutien à la gestion |
| 49 | S14 | Services publics |
| 40 | S15 | Services de communication, de photographie, de cartographie, d’impression et de publication |
| 48 | S16 | Services pédagogiques et formation |
| 45 | S17 | Services de transport, de voyage et de déménagement |
| 36 | S18 | Location à bail/Location d’équipement |
| 37 | S19 | Location à bail ou location d’installations immobilières |

**Travaux de construction and other natures**

| id | Code | Catégorie | Nature |
|---|---|---|---|
| 52 | C01 | Bâtiments | Travaux de construction |
| 53 | C02 | Ouvrages de génie civil | Travaux de construction |
| 51 | C03 | Autres travaux de construction | Travaux de construction |
| 54 | Con1 | Concession | Concession |
| 55 | Meu1 | Vente de biens meubles | Ventes de biens meubles |
| 56 | Imm1 | Vente de biens immeubles | Ventes de biens immeubles |
| 58 | Part1 | Partenariat | Partenariat |
| 57 | O1 | Indéterminé | Autres |

`parameter/categories?fetchAll=true` returns the same 58 categories as a flat list, without the natures.

### unIds — UNSPSC code

The UNSPSC list is too long to copy here: about 157,000 codes (27 MB) for all 58 categories. Fetch the codes for the categories you need:

```python
f.unspsc([21])        # {20142600: 'Tableaux de commande de production', ...}  614 codes
f.unspsc_tree([21])   # raw rows, to rebuild the tree
```

Each raw row has these keys:

| Key | Content |
|---|---|
| `i` | UNSPSC code (8 digits) |
| `p` | parent code, `null` for a top-level node |
| `f` / `e` | French / English label |
| `c` | SEAO category id (`catIds`) |
| `n` | nature ids, comma-separated |
| `d` | `true` for a parent node from another category, included only so the tree can be drawn. `unspsc()` leaves these out by default |

How `unIds` matches:

- An 8-digit code matches that exact node. `unIds=43000000` gave 17 open notices.
- To match a whole branch, pass the code without its trailing `00` pairs. `unIds=43` gave 69 open notices. The site does this for any selected node that has children.

### doSousTpId — buyer category

| id | Catégorie de donneur d'ouvrage | English |
|---|---|---|
| 1 | Ministères et organismes | Departments and Agencies |
| 3 | Centres de services scolaires et commissions scolaires | School Boards |
| 4 | Cégeps et collèges privés | Colleges |
| 5 | Universités | Universities |
| 6 | Réseau de la santé et des services sociaux | Health Network and Social Services |
| 7 | Organismes municipaux | Municipal Bodies |
| 8 | Autres | Others |
| 9 | Entreprises du gouvernement | Government Enterprises |

Id 2 (Réseau de l'Éducation) is a group heading that cannot be selected. `organisationSousTypeId` in results uses the same ids, plus 2 (list from `Parameter/types-donneur-ouvrage`).

The search page offers two more choices in this section, which are separate flags: `doAffilieSanteQuebec=true` and `doAutresOrganismesRsss=true`. Only one of the three can be set.

### selDoIds / selContIds — buyers and contractors

These lists hold UUIDs, not integers. To fill them:

1. Look up the name: `recherche/get-donneurs-ouvrage/{text}` (buyers) or `recherche/get-contractants/{text}` (contractors). Both return `[{"uuid", "nom"}, ...]`.
2. Search with `exactDo=true&selDoIds=<uuid>,<uuid>`. In `SEAOSearchClient`, pass `buyer_ids=[...]`.

For contractors, use `exactCont=true&selContIds=...` the same way (`contractor_ids=[...]` in `SEAOSearchClient`). `recherche/get-contractants-neq/{neq}` looks up a contractor by NEQ.

The site also sends the name text (`flTxtAllWrdsDo`) with the UUIDs. The API treats it as an extra filter on whole words, so it can remove results: with the Hydro-Québec UUID, `flTxtAllWrdsDo=Hydro-Québec` gives 42 open notices but `flTxtAllWrdsDo=hydro` gives 0. The UUIDs alone give the same 42.

A broad contractor name returns a large response (`get-contractants/bell` is 0.5 MB).

### Date types

| Prefix | Label |
|---|---|
| `dtePub` | De publication |
| `dteFerm` | De fermeture |
| `dteCc` | De conclusion de contrat |
| `dteFc` | De fin de contrat |

Add `Frm` or `To` to the prefix to get the parameter name, e.g. `dteFermFrm`.

### raisonSuspensionId (results only)

| id | Raison |
|---|---|
| 1 | Suspendu à la suite de la réception d’une plainte |
| 2 | Suspendu à la suite d'une intervention |

## Response

```json
{
  "total": 1641,
  "depassementLimitResultats": false,
  "results": [ ... ],
  "extractionsPersonnalisees": null,
  "peutCommander": { ... },          // the other "peut*" keys are UI flags, hidden for anonymous users
  "isValid": false
}
```

**Limits:** the API has no paging. One call returns at most **2,000** results, and `total` stops at **10,000**. When the limit is reached, `depassementLimitResultats` is `true`. For example, `statIds=10` alone returns `total=10000`, 2,000 results and `depassementLimitResultats=true`. Below the limit, results are sorted newest first. Above it, the 2,000 rows returned are not the newest: the `statIds=10` sample covered only September–October 2026, in no clear order. Treat a capped response as incomplete, and split the request by date range, region or category.

**Result row:**

| Field | Example | Notes |
|---|---|---|
| `uuid` | `8c0385cf-…` | Key for `SEAOAvisClient` and for the page URL `.../avis-resultat-recherche/consulter?ItemId=<uuid>` |
| `id` | `20186744` | Internal id |
| `numero` | `AOP2026 - 72017` | Notice number given by the buyer |
| `titre` | | |
| `nomDonneurOuvrage`, `donneurOuvrageUUID` | | Buyer |
| `donneurOuvrageTransfertUUID` | `00000000-…` | Set when the notice was transferred to another buyer |
| `organisationSousTypeId` | `6` | [doSousTpId](#dosoustpid--buyer-category) |
| `categorieId` | `52` | [catIds](#catids--category) |
| `typeAvisId` | `3` | [tpIds](#tpids--notice-type) |
| `statutAvisId` | `6` | [statIds](#statids--status) |
| `regionIds` | `[6]` | [regIds](#regids--region) |
| `datePublicationUtc`, `dateFermetureUtc` | ISO UTC | Publication date and closing date |
| `dateModificationUtc` | ISO UTC or `null` | |
| `isSuspended`, `raisonSuspensionId`, `dateSuspensionUtc` | | [raisonSuspensionId](#raisonsuspensionid-results-only) |
| `ofTheDay` | bool | Published in the last 24 hours |
| `soumissionElectronique` | `0`, `1`, `2` | Electronic submission. Seen among open notices: 1 → 1,148, 2 → 429, 0 → 64. Probably none / allowed / required, but not confirmed |
| `canBeOrdered`, `depotStvePermis`, `isPublic`, `isArchive`, `avisEnAttenteDesResultatsDeQualification` | bool | |

The row has no description, estimated value or UNSPSC codes. Use `SEAOAvisClient.get_consulter(uuid)` for those (see [Notice structure](notice-structure.md#consulter)).

## Getting open tenders

**"Open" in SEAO's own terms.** The home page counters ("avis ouverts") use the criteria returned by `recherche/get-nombre-avis-par-categorie?typeAggregation=2`:

```
statIds=6&tpIds=2,3,5,6,7,8,10,14,15,17,18,19
```

These are the published notices of the public types. They exclude invitations (13), contracts after an invitation (9), normative documents (11) and contracts for tenders not published on SEAO (16). `SEAOFieldsClient.open_tender_criteria()` returns the current filter.

**Size.** On 2026-11-27, `statIds=6` returned 1,641 notices, and 1,630 with the type filter. That is below the 2,000 limit, so **one request with no keyword returns every open tender**. It is a 1.3 MB response that took about 0.5 s. Two "Publié" notices already had a closing date in the past. Add `dteFermFrm=<today>` to drop them.

### Ways to get open tenders

| Option | Login | Covers | Use it for |
|---|---|---|---|
| `recherche?statIds=6` (+ SEAO's `tpIds`) | No | Every open notice in one call | **Recommended base**: fetch everything, then filter by category, region or buyer on your side |
| `recherche` + `flTxtAnyWrds` / `flTxtAllWrds` | No | Notice text, not only the title | Keyword alerts. Needed because filtering titles on your side misses about half the hits |
| `recherche` + `searchDoc=true` | No (hidden on the website) | Text of the tender documents | Finding terms that appear only in the documents (e.g. "SIEM": 0 → 18). May stop working |
| `recherche` + `dtePubFrm=<last-run timestamp>` | No | Notices published since a given time | Fetching only new notices |
| `recherche/get-nombre-avis-par-categorie?typeAggregation=1\|2\|3` | No | Counts per category (1 = published today, 2 = open, 3 = opening results from the last 30 days) and the matching criteria | Monitoring the counts, and checking SEAO's current definition of "open" |
| `recherche/test-jumelage-mobile?<same params>` | No | Same rows **plus** `dateDernierePublicationAddendaUtc`, `datePublicationResultatUtc`, `datePublicationConclusionUtc`, `dateAnnulationAvisUtc`, `dateDernierePublicationDepenseUtc`, `dateDernierePublicationFinContratUtc` | Spotting addenda (776 of 1,373 rows had one). **Incomplete**: it returned 1,373 of the 1,641 open notices, with no clear rule for which ones are missing. Use it only to add these dates to rows from `/recherche`, matched on `uuid`. It is a test endpoint |
| `avis/{uuid}/consulter` and its tabs (`SEAOAvisClient`) | No | Full detail of one notice | Description, documents, addenda, UNSPSC codes |
| Weekly OCDS open data (`build_or_update`, see the [open-data guide](../guides/opendata.md)) | No | Every notice and contract in the history | Analysis of past data. Published weekly, so it lags by up to a week: not suitable for live monitoring |

### Checked and not usable without login

| Endpoint or parameter | Result |
|---|---|
| `addendaPublieDerniereVisite=true` | Returns `total` but an empty `results`: it depends on the logged-in user's last visit. A date value gives HTTP 400 |
| `ExtractionPersonnalisee/*`, `extractionPersonnalisee/valider-generer-extraction-global` | CSV exports. Need a logged-in account (the `peutGenererExtraction*` flags are hidden for anonymous users) |
| `monseaoprofil/*`, `MesRecherches/*` (MonSEAO saved searches and alerts) | Need a logged-in account |
| `avis/chercher-avis` | HTTP 405 on GET. Used by the internal back office |

### Suggested approach

1. Each run, call `SEAOSearchClient().open_tenders()` (or `seao_api.fetch_open_tenders(details=False)`) once. Store the rows keyed by `uuid`.
2. For keyword relevance, call `open_tenders(any_words=[...])`. Add `search_in_documents=True` when you also want matches in the documents.
3. Check `depassementLimitResultats` on every response. If it is ever `true`, split the request by `dtePubFrm`/`dtePubTo`.
4. Fetch `avis/{uuid}/consulter` only for new or relevant notices.

## Using `SEAOSearchClient`

```python
from seao_api import SEAOSearchClient

with SEAOSearchClient() as c:
    # Every open tender (SEAO's definition, closing today or later)
    data = c.open_tenders()

    # Open tenders matching keywords, in the notice text or in the documents
    data = c.open_tenders(any_words=["cybersécurité", "SIEM", "pare-feu*"],
                          search_in_documents=True)

    # Open tenders from one buyer, by UUID
    data = c.open_tenders(buyer_ids=["464ba93a-26e9-4de3-93f4-918ff9cc3a23"])
```

`search()` arguments added for the features described above:

| Argument | Sends | Notes |
|---|---|---|
| `search_in_documents=True` | `searchDoc=true` | [Full-text search in documents](#full-text-search-in-documents) |
| `buyer_ids=[uuid, ...]` | `selDoIds=<uuids>&exactDo=true` | UUIDs from `SEAOFieldsClient.find_buyers` |
| `contractor_ids=[uuid, ...]` | `selContIds=<uuids>&exactCont=true` | UUIDs from `SEAOFieldsClient.find_contractors` |
| `extra={...}` | any parameter | List values are joined with commas, like the site does (`requests` would otherwise send `a=1&a=2`). Booleans are sent as `true`/`false` |

`open_tenders(open_on=None, all_types=False, **kwargs)`:

- Applies `statIds=6` and SEAO's open types (`OPEN_TENDER_TYPE_IDS`). `all_types=True` drops the type filter.
- `open_on` sets `dteFermFrm`. It defaults to today, which drops published notices whose closing date has passed. `open_on=""` keeps them.
- Any other argument is passed on to `search_chunked`, so long keyword lists are split into batches automatically.
- The type list is a copy taken on 2026-11-27. `SEAOFieldsClient.open_tender_criteria()` returns SEAO's current list.

`search_chunked` (used when `any_words` has more than 100 terms) returns:

| Key | Content |
|---|---|
| `results` | Unique rows from all batches, matched on `uuid`, newest first |
| `total` | Number of unique rows returned. When `depassementLimitResultats` is `true`, this is a minimum |
| `depassementLimitResultats` | `true` if any batch hit the 2,000-row limit |
| `_chunkCount` | Number of requests made |
| `_batchTotals` | The `total` the server reported for each batch |
| other keys | Taken from the last batch. They are UI flags that do not depend on the keywords |

## Saving open tenders and notices to Parquet

`seao_api.fetch_open_tenders` / `save_open_tenders` and `fetch_avis` / `save_avis` combine the clients: they return, or save as Parquet, open tenders or one notice with full details (`seao open ...`, `seao avis ...` on the command line). Usage, arguments and columns: [Live data guide](../guides/live-data.md).

About the rate limit: SEAO answers HTTP 429 (Too Many Requests) when the API is called too fast. It sends no rate-limit headers, so the exact limit is unknown. A first run with 8 workers and no limit got 429 for 1,270 of 1,630 notices, after about 1,000 requests in under a minute. This is why every client shares one process-wide limit (2 requests/s by default, see [Configuration](../configuration.md#rate-limit)), and why every client retries a 429, a dropped connection or a timeout up to 5 times (waiting 30 s, 60 s, 120 s, ...).
