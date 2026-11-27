"""
SEAO search fields — the id -> label dictionaries behind every criterion of
``/prod/api/recherche``.

The advanced search page (https://seao.gouv.qc.ca/recherche-avancee, chunk
``assets/RechercheAvancee-*.js``) fills its checkboxes, lists and trees from
the anonymous endpoints below. Each one is wrapped here so the ids you pass
to ``SEAOClient.search`` can be looked up (or validated) by name.

    Search param      Endpoint                                              Key
    ----------------  ----------------------------------------------------  -----
    statIds           parameter/avis-statut-recherche                       int id
    tpIds             parameter/types-avis-et-contrat/fr                    int id
    regIds            parameter/get-regions-avis?fetchAll=true              int id
    catIds            parameter/nature-contrat-fusionnee-with-categories    int id
    unIds             Parameter/unspsc-list-by-categories/{catIds}          UNSPSC code
    doSousTpId        Parameter/get-sous-types-organisation-donneur-ouvrage int id
    dte*Frm/dte*To    parameter/get-types-recherche-date-avis               prefix
    selDoIds          recherche/get-donneurs-ouvrage/{text}                 uuid
    selContIds        recherche/get-contractants/{text}                     uuid
                      recherche/get-contractants-neq/{neq}                  uuid

Ids that only appear in result rows:

    statutAvisId           Parameter/get-avis-statut (superset of statIds)
    typeAvisId             same as tpIds
    categorieId            same as catIds
    organisationSousTypeId Parameter/types-donneur-ouvrage
    raisonSuspensionId     parameter/get-raisons-suspension

SEAO's own definition of "open tenders" (home page counters) is returned by
``recherche/get-nombre-avis-par-categorie?typeAggregation=2``; see
``open_tender_criteria``.

Usage:
    from seao_search_fields import SEAOFieldsClient

    with SEAOFieldsClient() as f:
        f.statuses()            # {6: 'Publié', 7: 'Annulé', ...}
        f.notice_types()        # {3: "Avis d’appel d’offres", ...}
        f.all()                 # every static dictionary at once
"""

from __future__ import annotations

from typing import Any, Iterable, Literal

import requests


API_BASE = "https://api.seao.gouv.qc.ca/prod/api"

Lang = Literal["fr", "en"]

# Static lookups: name -> (endpoint path, search parameter it feeds or None).
STATIC_ENDPOINTS: dict[str, tuple[str, str | None]] = {
    "statuses":          ("parameter/avis-statut-recherche", "statIds"),
    "notice_types":      ("parameter/types-avis-et-contrat/fr", "tpIds"),
    "regions":           ("parameter/get-regions-avis?fetchAll=true", "regIds"),
    "natures_categories": ("parameter/nature-contrat-fusionnee-with-categories?fetchAll=true", "catIds"),
    "buyer_subtypes":    ("Parameter/get-sous-types-organisation-donneur-ouvrage", "doSousTpId"),
    "date_types":        ("parameter/get-types-recherche-date-avis", None),
    "all_statuses":      ("Parameter/get-avis-statut", None),
    "buyer_types":       ("Parameter/types-donneur-ouvrage", None),
    "suspension_reasons": ("parameter/get-raisons-suspension", None),
}


