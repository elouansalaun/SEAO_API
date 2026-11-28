"""Client for the detail of one SEAO notice (avis), identified by its UUID.

When a user opens a notice, the site navigates to
``https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>``
and fills the page from several anonymous GET calls to
``api.seao.gouv.qc.ca``. No token is needed.

Public endpoints (found by reading the site's JavaScript and probing for
HTTP 200; undocumented, they can change):

    /avis/{uuid}/get-identite                  identity: id, numero, titre, type, statut, ...
    /avis/{uuid}/consulter                     the whole public detail page (~20 blocks)
    /avis/{uuid}/consulter-avis-historique     corrections made after publication

Per-tab endpoints; the ``consulter`` payload's ``section*Visible`` flags say
which ones exist for a given notice:

    /avis/{uuid}/consulter-conclusion-contrat                      sectionContratConcluVisible
    /avis/get-consulter-resultats-ouverture-publies-for-avis/{uuid}  sectionResultatsOuvertureVisible
    /avis/get-visualiser-resultats-ouverture-publies-for-avis/{uuid} (same, display variant)
    /avis/{uuid}/consulter-information-finale-publie-by-avis       sectionInfoFinaleVisible
    /avis/{uuid}/depenses-supplementaires                          sectionDepenseSuppVisible
    /avis/{uuid}/depenses-supplementaires-list                     (same, list variant)
    /avis/{uuid}/consulter-element-hierarchie-information          hierarchical notices

Endpoints that need a logged-in account (HTTP 401), for reference:
``avis/{uuid}/resume``, ``avis/get-avis-onglets/{uuid}``,
``avis/{uuid}/get-page-resultats-ouverture-for-avis``,
``commande/get-commandes-public-by-avis-uuid/{uuid}``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import parse_qs, urlparse

from .._http import API_BASE, BaseClient, RateLimiter
from ..exceptions import AvisNotFoundError

__all__ = [
    "ENDPOINTS",
    "TAB_VISIBILITY_FLAG",
    "AvisNotFoundError",
    "RateLimiter",
    "SEAOAvisClient",
    "extract_uuid",
]

#: Section name -> URL template (``{uuid}`` is substituted).
ENDPOINTS: dict[str, str] = {
    "identite": f"{API_BASE}/avis/{{uuid}}/get-identite",
    "consulter": f"{API_BASE}/avis/{{uuid}}/consulter",
    "historique": f"{API_BASE}/avis/{{uuid}}/consulter-avis-historique",
    "conclusion_contrat": f"{API_BASE}/avis/{{uuid}}/consulter-conclusion-contrat",
    "resultats_ouverture":
        f"{API_BASE}/avis/get-consulter-resultats-ouverture-publies-for-avis/{{uuid}}",
    "resultats_ouverture_visualisation":
        f"{API_BASE}/avis/get-visualiser-resultats-ouverture-publies-for-avis/{{uuid}}",
    "information_finale":
        f"{API_BASE}/avis/{{uuid}}/consulter-information-finale-publie-by-avis",
    "depenses_supplementaires": f"{API_BASE}/avis/{{uuid}}/depenses-supplementaires",
    "depenses_supplementaires_list": f"{API_BASE}/avis/{{uuid}}/depenses-supplementaires-list",
    "hierarchie": f"{API_BASE}/avis/{{uuid}}/consulter-element-hierarchie-information",
}

#: Section -> ``consulter`` flag saying whether the tab exists for the notice.
#: Sections without an entry are fetched unconditionally.
TAB_VISIBILITY_FLAG: dict[str, str] = {
    "conclusion_contrat": "sectionContratConcluVisible",
    "resultats_ouverture": "sectionResultatsOuvertureVisible",
    "resultats_ouverture_visualisation": "sectionResultatsOuvertureVisible",
    "information_finale": "sectionInfoFinaleVisible",
    "depenses_supplementaires": "sectionDepenseSuppVisible",
    "depenses_supplementaires_list": "sectionDepenseSuppVisible",
}

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def extract_uuid(url_or_uuid: str) -> str:
    """Return the notice UUID (lowercase) from a bare UUID or a SEAO notice
    URL such as ``https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId=<uuid>``.

    The numeric ``id`` and the ``numero`` (e.g. ``2026-1986``) are not
    accepted: the API only knows UUIDs. Raises ``ValueError``.
    """
    s = str(url_or_uuid).strip()
    if UUID_RE.match(s):
        return s.lower()
    qs = parse_qs(urlparse(s).query)
    for key in ("ItemId", "itemId", "uuid", "id"):
        for candidate in qs.get(key, []):
            if UUID_RE.match(candidate):
                return candidate.lower()
    raise ValueError(f"Could not extract a notice UUID from {url_or_uuid!r}")


class SEAOAvisClient(BaseClient):
    """Fetch the detail of SEAO notices. See :class:`seao_api._http.BaseClient`
    for the constructor arguments (timeout, rate limiter, retries, user agent).

    Example::

        with SEAOAvisClient() as client:
            avis = client.get_avis_full("08ae4838-44b9-4c32-bcd0-c27de71845bf")
        print(avis["identite"]["titre"])
        print(avis["consulter"]["avisResumeInformation"]["datePublicationUtc"])
    """

    extract_uuid = staticmethod(extract_uuid)

    # ---------------------------------------------------- single-section calls

    def get_identite(self, uuid: str) -> dict[str, Any]:
        """Compact identity: numero, titre, statut, type, organisation, ..."""
        return self._fetch("identite", uuid)

    def get_consulter(self, uuid: str) -> dict[str, Any]:
        """The whole public detail page: description, dates, buyer, UNSPSC
        codes, documents, addenda, conditions, tab visibility flags, ..."""
        return self._fetch("consulter", uuid)

    def get_historique(self, uuid: str) -> dict[str, Any]:
        """Corrections made to the notice after publication."""
        return self._fetch("historique", uuid)

    def get_conclusion_contrat(self, uuid: str) -> dict[str, Any]:
        """"Conclusion de contrat" tab: bidders, bids, awarded contracts."""
        return self._fetch("conclusion_contrat", uuid)

    def get_resultats_ouverture(self, uuid: str, *, visualisation: bool = False) -> dict[str, Any]:
        """"Résultats d'ouverture" tab: every bid received, with the bidder.
        ``visualisation=True`` uses the alternate format of the grouped view."""
        key = "resultats_ouverture_visualisation" if visualisation else "resultats_ouverture"
        return self._fetch(key, uuid)

    def get_information_finale(self, uuid: str) -> dict[str, Any]:
        """"Information finale" tab: amount actually paid when the contract ends."""
        return self._fetch("information_finale", uuid)

    def get_depenses_supplementaires(self, uuid: str, *, as_list: bool = False) -> dict[str, Any]:
        """"Dépenses supplémentaires" tab. ``as_list=True`` calls the list variant."""
        key = "depenses_supplementaires_list" if as_list else "depenses_supplementaires"
        return self._fetch(key, uuid)

    # --------------------------------------------------- multi-section helpers

    def get_avis(
        self,
        uuid: str,
        sections: Iterable[str] = ("identite", "consulter", "historique"),
    ) -> dict[str, Any]:
        """Fetch the given sections. Returns ``{"uuid": ..., <section>: <apiData>, ...}``."""
        uuid = extract_uuid(uuid)
        out: dict[str, Any] = {"uuid": uuid}
        for s in sections:
            if s not in ENDPOINTS:
                raise ValueError(f"Unknown section {s!r}. Known: {sorted(ENDPOINTS)}")
            out[s] = self._fetch(s, uuid)
        return out

    def get_avis_full(
        self,
        uuid: str,
        *,
        force_sections: Iterable[str] = (),
        skip_visualisation: bool = True,
    ) -> dict[str, Any]:
        """Fetch everything public about a notice:

        1. ``identite``, ``consulter`` and ``historique`` (3 requests);
        2. every tab whose ``consulter`` visibility flag is true, so
           "Conclusion de contrat", "Résultats d'ouverture", ... are fetched
           only when they exist (one request each);
        3. any section in ``force_sections``, whatever its flag.

        The "visualisation" variant of the opening results and the list
        variant of the extra expenses are skipped unless forced
        (``skip_visualisation=False`` adds the former).

        Returns ``{"uuid", "identite", "consulter", "historique", <tabs>...}``.
        A tab that answers 404 although its flag is true is set to ``None``.
        Raises :class:`~seao_api.exceptions.AvisNotFoundError` if the notice
        itself does not exist.
        """
        uuid = extract_uuid(uuid)
        out: dict[str, Any] = {"uuid": uuid}
        out["identite"] = self._fetch("identite", uuid)
        out["consulter"] = self._fetch("consulter", uuid)
        out["historique"] = self._fetch("historique", uuid)

        wanted: set[str] = set(force_sections)
        for section, flag in TAB_VISIBILITY_FLAG.items():
            if section == "depenses_supplementaires_list":
                continue  # redundant with the main variant
            if skip_visualisation and section.endswith("_visualisation"):
                continue
            if (out["consulter"] or {}).get(flag):
                wanted.add(section)

        for section in sorted(wanted):
            if section not in ENDPOINTS:
                raise ValueError(f"Unknown section {section!r}. Known: {sorted(ENDPOINTS)}")
            try:
                out[section] = self._fetch(section, uuid)
            except AvisNotFoundError:
                out[section] = None
        return out

    # -------------------------------------------------------------- internals

    def _fetch(self, section: str, uuid: str) -> dict[str, Any]:
        uuid = extract_uuid(uuid)
        return self._get_json(
            ENDPOINTS[section].format(uuid=uuid),
            not_found=AvisNotFoundError,
            what=f"Avis {uuid} (section {section})",
        )

    def __enter__(self) -> SEAOAvisClient:
        return self
