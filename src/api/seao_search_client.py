"""
SEAO API client — calls the public search endpoint directly.

When the user clicks "Rechercher" on https://seao.gouv.qc.ca/recherche-avancee,
the SPA fires a GET against:

    https://api.seao.gouv.qc.ca/prod/api/recherche?<query-string>

This endpoint is anonymous (no Bearer token, no cookies) and returns JSON.
There's no need for a headless browser; a plain HTTP client works.

Query-string conventions (reverse-engineered from the prod JS bundle
`assets/index-*.js`, payload literal `ag = {...}`):

    Text fields (strings; words quoted with " " and space-separated)
        flTxtAllWrds, flTxtAnyWrds, flTxtNoWrds
        flTxtAllWrdsDo                  (donneur d'ouvrage)
        flTxtAllWrdsCntrct,
        flTxtAllWrdsNeqCntrct           (contractant / NEQ contractant)

    ID lists (comma-separated in the URL)
        statIds                         (statut, e.g. 6 = Publié)
        catIds                          (catégories SEAO: G1..G31, S1..S19, C01..C03, ...)
        tpIds                           (types d'avis)
        regIds                          (régions)
        unIds                           (codes UNSPSC; a prefix such as 43 matches the branch)
        selDoIds, selContIds            (UUIDs of chosen donneurs / contractants)

    Id -> label dictionaries for every field: see seao_search_fields.py and
    docs/seao_search_api.md.

    Dates (YYYY-MM-DD or full ISO 8601 timestamp, e.g. 2026-11-27T12:00:00Z)
        dtePubFrm/dtePubTo              (date publication)
        dteFermFrm/dteFermTo            (date fermeture)
        dteCcFrm/dteCcTo                (contrat conclu)
        dteFcFrm/dteFcTo                (date fin contrat)
        dtePubCcFrm/dtePubCcTo          (publication contrat conclu)

    Flags / scalars
        exactDo, exactCont              (bool)
        doSousTpId, doId                (int)
        isArchive, searchDoc            (bool)
        doAffilieSanteQuebec, doAutresOrganismesRsss   (bool)

Status reference (GET /prod/api/parameter/avis-statut-recherche):
    6  Publié                      9  En attente de conclusion du contrat
    7  Annulé                     10  Contrat conclu
    8  En attente des résultats   11  Liste disponible
                                  12  Terminé
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Optional

import requests


API_BASE = "https://api.seao.gouv.qc.ca/prod/api"
SEARCH_ENDPOINT = f"{API_BASE}/recherche"

# Server-side cap on the number of OR'd terms in `flTxtAnyWrds`. Bisecting
# against prod (2026-06) put the limit between 120 and 140 — past that the
# search engine returns 500. We chunk under it with margin.
MAX_TERMS_PER_REQUEST = 100

# SEAO's own "open tender" filter, as used by the home page counters
# (GET recherche/get-nombre-avis-par-categorie?typeAggregation=2, checked
# 2026-11-27). SEAOFieldsClient.open_tender_criteria() returns the live value.
STATUS_PUBLIE = 6
OPEN_TENDER_TYPE_IDS = (2, 3, 5, 6, 7, 8, 10, 14, 15, 17, 18, 19)


class SEAOClient:
    def __init__(self, timeout: float = 30.0):
        self.timeout = timeout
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

    # ------------------------------------------------------------------ search

    def search(
        self,
        any_words: Optional[Iterable[str]] = None,
        all_words: Optional[Iterable[str]] = None,
        no_words: Optional[Iterable[str]] = None,
        statuses: Optional[Iterable[int]] = None,
        categories: Optional[Iterable[int]] = None,
        subcategories: Optional[Iterable[int]] = None,
        types: Optional[Iterable[int]] = None,
        regions: Optional[Iterable[int]] = None,
        date_pub_from: Optional[str] = None,
        date_pub_to: Optional[str] = None,
        date_ferm_from: Optional[str] = None,
        date_ferm_to: Optional[str] = None,
        search_in_documents: bool = False,
        buyer_ids: Optional[Iterable[str]] = None,
        contractor_ids: Optional[Iterable[str]] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Run a single search call. Returns the parsed `apiData` block from
        the JSON response (which contains ``total``, ``results``, etc.).

        ``search_in_documents=True`` sends ``searchDoc=true``: keywords are
        also matched against the text of the tender documents.

        ``buyer_ids`` / ``contractor_ids`` are UUIDs (from
        ``SEAOFieldsClient.find_buyers`` / ``find_contractors``); they are
        sent as ``selDoIds`` + ``exactDo=true`` / ``selContIds`` +
        ``exactCont=true``. The UUIDs alone are enough. The site also sends
        the name text (``flTxtAllWrdsDo`` / ``flTxtAllWrdsCntrct``), but the
        API applies it as an extra whole-word filter: ``flTxtAllWrdsDo=hydro``
        plus the Hydro-Québec UUID returns 0 rows.

        Pass ``extra`` to override or add any other query parameter
        directly. List or tuple values in ``extra`` are comma-joined, as the
        SEAO site does.
        """
        params: dict[str, Any] = {}
        if any_words: params["flTxtAnyWrds"] = self._format_words(any_words)
        if all_words: params["flTxtAllWrds"] = self._format_words(all_words)
        if no_words:  params["flTxtNoWrds"] = self._format_words(no_words)
        if statuses:  params["statIds"] = self._format_ids(statuses)
        if categories: params["catIds"] = self._format_ids(categories)
        if subcategories: params["unIds"] = self._format_ids(subcategories)
        if types:      params["tpIds"] = self._format_ids(types)
        if regions:    params["regIds"] = self._format_ids(regions)
        if date_pub_from: params["dtePubFrm"] = date_pub_from
        if date_pub_to:   params["dtePubTo"] = date_pub_to
        if date_ferm_from: params["dteFermFrm"] = date_ferm_from
        if date_ferm_to:   params["dteFermTo"] = date_ferm_to
        if search_in_documents: params["searchDoc"] = "true"
        if buyer_ids:
            params["selDoIds"] = self._format_uuids(buyer_ids)
            params["exactDo"] = "true"
        if contractor_ids:
            params["selContIds"] = self._format_uuids(contractor_ids)
            params["exactCont"] = "true"
        if extra:
            params.update({k: self._format_extra(v) for k, v in extra.items()})

        resp = self._session.get(SEARCH_ENDPOINT, params=params, timeout=self.timeout)
        resp.raise_for_status()
        body = resp.json()
        return body.get("apiData", body)

    def search_chunked(
        self,
        any_words: Iterable[str]=None,
        chunk_size: int = MAX_TERMS_PER_REQUEST,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Same as ``search`` but splits ``any_words`` into batches of
        ``chunk_size`` (the API rejects > ~130 OR'd terms with HTTP 500),
        runs one request per batch, and merges results deduplicated by
        ``uuid``. All other criteria (no_words, statuses, dates, ...) are
        forwarded to every sub-request."""
        if not any_words:
            return self.search(**kwargs)


        words = list(any_words)
        if len(words) <= chunk_size:
            return self.search(any_words=words or None, **kwargs)

        chunks = [words[i : i + chunk_size] for i in range(0, len(words), chunk_size)]
        merged: dict[Any, dict[str, Any]] = {}
        depassement = False
        batch_totals: list[int] = []
        last_payload: dict[str, Any] = {}
        for chunk in chunks:
            page = self.search(any_words=chunk, **kwargs)
            last_payload = page
            for item in page.get("results", []) or []:
                key = item.get("uuid") or item.get("id")
                if key is not None and key not in merged:
                    merged[key] = item
            batch_totals.append(int(page.get("total") or 0))
            depassement = depassement or bool(page.get("depassementLimitResultats"))

        # Keep the newest-first order of a single (uncapped) response.
        results = sorted(
            merged.values(),
            key=lambda r: r.get("datePublicationUtc") or "",
            reverse=True,
        )
        return {
            # The other keys (peutCommander, extractionsPersonnalisees, ...)
            # are UI flags that do not depend on the keywords, so one batch's
            # values stand for all.
            **last_payload,
            "results": results,
            # Unique rows actually returned. When depassementLimitResultats is
            # True this is a lower bound: compare with _batchTotals, the
            # server-side total of each batch.
            "total": len(merged),
            "depassementLimitResultats": depassement,
            "_chunkCount": len(chunks),
            "_batchTotals": batch_totals,
        }

    def open_tenders(
        self,
        open_on: Optional[str] = None,
        all_types: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Open tenders, as SEAO's home page defines them: status Publié
        (``statIds=6``) and the public notice types in
        ``OPEN_TENDER_TYPE_IDS``. With no other criteria this returns every
        open notice in one call (~1,650 on 2026-11-27, under the 2,000-row
        cap).

        ``open_on`` (``YYYY-MM-DD``, default today) sets ``dteFermFrm`` to
        drop published notices whose closing date has already passed; pass
        ``open_on=""`` to keep them. ``all_types=True`` drops the type
        filter (adds invitations, normative documents, ...).

        Other arguments go to ``search_chunked`` (and so to ``search``):
        keywords, ``search_in_documents``, ``regions``, ``categories``, ...
        """
        if open_on is None:
            open_on = date.today().isoformat()
        kwargs.setdefault("statuses", [STATUS_PUBLIE])
        if not all_types:
            kwargs.setdefault("types", OPEN_TENDER_TYPE_IDS)
        if open_on:
            kwargs.setdefault("date_ferm_from", open_on)
        return self.search_chunked(**kwargs)

    # ------------------------------------------------------------- formatters

    @staticmethod
    def _format_words(words: Iterable[str]) -> str:
        """Replicate the SEAO UI convention: each term wrapped in double
        quotes, space-separated. ``['cyber', 'SIEM']`` -> ``'"cyber" "SIEM"'``.
        Terms that are already quoted are kept as-is. Terms containing ``*``
        are sent unquoted: the API ignores the wildcard inside quotes
        (``"pomp*"`` -> 0 rows, ``pomp*`` -> 48)."""
        def quoted(w: str) -> str:
            w = w.strip()
            if not w:
                return ""
            if w.startswith('"') and w.endswith('"'):
                return w
            if "*" in w:
                return w
            return f'"{w}"'
        return " ".join(filter(None, (quoted(w) for w in words)))

    @staticmethod
    def _format_ids(ids: Iterable[int]) -> str:
        return ",".join(str(int(i)) for i in ids)

    @staticmethod
    def _format_uuids(uuids: Iterable[str]) -> str:
        """UUID lists (selDoIds, selContIds): comma-joined, never cast."""
        if isinstance(uuids, str):
            uuids = [uuids]
        return ",".join(str(u).strip() for u in uuids if str(u).strip())

    @staticmethod
    def _format_extra(value: Any) -> Any:
        """Comma-join list values in ``extra`` (``requests`` would otherwise
        repeat the key: ``a=1&a=2``) and send booleans as ``true``/``false``."""
        if isinstance(value, (list, tuple, set)):
            return ",".join(str(v) for v in value)
        if isinstance(value, bool):
            return "true" if value else "false"
        return value

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "SEAOClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ----------------------------------------------------------------------- demo

if __name__ == "__main__":
    import json

    from SEAO_SEARCH_CONFIG import KEYWORDS_ON, KEYWORDS_OFF, STATUS

    with SEAOClient() as client:
        data = client.search_chunked(
            any_words=KEYWORDS_ON,
            no_words=KEYWORDS_OFF,
            statuses=[STATUS],
        )

    results = data.get("results", [])
    print(f"Total unique : {data.get('total')}  "
          f"(en {data.get('_chunkCount', 1)} requête(s))")
    if data.get("depassementLimitResultats"):
        print("Limite de résultats dépassée sur au moins un sous-appel — "
              "affinez les critères ou réduisez chunk_size.")
    print()
    for r in results[:5]:
        print(f"- [{r.get('numero')}] {r.get('titre')}")
        print(f"    Donneur : {r.get('nomDonneurOuvrage')}")
        print(f"    Publié  : {r.get('datePublicationUtc')}   Fermeture : {r.get('dateFermetureUtc')}")
        print()

    # Persist full payload for inspection.
    out = "seao_last_search.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Réponse complète écrite dans {out}")
