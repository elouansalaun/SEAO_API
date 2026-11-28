"""The id -> label dictionaries behind every criterion of SEAO's search.

SEAO's advanced search page fills its checkboxes, lists and trees from the
anonymous endpoints below. Each one is wrapped here, so the ids passed to
:meth:`SEAOSearchClient.search` can be looked up (or checked) by name.

    Search param   Method                         Endpoint (/prod/api/...)
    -------------  -----------------------------  -----------------------------------------------
    statIds        statuses()                     parameter/avis-statut-recherche
    tpIds          notice_types()                 parameter/types-avis-et-contrat/fr
    regIds         regions()                      parameter/get-regions-avis?fetchAll=true
    catIds         categories()                   parameter/nature-contrat-fusionnee-with-categories
    unIds          unspsc(cat_ids)                Parameter/unspsc-list-by-categories/{catIds}
    doSousTpId     buyer_subtypes()               Parameter/get-sous-types-organisation-donneur-ouvrage
    dte*Frm/To     date_types()                   parameter/get-types-recherche-date-avis
    selDoIds       find_buyers(text)              recherche/get-donneurs-ouvrage/{text}
    selContIds     find_contractors(text)         recherche/get-contractants/{text}
                   find_contractors_by_neq(neq)   recherche/get-contractants-neq/{neq}

Ids that only appear in result rows: ``statutAvisId`` (:meth:`all_statuses`),
``organisationSousTypeId`` (:meth:`buyer_types`), ``raisonSuspensionId``
(:meth:`suspension_reasons`).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal
from urllib.parse import quote

from .._http import API_BASE, BaseClient, RateLimiter

Lang = Literal["fr", "en"]

#: Static lookups: name -> (endpoint path, search parameter it feeds or None).
STATIC_ENDPOINTS: dict[str, tuple[str, str | None]] = {
    "statuses": ("parameter/avis-statut-recherche", "statIds"),
    "notice_types": ("parameter/types-avis-et-contrat/fr", "tpIds"),
    "regions": ("parameter/get-regions-avis?fetchAll=true", "regIds"),
    "natures_categories":
        ("parameter/nature-contrat-fusionnee-with-categories?fetchAll=true", "catIds"),
    "buyer_subtypes": ("Parameter/get-sous-types-organisation-donneur-ouvrage", "doSousTpId"),
    "date_types": ("parameter/get-types-recherche-date-avis", None),
    "all_statuses": ("Parameter/get-avis-statut", None),
    "buyer_types": ("Parameter/types-donneur-ouvrage", None),
    "suspension_reasons": ("parameter/get-raisons-suspension", None),
}


class SEAOFieldsClient(BaseClient):
    """Look up the codes used by SEAO's search and result rows.

    Args:
        lang: ``"fr"`` (default) or ``"en"`` labels.
        Other arguments: see :class:`seao_api._http.BaseClient`.

    Example::

        with SEAOFieldsClient() as f:
            f.statuses()          # {6: 'Publié', 7: 'Annulé', ...}
            f.regions()           # {1: 'Bas-Saint-Laurent', ..., 6: 'Montréal', ...}
            f.find_buyers("hydro")
    """

    def __init__(
        self,
        timeout: float | None = None,
        lang: Lang = "fr",
        rate_limiter: RateLimiter | None = None,
        max_retries: int = 5,
        backoff: float = 30.0,
        user_agent: str | None = None,
    ):
        super().__init__(timeout, rate_limiter, max_retries, backoff, user_agent)
        if lang not in ("fr", "en"):
            raise ValueError("lang must be 'fr' or 'en'")
        self.lang = lang

    # ----------------------------------------------------------- raw access

    def raw(self, name: str) -> Any:
        """Unwrapped ``apiData`` of one static lookup (see :data:`STATIC_ENDPOINTS`)."""
        if name not in STATIC_ENDPOINTS:
            raise ValueError(f"Unknown lookup {name!r}. Known: {sorted(STATIC_ENDPOINTS)}")
        return self._get(STATIC_ENDPOINTS[name][0])

    # ------------------------------------------- dictionaries for search params

    def statuses(self) -> dict[int, str]:
        """``statIds``: statuses selectable in the search."""
        return self._by_id(self.raw("statuses"))

    def notice_types(self) -> dict[int, str]:
        """``tpIds``: notice and contract types (also ``typeAvisId`` in results)."""
        return self._by_id(self.raw("notice_types"))

    def notice_type_sections(self) -> dict[int, str]:
        """``tpIds`` -> ``'AVIS'`` (call for tenders, notice) or ``'CONTRAT'`` (awarded contract)."""
        return {t["id"]: t["section"] for t in self.raw("notice_types")}

    def regions(self) -> dict[int, str]:
        """``regIds``: the administrative regions of Québec, plus "Hors Québec"."""
        return self._by_id(self.raw("regions"))

    def categories(self) -> dict[int, str]:
        """``catIds``: SEAO categories (also ``categorieId`` in results),
        labelled ``'<code> - <name>'``, e.g. ``'G8 - Matériel informatique et logiciel'``."""
        out: dict[int, str] = {}
        for nature in self.raw("natures_categories"):
            for c in nature["categories"]:
                out[c["id"]] = f"{c['code']} - {self._label(c)}"
        return out

    def categories_by_nature(self) -> dict[str, dict[int, str]]:
        """``catIds`` grouped under their contract nature (goods, services,
        construction, ...), as in the search tree."""
        return {
            self._label(n): {c["id"]: f"{c['code']} - {self._label(c)}" for c in n["categories"]}
            for n in self.raw("natures_categories")
        }

    def buyer_subtypes(self, selectable_only: bool = True) -> dict[int, str]:
        """``doSousTpId``: buyer categories. Group headers the website
        disables are dropped unless ``selectable_only=False``."""
        return {
            d["id"]: self._label(d)
            for d in self.raw("buyer_subtypes")
            if not (selectable_only and d.get("disabled"))
        }

    def date_types(self) -> dict[str, str]:
        """Date criteria: parameter prefix -> label. Append ``Frm``/``To``,
        e.g. ``dtePub`` -> ``dtePubFrm`` / ``dtePubTo``."""
        return {d["searchProp"]: self._label(d) for d in self.raw("date_types")}

    # ------------------------------------------------ result-only dictionaries

    def all_statuses(self) -> dict[int, str]:
        """``statutAvisId``: every status, including internal ones."""
        return self._by_id(self.raw("all_statuses"))

    def buyer_types(self) -> dict[int, str]:
        """``organisationSousTypeId`` in result rows."""
        return self._by_id(self.raw("buyer_types"))

    def suspension_reasons(self) -> dict[int, str]:
        """``raisonSuspensionId`` in result rows."""
        return self._by_id(self.raw("suspension_reasons"))

    # ------------------------------------------------------- dynamic lookups

    def unspsc(self, category_ids: Iterable[int], include_ancestors: bool = False) -> dict[int, str]:
        """``unIds``: UNSPSC codes attached to the given ``catIds``.

        The endpoint also returns ancestor nodes from other categories so the
        website can draw the tree; they are dropped unless
        ``include_ancestors=True``. All categories together are a very large
        payload (tens of MB): query only what you need.

        To match a whole branch in a search, pass its significant prefix
        (the website strips trailing ``00`` pairs: ``43000000`` -> ``43``).
        """
        rows = self.unspsc_tree(category_ids)
        key = "f" if self.lang == "fr" else "e"
        return {r["i"]: r[key] for r in rows if include_ancestors or not r.get("d")}

    def unspsc_tree(self, category_ids: Iterable[int]) -> list[dict[str, Any]]:
        """Raw UNSPSC rows: ``i`` code, ``p`` parent code, ``f``/``e`` labels,
        ``c`` category id, ``n`` nature ids, ``d`` ancestor-only flag."""
        ids = ",".join(str(int(i)) for i in category_ids)
        return self._get(f"Parameter/unspsc-list-by-categories/{ids}")

    def find_buyers(self, text: str) -> dict[str, str]:
        """``selDoIds``: buyers whose name contains ``text``, as ``{uuid: name}``."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-donneurs-ouvrage/{_q(text)}")}

    def find_contractors(self, text: str) -> dict[str, str]:
        """``selContIds``: contractors whose name contains ``text``, as
        ``{uuid: name}``. Broad terms return large payloads."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-contractants/{_q(text)}")}

    def find_contractors_by_neq(self, neq: str) -> dict[str, str]:
        """``selContIds``: contractors by NEQ (Québec enterprise number)."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-contractants-neq/{_q(neq)}")}

    def open_tender_criteria(self) -> dict[str, Any]:
        """The criteria SEAO's home page uses for its "open notices" counters
        (``typeAggregation=2``), e.g. ``{'statIds': '6', 'tpIds': '2,3,5,...'}``."""
        data = self._get("recherche/get-nombre-avis-par-categorie?typeAggregation=2")
        crit = data.get("searchAvisCriteriasDto") or {}
        return {k: v for k, v in crit.items() if v not in (None, "", [], False)}

    # ------------------------------------------------------------ all at once

    def all(self) -> dict[str, dict[Any, str]]:
        """Every static dictionary, keyed by parameter name (UNSPSC and name
        lookups excluded: they need an argument)."""
        return {
            "statIds": self.statuses(),
            "tpIds": self.notice_types(),
            "regIds": self.regions(),
            "catIds": self.categories(),
            "doSousTpId": self.buyer_subtypes(),
            "dateTypes": self.date_types(),
            "statutAvisId": self.all_statuses(),
            "organisationSousTypeId": self.buyer_types(),
            "raisonSuspensionId": self.suspension_reasons(),
        }

    # -------------------------------------------------------------- internals

    def _label(self, row: dict[str, Any]) -> str:
        return row.get("descriptionFr" if self.lang == "fr" else "descriptionEn") or ""

    def _by_id(self, rows: list[dict[str, Any]]) -> dict[int, str]:
        return {r["id"]: self._label(r) for r in rows}

    def _get(self, path: str) -> Any:
        return self._get_json(f"{API_BASE}/{path}", what=path)

    def __enter__(self) -> SEAOFieldsClient:
        return self


def _q(text: str) -> str:
    """Quote a value used as a URL path segment (spaces, slashes, accents)."""
    return quote(str(text).strip(), safe="")
