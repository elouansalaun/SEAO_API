"""
SEAO avis (single-tender) client — fetches the full detail payload for one
notice, identified by its UUID.

When the user clicks a row in the SEAO results table, the SPA navigates to
    https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>&...
and then issues several GET calls against api.seao.gouv.qc.ca to populate
the page. The "consult" view is anonymous-readable, so no Bearer token is
required (same pattern as the search endpoint in ``seao_client.py``).

Public endpoints (no auth, found by reverse-engineering the prod JS
bundle and probing for HTTP 200):

    GET /prod/api/avis/{uuid}/consulter
        -> the full consult payload: ~20 sub-blocks (identification,
           conditions, categories UNSPSC, donneur d'ouvrage, modalités,
           descriptions, documents, addenda, sommaire des décisions,
           plaintes, visibility flags for each tab, etc.)

    GET /prod/api/avis/{uuid}/get-identite
        -> compact identity: id, numero, titre, type, statut, organisation,
           isArchive, isContrat, etape, ...

    GET /prod/api/avis/{uuid}/consulter-avis-historique
        -> chronological history of the notice (creation, addenda, status
           transitions, etc.)

Per-tab detail endpoints (also anonymous-readable; the consult payload's
``sectionXxxVisible`` flags say which ones are populated for a given avis):

    GET /prod/api/avis/{uuid}/consulter-conclusion-contrat
        -> "Conclusion de contrat" tab: lots, contrats adjugés (uuid, NEQ,
           organisation, contact, montant soumis, montant contrat, options,
           dates de conclusion / publication, ...).
        Gated by ``sectionContratConcluVisible``.

    GET /prod/api/avis/get-consulter-resultats-ouverture-publies-for-avis/{uuid}
        -> "Résultats d'ouverture" tab: soumissions reçues avec
           soumissionnaire, adresse, admissibilité, conformité, montants
           soumis, lot, contact, organisme, ...
        Gated by ``sectionResultatsOuvertureVisible``.

    GET /prod/api/avis/get-visualiser-resultats-ouverture-publies-for-avis/{uuid}
        -> Variante "visualisation" du même onglet (autre format pour
           l'affichage). Même gating.

    GET /prod/api/avis/{uuid}/consulter-information-finale-publie-by-avis
        -> "Information finale" tab. Gated by ``sectionInfoFinaleVisible``.

    GET /prod/api/avis/{uuid}/depenses-supplementaires
    GET /prod/api/avis/{uuid}/depenses-supplementaires-list
        -> "Dépenses supplémentaires" tab. Gated by
           ``sectionDepenseSuppVisible``.

    GET /prod/api/avis/{uuid}/consulter-element-hierarchie-information
        -> Avis hiérarchiques (lots, sous-éléments).

Endpoints that look promising but require Bearer auth (401), for reference:
    avis/{uuid}/resume, avis/get-avis-onglets/{uuid},
    avis/{uuid}/get-page-resultats-ouverture-for-avis,
    avis/{uuid}/get-visualiser-conclusion-contrat-for-avis,
    avis/{uuid}/get-page-conclusion-contrat-for-avis,
    commande/get-commandes-public-by-avis-uuid/{uuid},
    Avis/{uuid}/* (capital A — internal admin variants).

Usage:
    from seao_avis_client import SEAOAvisClient

    with SEAOAvisClient() as client:
        avis = client.get_avis("08ae4838-44b9-4c32-bcd0-c27de71845bf")

    print(avis["identite"]["titre"])
    print(avis["consulter"]["avisResumeInformation"])
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Iterable, Optional
from urllib.parse import parse_qs, urlparse

import requests


API_BASE = "https://api.seao.gouv.qc.ca/prod/api"

ENDPOINTS: dict[str, str] = {
    # Section name -> URL path template ({uuid} is substituted).
    "identite":   f"{API_BASE}/avis/{{uuid}}/get-identite",
    "consulter":  f"{API_BASE}/avis/{{uuid}}/consulter",
    "historique": f"{API_BASE}/avis/{{uuid}}/consulter-avis-historique",
    # Per-tab detail sections.
    "conclusion_contrat":
        f"{API_BASE}/avis/{{uuid}}/consulter-conclusion-contrat",
    "resultats_ouverture":
        f"{API_BASE}/avis/get-consulter-resultats-ouverture-publies-for-avis/{{uuid}}",
    "resultats_ouverture_visualisation":
        f"{API_BASE}/avis/get-visualiser-resultats-ouverture-publies-for-avis/{{uuid}}",
    "information_finale":
        f"{API_BASE}/avis/{{uuid}}/consulter-information-finale-publie-by-avis",
    "depenses_supplementaires":
        f"{API_BASE}/avis/{{uuid}}/depenses-supplementaires",
    "depenses_supplementaires_list":
        f"{API_BASE}/avis/{{uuid}}/depenses-supplementaires-list",
    "hierarchie":
        f"{API_BASE}/avis/{{uuid}}/consulter-element-hierarchie-information",
}

# Maps section name -> the consulter payload flag that says whether the
# corresponding tab is rendered for the avis (True = data is meaningful,
# False = endpoint may return an empty stub). Sections without an entry
# are unconditional.
TAB_VISIBILITY_FLAG: dict[str, str] = {
    "conclusion_contrat": "sectionContratConcluVisible",
    "resultats_ouverture": "sectionResultatsOuvertureVisible",
    "resultats_ouverture_visualisation": "sectionResultatsOuvertureVisible",
    "information_finale": "sectionInfoFinaleVisible",
    "depenses_supplementaires": "sectionDepenseSuppVisible",
    "depenses_supplementaires_list": "sectionDepenseSuppVisible",
}

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


class AvisNotFoundError(LookupError):
    """Raised when the API returns 404 for a UUID."""


class RateLimiter:
    """Spaces out requests: at most ``requests_per_second`` calls to
    ``wait()`` return per second. Thread-safe, so one instance can be shared
    by several clients running in parallel threads.

    The SEAO API answers HTTP 429 (Too Many Requests) when called too fast.
    It sends no rate-limit headers, so the exact limit is unknown: on
    2026-11-27, 8 parallel workers got 429 after ~1,000 requests in under a
    minute."""

    def __init__(self, requests_per_second: float):
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be > 0")
        self.interval = 1.0 / requests_per_second
        self._lock = threading.Lock()
        self._next = time.monotonic()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next)
            self._next = slot + self.interval
        if slot > now:
            time.sleep(slot - now)


class SEAOAvisClient:
    def __init__(
        self,
        timeout: float = 30.0,
        rate_limiter: Optional[RateLimiter] = None,
        max_retries: int = 5,
        backoff: float = 30.0,
    ):
        """``rate_limiter``: shared ``RateLimiter`` applied before every
        request (none by default). On HTTP 429, a dropped connection or a
        timeout, the request is retried up to
        ``max_retries`` times, waiting ``Retry-After`` if the server sends
        it, else ``backoff`` seconds doubled at each attempt (capped at 5
        minutes)."""
        self.timeout = timeout
        self.rate_limiter = rate_limiter
        self.max_retries = max_retries
        self.backoff = backoff
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "Origin": "https://seao.gouv.qc.ca",
            "Referer": "https://seao.gouv.qc.ca/",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        })

    # ---------------------------------------------------- single-section calls

    def get_identite(self, uuid: str) -> dict[str, Any]:
        """Compact identity for one avis: numero, titre, statut, type,
        organisation, etc."""
        return self._fetch("identite", uuid)

    def get_consulter(self, uuid: str) -> dict[str, Any]:
        """Full consult payload: every section the public detail page
        renders (identification, modalités, donneur d'ouvrage, catégories
        UNSPSC, documents, addenda, plaintes, sommaire des décisions,
        flags de visibilité par onglet, ...)."""
        return self._fetch("consulter", uuid)

    def get_historique(self, uuid: str) -> dict[str, Any]:
        """Chronological history of the notice."""
        return self._fetch("historique", uuid)

    def get_conclusion_contrat(self, uuid: str) -> dict[str, Any]:
        """"Conclusion de contrat" tab: contrats adjugés, montants, options."""
        return self._fetch("conclusion_contrat", uuid)

    def get_resultats_ouverture(
        self, uuid: str, *, visualisation: bool = False,
    ) -> dict[str, Any]:
        """"Résultats d'ouverture" tab: soumissions reçues, montants, etc.
        ``visualisation=True`` switches to the alternate "visualiser" format
        the UI uses for its grouped view."""
        key = "resultats_ouverture_visualisation" if visualisation else "resultats_ouverture"
        return self._fetch(key, uuid)

    def get_information_finale(self, uuid: str) -> dict[str, Any]:
        """"Information finale" tab."""
        return self._fetch("information_finale", uuid)

    def get_depenses_supplementaires(
        self, uuid: str, *, as_list: bool = False,
    ) -> dict[str, Any]:
        """"Dépenses supplémentaires" tab. ``as_list=True`` calls the list
        variant of the endpoint."""
        key = "depenses_supplementaires_list" if as_list else "depenses_supplementaires"
        return self._fetch(key, uuid)

    # --------------------------------------------------- multi-section helper

    def get_avis(
        self,
        uuid: str,
        sections: Iterable[str] = ("identite", "consulter", "historique"),
    ) -> dict[str, Any]:
        """Fetch several sections in one call. Returns a dict keyed by
        section name, with the unwrapped ``apiData`` of each response."""
        out: dict[str, Any] = {"uuid": uuid}
        for s in sections:
            if s not in ENDPOINTS:
                raise ValueError(
                    f"Unknown section {s!r}. Known: {sorted(ENDPOINTS)}"
                )
            out[s] = self._fetch(s, uuid)
        return out

    def get_avis_full(
        self,
        uuid: str,
        *,
        force_sections: Iterable[str] = (),
        skip_visualisation: bool = True,
    ) -> dict[str, Any]:
        """Fetch the complete picture for an avis:

        1. Always fetches ``identite``, ``consulter``, ``historique``.
        2. Reads ``consulter``'s ``sectionXxxVisible`` flags and fetches
           every per-tab detail endpoint whose flag is True (so you get
           "Conclusion de contrat", "Résultats d'ouverture", etc.,
           **only when they exist** for that avis).
        3. Adds any section listed in ``force_sections`` regardless of
           its flag (useful if you want to test an endpoint anyway).
        4. By default skips the "résultats d'ouverture (visualisation)"
           variant — pass ``skip_visualisation=False`` to include it.

        Returns a dict ``{uuid, identite, consulter, historique, <visible
        tab sections...>}``. Sections that return 404 are silently
        omitted; other HTTP errors are re-raised."""
        uuid_norm = self.extract_uuid(uuid)
        out: dict[str, Any] = {"uuid": uuid_norm}
        out["identite"] = self._fetch("identite", uuid_norm)
        out["consulter"] = self._fetch("consulter", uuid_norm)
        out["historique"] = self._fetch("historique", uuid_norm)

        wanted: set[str] = set(force_sections)
        for section, flag in TAB_VISIBILITY_FLAG.items():
            if skip_visualisation and section.endswith("_visualisation"):
                continue
            if section == "depenses_supplementaires_list":
                # The list variant is redundant with the main one for most
                # uses — skip unless explicitly forced.
                continue
            if out["consulter"].get(flag):
                wanted.add(section)

        for section in sorted(wanted):
            if section not in ENDPOINTS:
                raise ValueError(f"Unknown section {section!r}")
            try:
                out[section] = self._fetch(section, uuid_norm)
            except AvisNotFoundError:
                # Endpoint reported 404 even though the flag was True;
                # record absence explicitly so the caller can see it.
                out[section] = None
        return out

    # --------------------------------------------------------------- helpers

    @staticmethod
    def extract_uuid(url_or_uuid: str) -> str:
        """Accept either a bare UUID or a full SEAO consult URL such as
        ``https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>&...``
        and return the UUID."""
        s = url_or_uuid.strip()
        if UUID_RE.match(s):
            return s.lower()
        parsed = urlparse(s)
        qs = parse_qs(parsed.query)
        for key in ("ItemId", "itemId", "uuid", "id"):
            if key in qs and qs[key]:
                candidate = qs[key][0]
                if UUID_RE.match(candidate):
                    return candidate.lower()
        raise ValueError(f"Could not extract a UUID from {url_or_uuid!r}")

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "SEAOAvisClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -------------------------------------------------------------- internals

    def _fetch(self, section: str, uuid: str) -> dict[str, Any]:
        uuid = self.extract_uuid(uuid)
        url = ENDPOINTS[section].format(uuid=uuid)
        for attempt in range(self.max_retries + 1):
            if self.rate_limiter is not None:
                self.rate_limiter.wait()
            try:
                resp = self._session.get(url, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout):
                # Dropped connection or timeout: retry, or give up on the last attempt.
                if attempt == self.max_retries:
                    raise
                time.sleep(min(self.backoff * 2 ** attempt, 300.0))
                continue
            if resp.status_code != 429 or attempt == self.max_retries:
                break
            retry_after = resp.headers.get("Retry-After", "")
            delay = float(retry_after) if retry_after.isdigit() else self.backoff * 2 ** attempt
            time.sleep(min(delay, 300.0))
        if resp.status_code == 404:
            raise AvisNotFoundError(f"Avis {uuid} not found (section={section})")
        resp.raise_for_status()
        body = resp.json()
        # Every SEAO response is wrapped in {apiData, messages, redirectTo};
        # unwrap to make the result less verbose for callers.
        return body.get("apiData", body)


# ----------------------------------------------------------------------- demo

if __name__ == "__main__":
    import json
    import sys


    ex_publie="08ae4838-44b9-4c32-bcd0-c27de71845bf"
    ex_lots="3798c6f9-1d01-418b-a4b0-afa5a6335142"

    # Default sample taken from the URL the user provided.
    default = "https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=08ae4838-44b9-4c32-bcd0-c27de71845bf&prov=/recherche-avancee&search=catIds=41"
    arg = sys.argv[1] if len(sys.argv) > 1 else default

    with SEAOAvisClient() as client:
        avis = client.get_avis_full(ex_publie)

    # Summary
    ident = avis["identite"]
    print(f"=== {ident.get('numero')}  —  {ident.get('titre')} ===")
    statut = ident.get("statut") or {}
    typ = ident.get("type") or {}
    print(f"  Statut : {statut.get('descriptionFr')}  ({statut.get('id')})")
    print(f"  Type   : {typ.get('descriptionFr')}")
    print(f"  Organisation : {ident.get('nomOrganisation')}")
    print(f"  Archive : {ident.get('isArchive')}   Contrat : {ident.get('isContrat')}")
    print()

    consulter = avis["consulter"]
    visibles = [k for k, v in consulter.items()
                if k.startswith("section") and k.endswith("Visible") and v]
    print(f"Onglets visibles ({len(visibles)}) :")
    for v in visibles:
        print(f"  - {v}")
    print()

    # If "Résultats d'ouverture" was fetched, show the soumissionnaires.
    if "resultats_ouverture" in avis:
        ro = avis["resultats_ouverture"]
        soums = ro.get("soumissions") or []
        print(f"Résultats d'ouverture — {len(soums)} soumission(s) :")
        for s in soums[:10]:
            sn = s.get("soumissionnaire") or {}
            # SEAO wraps scalar form fields in dicts with {value, hasValue, ...};
            # `montantSoumis` follows that pattern.
            ms = s.get("montantSoumis") or {}
            montant = ms.get("value") if isinstance(ms, dict) else ms
            print(
                f"  • {sn.get('nomOrganisation')} "
                f"(NEQ {sn.get('numeroEntrepriseQuebec')})  "
                f"→  soumis {montant}"
            )
        print()

    # If "Conclusion de contrat" was fetched, show the contrats adjugés.
    if "conclusion_contrat" in avis:
        cc = avis["conclusion_contrat"]
        contrats = cc.get("contrats") or []
        print(f"Conclusion de contrat — {len(contrats)} contrat(s) adjugé(s) :")
        for c in contrats[:10]:
            montant = c.get("contratMontant")
            print(
                f"  • {c.get('nomOrganisation')} "
                f"(NEQ {c.get('neq')})  →  {montant} $"
            )
        print(f"  Date de conclusion : {cc.get('dateConclusionContratUtc')}")
        print()

    out = "seao_avis_exemple_simple_publication.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(avis, f, ensure_ascii=False, indent=2)
    print(f"Payload complet écrit dans {out}")