class SEAOFieldsClient:
    def __init__(self, timeout: float = 30.0, lang: Lang = "fr"):
        self.timeout = timeout
        self.lang = lang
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

    # ----------------------------------------------------------- raw access

    def raw(self, name: str) -> Any:
        """Unwrapped ``apiData`` of one static lookup (see STATIC_ENDPOINTS)."""
        if name not in STATIC_ENDPOINTS:
            raise ValueError(f"Unknown lookup {name!r}. Known: {sorted(STATIC_ENDPOINTS)}")
        return self._get(STATIC_ENDPOINTS[name][0])

    # ------------------------------------------- dictionaries for search params

    def statuses(self) -> dict[int, str]:
        """``statIds`` — statuses selectable in search (6..12)."""
        return self._by_id(self.raw("statuses"))

    def notice_types(self) -> dict[int, str]:
        """``tpIds`` — notice and contract types (also ``typeAvisId``)."""
        return self._by_id(self.raw("notice_types"))

    def notice_type_sections(self) -> dict[int, str]:
        """``tpIds`` -> ``'AVIS'`` or ``'CONTRAT'``."""
        return {t["id"]: t["section"] for t in self.raw("notice_types")}

    def regions(self) -> dict[int, str]:
        """``regIds`` — 17 administrative regions of Québec + 18 Hors Québec."""
        return self._by_id(self.raw("regions"))

    def categories(self) -> dict[int, str]:
        """``catIds`` — SEAO categories (also ``categorieId`` in results).
        Labels are prefixed with the SEAO code, e.g. ``'G8 - Matériel
        informatique et logiciel'``."""
        out: dict[int, str] = {}
        for nature in self.raw("natures_categories"):
            for c in nature["categories"]:
                out[c["id"]] = f"{c['code']} - {self._label(c)}"
        return out

    def categories_by_nature(self) -> dict[str, dict[int, str]]:
        """``catIds`` grouped under their contract nature (Approvisionnement,
        Services, Travaux de construction, ...), as in the search tree."""
        return {
            self._label(n): {c["id"]: f"{c['code']} - {self._label(c)}" for c in n["categories"]}
            for n in self.raw("natures_categories")
        }

    def buyer_subtypes(self, selectable_only: bool = True) -> dict[int, str]:
        """``doSousTpId`` — buyer (donneur d'ouvrage) categories. Id 2
        (Réseau de l'Éducation) is a group header the UI disables; it is
        dropped unless ``selectable_only=False``."""
        return {
            d["id"]: self._label(d)
            for d in self.raw("buyer_subtypes")
            if not (selectable_only and d.get("disabled"))
        }

    def date_types(self) -> dict[str, str]:
        """Date criteria: param prefix -> label. Append ``Frm``/``To``,
        e.g. ``dtePub`` -> ``dtePubFrm`` / ``dtePubTo``."""
        return {d["searchProp"]: self._label(d) for d in self.raw("date_types")}

    # ------------------------------------------------ result-only dictionaries

    def all_statuses(self) -> dict[int, str]:
        """``statutAvisId`` — every status, incl. internal ones (1..5)."""
        return self._by_id(self.raw("all_statuses"))

    def buyer_types(self) -> dict[int, str]:
        """``organisationSousTypeId`` in result rows."""
        return self._by_id(self.raw("buyer_types"))

    def suspension_reasons(self) -> dict[int, str]:
        """``raisonSuspensionId`` in result rows."""
        return self._by_id(self.raw("suspension_reasons"))

    # ------------------------------------------------------- dynamic lookups

    def unspsc(self, category_ids: Iterable[int], include_ancestors: bool = False) -> dict[int, str]:
        """``unIds`` — UNSPSC codes attached to the given ``catIds``.

        The endpoint also returns ancestor nodes from other categories
        (flag ``d`` = True) so the UI can draw the tree; they are dropped
        unless ``include_ancestors=True``. All 58 categories together are
        ~157,000 codes (~27 MB), so query only what you need.

        Passing a code to ``unIds``: an 8-digit code matches that exact
        node; to match a whole branch, pass its significant prefix (the UI
        strips trailing ``00`` pairs, e.g. ``43000000`` -> ``43``)."""
        ids = ",".join(str(int(i)) for i in category_ids)
        rows = self._get(f"Parameter/unspsc-list-by-categories/{ids}")
        key = "f" if self.lang == "fr" else "e"
        return {r["i"]: r[key] for r in rows if include_ancestors or not r.get("d")}

    def unspsc_tree(self, category_ids: Iterable[int]) -> list[dict[str, Any]]:
        """Raw UNSPSC rows: ``i`` code, ``p`` parent code, ``f``/``e``
        labels, ``c`` category id, ``n`` nature ids, ``d`` ancestor-only."""
        ids = ",".join(str(int(i)) for i in category_ids)
        return self._get(f"Parameter/unspsc-list-by-categories/{ids}")

    def find_buyers(self, text: str) -> dict[str, str]:
        """``selDoIds`` — buyers whose name contains ``text``: uuid -> name.
        Use with ``exactDo=true``."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-donneurs-ouvrage/{text}")}

    def find_contractors(self, text: str) -> dict[str, str]:
        """``selContIds`` — contractors whose name contains ``text``:
        uuid -> name. Use with ``exactCont=true``. Broad terms return large
        payloads (e.g. "bell" is ~0.5 MB)."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-contractants/{text}")}

    def find_contractors_by_neq(self, neq: str) -> dict[str, str]:
        """``selContIds`` — contractors by NEQ (Québec enterprise number)."""
        return {d["uuid"]: d["nom"] for d in self._get(f"recherche/get-contractants-neq/{neq}")}

    def open_tender_criteria(self) -> dict[str, Any]:
        """The criteria SEAO's home page uses for its "avis ouverts" counts
        (``typeAggregation=2``). At the time of writing:
        ``{'statIds': '6', 'tpIds': '2,3,5,6,7,8,10,14,15,17,18,19'}``."""
        data = self._get("recherche/get-nombre-avis-par-categorie?typeAggregation=2")
        crit = data.get("searchAvisCriteriasDto") or {}
        return {k: v for k, v in crit.items() if v not in (None, "", [], False)}

    # ------------------------------------------------------------ all at once

    def all(self) -> dict[str, dict[Any, str]]:
        """Every static dictionary in one dict (UNSPSC and name lookups
        excluded: they need an argument)."""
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
        resp = self._session.get(f"{API_BASE}/{path}", timeout=self.timeout)
        resp.raise_for_status()
        body = resp.json()
        return body.get("apiData", body)

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "SEAOFieldsClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ----------------------------------------------------------------------- demo

if __name__ == "__main__":
    import json

    with SEAOFieldsClient() as f:
        dicts = f.all()
        dicts["openTenderCriteria"] = f.open_tender_criteria()
    print(json.dumps(dicts, ensure_ascii=False, indent=2))
