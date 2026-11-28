"""Client for SEAO's search endpoint (``GET /prod/api/recherche``).

When a user clicks "Rechercher" on https://seao.gouv.qc.ca/recherche-avancee,
the site calls::

    https://api.seao.gouv.qc.ca/prod/api/recherche?<query-string>

The endpoint is anonymous (no token, no cookie) and returns JSON. It is not
documented by SEAO: the parameters below were found by reading the site's
JavaScript bundle and can change without notice.

Query-string parameters:

    Text (each term quoted, space-separated)
        flTxtAllWrds, flTxtAnyWrds, flTxtNoWrds
        flTxtAllWrdsDo                  (buyer name)
        flTxtAllWrdsCntrct, flTxtAllWrdsNeqCntrct   (contractor name / NEQ)

    Id lists (comma-separated)
        statIds   status            catIds   SEAO category
        tpIds     notice type       regIds   delivery region
        unIds     UNSPSC code (a prefix such as 43 matches the branch)
        selDoIds, selContIds        UUIDs of chosen buyers / contractors

    Dates (YYYY-MM-DD or ISO 8601 timestamp)
        dtePubFrm/dtePubTo   publication     dteFermFrm/dteFermTo  closing
        dteCcFrm/dteCcTo     contract award  dteFcFrm/dteFcTo      contract end

    Flags
        exactDo, exactCont, isArchive, searchDoc, ...

Id -> label dictionaries for every field: :mod:`seao_api.clients.fields` and
``docs/reference/search-api.md``.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

from .._http import API_BASE, BaseClient

SEARCH_ENDPOINT = f"{API_BASE}/recherche"

#: Server-side cap on the number of OR'd terms in ``flTxtAnyWrds``: past
#: ~120-140 terms the search engine returns HTTP 500. Long lists are split
#: under it with margin.
MAX_TERMS_PER_REQUEST = 100

#: One search returns at most this many rows (no paging).
MAX_RESULTS_PER_REQUEST = 2000

#: SEAO's own "open tender" filter, as used by its home page counters
#: (``recherche/get-nombre-avis-par-categorie?typeAggregation=2``).
#: :meth:`seao_api.SEAOFieldsClient.open_tender_criteria` returns the live value.
STATUS_PUBLIE = 6
OPEN_TENDER_TYPE_IDS = (2, 3, 5, 6, 7, 8, 10, 14, 15, 17, 18, 19)


class SEAOSearchClient(BaseClient):
    """Search SEAO notices. See :class:`seao_api._http.BaseClient` for the
    constructor arguments (timeout, rate limiter, retries, user agent).

    Example::

        with SEAOSearchClient() as client:
            data = client.open_tenders(regions=[6], any_words=["pompe*"])
        for row in data["results"]:
            print(row["numero"], row["titre"])
    """

    # ------------------------------------------------------------------ search

    def search(
        self,
        any_words: Iterable[str] | None = None,
        all_words: Iterable[str] | None = None,
        no_words: Iterable[str] | None = None,
        statuses: Iterable[int] | None = None,
        categories: Iterable[int] | None = None,
        subcategories: Iterable[int] | None = None,
        types: Iterable[int] | None = None,
        regions: Iterable[int] | None = None,
        date_pub_from: str | None = None,
        date_pub_to: str | None = None,
        date_ferm_from: str | None = None,
        date_ferm_to: str | None = None,
        search_in_documents: bool = False,
        buyer_ids: Iterable[str] | None = None,
        contractor_ids: Iterable[str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run one search call and return the ``apiData`` block of the
        response: ``total``, ``results``, ``depassementLimitResultats``, ...

        Args:
            any_words / all_words / no_words: keywords. Each term is quoted
                (exact phrase) unless it already is or contains ``*``.
            statuses, categories, subcategories, types, regions: id lists
                (``statIds``, ``catIds``, ``unIds``, ``tpIds``, ``regIds``).
            date_pub_from / date_pub_to / date_ferm_from / date_ferm_to:
                publication and closing date ranges.
            search_in_documents: send ``searchDoc=true``, so keywords also
                match the text of the tender documents. SEAO hides this
                option on its website for users without a subscription; it
                may stop working at any time.
            buyer_ids / contractor_ids: UUIDs from
                :meth:`SEAOFieldsClient.find_buyers` / ``find_contractors``,
                sent as ``selDoIds`` + ``exactDo=true`` / ``selContIds`` +
                ``exactCont=true``.
            extra: any other query parameter, sent as is (lists are
                comma-joined and booleans sent as ``true``/``false``).

        At most 2,000 rows are returned. When the cap is hit,
        ``depassementLimitResultats`` is true and the result is incomplete.
        """
        params: dict[str, Any] = {}
        if any_words:
            params["flTxtAnyWrds"] = self._format_words(any_words)
        if all_words:
            params["flTxtAllWrds"] = self._format_words(all_words)
        if no_words:
            params["flTxtNoWrds"] = self._format_words(no_words)
        if statuses:
            params["statIds"] = self._format_ids(statuses)
        if categories:
            params["catIds"] = self._format_ids(categories)
        if subcategories:
            params["unIds"] = self._format_ids(subcategories)
        if types:
            params["tpIds"] = self._format_ids(types)
        if regions:
            params["regIds"] = self._format_ids(regions)
        if date_pub_from:
            params["dtePubFrm"] = date_pub_from
        if date_pub_to:
            params["dtePubTo"] = date_pub_to
        if date_ferm_from:
            params["dteFermFrm"] = date_ferm_from
        if date_ferm_to:
            params["dteFermTo"] = date_ferm_to
        if search_in_documents:
            params["searchDoc"] = "true"
        if buyer_ids:
            params["selDoIds"] = self._format_uuids(buyer_ids)
            params["exactDo"] = "true"
        if contractor_ids:
            params["selContIds"] = self._format_uuids(contractor_ids)
            params["exactCont"] = "true"
        if extra:
            params.update({k: self._format_extra(v) for k, v in extra.items()})
        return self._get_json(SEARCH_ENDPOINT, params=params, what="search")

    def search_chunked(
        self,
        any_words: Iterable[str] | None = None,
        chunk_size: int = MAX_TERMS_PER_REQUEST,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Same as :meth:`search`, but splits ``any_words`` into batches of
        ``chunk_size`` (the API rejects more than ~130 OR'd terms), runs one
        request per batch and merges the rows, deduplicated by ``uuid``.

        The merged result adds ``_chunkCount`` (requests made) and
        ``_batchTotals`` (server total of each batch). ``total`` is the
        number of unique rows returned; when ``depassementLimitResultats`` is
        true it is a lower bound.
        """
        words = list(any_words or [])
        if len(words) <= chunk_size:
            return self.search(any_words=words or None, **kwargs)

        chunks = [words[i : i + chunk_size] for i in range(0, len(words), chunk_size)]
        merged: dict[Any, dict[str, Any]] = {}
        capped = False
        batch_totals: list[int] = []
        last_payload: dict[str, Any] = {}
        for chunk in chunks:
            page = self.search(any_words=chunk, **kwargs)
            last_payload = page
            for item in page.get("results") or []:
                key = item.get("uuid") or item.get("id")
                if key is not None and key not in merged:
                    merged[key] = item
            batch_totals.append(int(page.get("total") or 0))
            capped = capped or bool(page.get("depassementLimitResultats"))

        results = sorted(
            merged.values(), key=lambda r: r.get("datePublicationUtc") or "", reverse=True
        )
        return {
            # The other keys are UI flags that do not depend on the keywords.
            **last_payload,
            "results": results,
            "total": len(merged),
            "depassementLimitResultats": capped,
            "_chunkCount": len(chunks),
            "_batchTotals": batch_totals,
        }

    def open_tenders(
        self,
        open_on: str | None = None,
        all_types: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Open tenders, as SEAO's home page defines them: status Publié
        (``statIds=6``) and the public notice types in
        :data:`OPEN_TENDER_TYPE_IDS`. With no other criteria this returns
        every open notice in one call (under the 2,000-row cap so far).

        Args:
            open_on: ``YYYY-MM-DD`` (default: today). Sets ``dteFermFrm`` to
                drop published notices whose closing date has passed. Pass
                ``""`` to keep them.
            all_types: drop the notice-type filter (adds invitations,
                normative documents, ...).
            **kwargs: any :meth:`search` argument (keywords, regions,
                categories, ...). Long keyword lists are split automatically.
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
        Terms already quoted are kept as is. Terms containing ``*`` are sent
        unquoted: the API ignores the wildcard inside quotes."""
        if isinstance(words, str):
            words = [words]

        def quoted(w: str) -> str:
            w = w.strip()
            if not w:
                return ""
            if (w.startswith('"') and w.endswith('"')) or "*" in w:
                return w
            return f'"{w}"'

        return " ".join(filter(None, (quoted(w) for w in words)))

    @staticmethod
    def _format_ids(ids: Iterable[int]) -> str:
        if isinstance(ids, (int, str)):
            ids = [ids]  # type: ignore[list-item]
        return ",".join(str(int(i)) for i in ids)

    @staticmethod
    def _format_uuids(uuids: Iterable[str]) -> str:
        """UUID lists (selDoIds, selContIds): comma-joined, never cast."""
        if isinstance(uuids, str):
            uuids = [uuids]
        return ",".join(str(u).strip() for u in uuids if str(u).strip())

    @staticmethod
    def _format_extra(value: Any) -> Any:
        """Comma-join list values (``requests`` would otherwise repeat the
        key: ``a=1&a=2``) and send booleans as ``true``/``false``."""
        if isinstance(value, (list, tuple, set)):
            return ",".join(str(v) for v in value)
        if isinstance(value, bool):
            return "true" if value else "false"
        return value

    def __enter__(self) -> SEAOSearchClient:
        return self
