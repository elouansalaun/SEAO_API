# Legal notice and responsible use

> **Read this before you run anything at scale.** This page explains what
> seao-api is and what it is not, the rules for using SEAO's servers, the
> licence of the data, and your obligations around the personal information
> the data contains. It is general information, **not legal advice**. If your
> use is commercial, large-scale or sensitive, ask a lawyer.

## 1. Unofficial project

- seao-api is an independent open-source project. It is **not affiliated
  with, endorsed by or supported by** the Gouvernement du Québec or the team
  that runs SEAO (Système électronique d'appel d'offres). "SEAO" is used only
  to describe what the library connects to.
- The data you get is **not an official record**. For anything with legal or
  financial weight (bidding, a complaint, a deadline), check the notice on
  [seao.gouv.qc.ca](https://seao.gouv.qc.ca) and the tender documents.
- The software comes **without warranty** (see [LICENSE](../LICENSE)).
  Fields may be misread, data may be incomplete, and the API may change
  without notice.

## 2. Two data sources, two sets of rules

| | Open data (`build_or_update`, `read_opendata`) | Live API (`fetch_*`, `save_*`, `SEAO*Client`) |
|---|---|---|
| Where it comes from | Weekly files published on open.canada.ca / Données Québec | `api.seao.gouv.qc.ca`, the API behind SEAO's website |
| Intended for bulk download | **Yes**: open data is published for reuse | **No**: it serves the website's pages |
| Documented | Yes (OCDS standard) | **No**: found by reading the website's JavaScript |
| Licence | **CC BY 4.0 (Québec)**, see §4 | SEAO's terms of use, see §4 |
| Use it for | History, statistics, bulk analysis | What is open *now*, recent notices, details missing from open data |

**Prefer open data whenever it covers your need.** It was published for
reuse and costs SEAO nothing to serve. Use the live API for targeted,
recent or detail-level data.

## 3. Server load: do not overload SEAO

SEAO is a public service. Suppliers depend on it to find and answer calls
for tenders, often close to a deadline. Heavy automated traffic can slow it
down for them.

### What the library does for you

- **One shared rate limit**: by default every client in a process shares
  one limit of **2 requests per second**. Raising it above 5/s emits a
  warning.
- **Backoff**: HTTP 429 ("Too Many Requests"), 502, 503 and 504 responses,
  dropped connections and timeouts are retried after a wait (30 s, then
  60 s, 120 s, ..., at most 5 minutes). A `Retry-After` header from the
  server is respected.
- **An honest User-Agent**: requests are sent as
  `seao-api/<version> (+https://github.com/elouansalaun/SEAO_API)`. The
  library does not imitate a web browser.
- **Only targeted requests**: the result tabs of a notice are requested only
  when SEAO's own page shows them.

### What you must do

- **Do not raise the rate limit** to go faster, and do not run several
  processes in parallel to get around it. The shared limit only applies
  inside one Python process.
- **Never get around a block.** If SEAO answers with repeated 429 or 403
  errors, stop and try again later, more slowly. Do not rotate IP addresses,
  use proxies to spread the load, or change the User-Agent to hide.
- **Do not fetch what you already have.** Keep your Parquet files, and fetch
  again only the notices that are new or that changed.
- **Schedule large jobs off-peak**: evenings, nights and weekends, Québec
  time (UTC−5 / UTC−4).
- **Tell SEAO who you are** when you run regular jobs: set a User-Agent with
  a way to reach you, e.g.
  `seao_api.configure(user_agent="my-research-project/1.0 (contact@example.org)")`.

### What can happen otherwise

- Your requests get throttled (HTTP 429) or your **IP address gets blocked**.
  On a shared network (company, university, cloud host), a block can cut
  off everyone behind the same address.
- Traffic that disrupts a public computer system can have **legal
  consequences**. In Canada, interfering with the lawful use of computer data
  can be an offence under the *Criminal Code* (for example "mischief in
  relation to computer data", s. 430(1.1)), and civil liability may also
  apply. The fact that an API needs no login does not make every use of it
  lawful.

## 4. Licences of the data

The MIT licence of this repository covers **the code only**. The data keeps
its own terms.

### Open data: CC BY 4.0 (Québec)

The weekly files are published by the Gouvernement du Québec under the
[Creative Commons Attribution 4.0 licence (Québec)](https://www.donneesquebec.ca/fr/licence/).
You may reuse, transform and redistribute them, including commercially, **as
long as you credit the source**, for example:

> Source: Système électronique d'appel d'offres (SEAO), Gouvernement du
> Québec, via Données Québec, licence CC BY 4.0. Data transformed with
> seao-api.

Say when you have modified the data (filtered, merged, corrected).

### Live API: SEAO's terms of use

The API serves the content of SEAO's website. That content is not
necessarily under an open licence. Before you **redistribute** data fetched
from the API (publish a dataset, resell it, feed a public service), read the
terms of use published on [seao.gouv.qc.ca](https://seao.gouv.qc.ca), and ask
SEAO if they are unclear.

- seao-api does **not** download tender documents. SEAO sells or distributes
  them under its own conditions: only their list is public.
- The `search_in_documents=True` option (`searchDoc=true`) searches the text
  of tender documents. SEAO's website shows this option only to users with a
  subscription. The API currently answers it without a login, but that may be
  unintended and may stop. Use it sparingly, and do not build a product that
  depends on it.

## 5. Personal information

Notice details (the `consulter`, `conclusion_contrat` and
`resultats_ouverture` sections, among others) contain **personal
information**: names, job titles, phone numbers and e-mail addresses of the
staff of public bodies and of bidding companies. The open data also holds
names and addresses of suppliers, some of whom are sole proprietors.

This information was published so that people can take part in public
procurement. That purpose does not authorise every other use. Depending on
who you are and what you do, privacy laws may apply to you, such as Québec's
*Act respecting the protection of personal information in the private
sector* (as amended by Law 25) or Canada's federal *PIPEDA*.

- **Collect only what you need.** Drop the contact fields before you store
  or share a dataset, unless you really need them.
- **Do not republish** contact details in bulk (public datasets, websites,
  dashboards).
- **Do not use the e-mail addresses for unsolicited commercial messages.**
  Canada's Anti-Spam Legislation (CASL) restricts commercial electronic
  messages, and federal law also restricts collecting e-mail addresses in
  bulk with automated tools.
- **Keep files with personal information secure**, and delete them when you
  no longer need them.

## 6. Checklist

- [ ] Could the open data answer my question instead of the live API?
- [ ] Am I using the default rate limit, in a single process?
- [ ] Does my User-Agent say who I am, for recurring jobs?
- [ ] Do I reuse files I already have instead of fetching again?
- [ ] Am I crediting the source (CC BY 4.0) when I publish results?
- [ ] Have I removed personal contact data from what I share?
- [ ] For redistribution or commercial use, have I read SEAO's terms of use?
