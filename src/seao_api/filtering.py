"""Filter the open-data DataFrame on nested OCDS fields.

The nested columns of the open-data database (``tender``, ``buyer``, ``parties``,
``awards``, ``contracts``, ...) are JSON strings. A field is named by a dotted
path whose first part is the column, e.g. ``tender.items.classification.id``:
the ``id`` of the ``classification`` dict inside each element of ``items``
inside ``tender``. Lists are traversed automatically, so a path can give
several values; a row matches when **any** of them matches.

Example::

    filter_tenders(df, item_description_contains=["ordure"])
    filter_tenders(df, {"tender.items.classification.id": {"startswith": "7612"}})
    filter_tenders(df, tender__procurementMethod="open", award_amount_min=100_000)
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from typing import Any

import numpy as np
import pandas as pd

# Short names for common paths, usable as keyword arguments.
SHORTCUTS: dict[str, str] = {
    "title": "tender.title",
    "tender_id": "tender.id",
    "tender_status": "tender.status",
    "item_id": "tender.items.id",
    "item_description": "tender.items.description",
    "classification_id": "tender.items.classification.id",
    "classification_description": "tender.items.classification.description",
    "procurement_method": "tender.procurementMethod",
    "procurement_method_details": "tender.procurementMethodDetails",
    "main_category": "tender.mainProcurementCategory",
    "additional_category": "tender.additionalProcurementCategories",
    "tender_start": "tender.tenderPeriod.startDate",
    "tender_end": "tender.tenderPeriod.endDate",
    "tenderer": "tender.tenderers.name",
    "buyer": "buyer.name",
    "buyer_id": "buyer.id",
    "supplier": "awards.suppliers.name",
    "supplier_id": "awards.suppliers.id",
    "award_amount": "awards.value.amount",
    "award_date": "awards.date",
    "contract_amount": "contracts.value.amount",
}

# Keyword suffix -> operator, e.g. ``title_contains=...``.
SUFFIXES = ("contains", "startswith", "regex", "in", "min", "max", "exists")

# Top-level columns of the open-data database, usable with a suffix
# (``date_min=...``, ``awards_exists=False``).
TOP_LEVEL_COLUMNS = frozenset({
    "ocid", "id", "date", "language", "initiationType", "tag",
    "parties", "buyer", "tender", "bids", "awards", "contracts", "relatedProcesses",
    "extra", "source_file", "source_resource_id", "source_published",
})


def _normalize(value: Any) -> Any:
    """Casefold and strip accents from strings so "Ménagères" matches "menagere"."""
    if not isinstance(value, str):
        return value
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).strip()


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set, np.ndarray)):
        return list(value)
    return [value]


def _parse(cell: Any) -> Any:
    """Decode a JSON string cell; leave other values (lists, numbers, ...) as is."""
    if isinstance(cell, str) and cell[:1] in ("{", "["):
        try:
            return json.loads(cell)
        except ValueError:
            return cell
    if isinstance(cell, np.ndarray):
        return cell.tolist()
    if cell is None or (isinstance(cell, float) and np.isnan(cell)):
        return None
    return cell


def get_path(obj: Any, keys: Iterable[str]) -> list:
    """Every value at ``keys`` inside ``obj``, going through lists."""
    current = [obj]
    for key in keys:
        nxt = []
        for node in current:
            for elem in _as_list(node):
                if isinstance(elem, dict) and key in elem:
                    nxt.append(elem[key])
        current = nxt
    # Flatten a final list value (e.g. additionalProcurementCategories).
    out = []
    for value in current:
        out.extend(v for v in _as_list(value) if v is not None)
    return out


def _to_number_or_date(value: Any) -> Any:
    """Make min/max comparable: numbers stay numbers, strings become timestamps."""
    if isinstance(value, (int, float, np.number)) and not isinstance(value, bool):
        return float(value)
    try:
        ts = pd.Timestamp(value)
    except (ValueError, TypeError):
        return None
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts


def _make_test(condition: Any) -> Callable[[list], bool]:
    """Turn a condition into a function: list of values at the path -> bool.

    Conditions:
      - callable: ``f(value) -> bool``, true if any value passes
      - dict of operators: ``contains``, ``startswith``, ``regex``, ``in``,
        ``eq``, ``min``, ``max``, ``exists``; all operators must hold
      - list/tuple/set: equal to any of them
      - anything else: equality
    Strings are compared without case or accents.
    """
    if callable(condition):
        return lambda values: any(condition(v) for v in values)

    if not isinstance(condition, dict):
        if isinstance(condition, (list, tuple, set)):
            condition = {"in": condition}
        else:
            condition = {"eq": condition}

    tests: list[Callable[[list], bool]] = []
    for op, arg in condition.items():
        if op in ("eq", "in"):
            wanted = {_normalize(a) for a in _as_list(arg)}
            tests.append(lambda vs, w=wanted: any(_normalize(v) in w for v in vs))
        elif op == "contains":
            needles = [_normalize(a) for a in _as_list(arg)]
            tests.append(
                lambda vs, n=needles: any(
                    isinstance(v, str) and any(x in _normalize(v) for x in n) for v in vs
                )
            )
        elif op == "startswith":
            prefixes = tuple(_normalize(str(a)) for a in _as_list(arg))
            tests.append(
                lambda vs, p=prefixes: any(_normalize(str(v)).startswith(p) for v in vs)
            )
        elif op == "regex":
            patterns = [re.compile(a, re.IGNORECASE) for a in _as_list(arg)]
            tests.append(
                lambda vs, ps=patterns: any(
                    isinstance(v, str) and any(p.search(v) for p in ps) for v in vs
                )
            )
        elif op in ("min", "max"):
            bound = _to_number_or_date(arg)
            if bound is None:
                raise ValueError(f"{op}={arg!r} is neither a number nor a date")

            def test(vs, b=bound, op=op):
                for v in vs:
                    x = _to_number_or_date(v)
                    if x is None or type(x) is not type(b):
                        continue
                    if (x >= b) if op == "min" else (x <= b):
                        return True
                return False

            tests.append(test)
        elif op == "exists":
            tests.append(lambda vs, want=bool(arg): bool(vs) == want)
        else:
            raise ValueError(f"Unknown operator {op!r}")

    return lambda values: all(t(values) for t in tests)


def _parse_kwarg(name: str) -> tuple[str, str | None]:
    """``item_description_contains`` -> ("tender.items.description", "contains")."""
    op = None
    for suffix in SUFFIXES:
        if name.endswith("_" + suffix):
            base = name[: -len(suffix) - 1]
            if base in SHORTCUTS or "__" in base or base in TOP_LEVEL_COLUMNS:
                name, op = base, suffix
                break
    path = SHORTCUTS.get(name, name.replace("__", "."))
    return path, op


def columns_needed(filters: Mapping[str, Any] | None = None, **kwargs: Any) -> set[str]:
    """The top-level columns that ``filter_tenders(df, filters, **kwargs)``
    reads, so a large Parquet file can be loaded with only those columns::

        cols = columns_needed(title_contains="pompe", award_amount_min=1e5)
        # {'tender', 'awards'}
    """
    paths = list((filters or {}).keys()) + [_parse_kwarg(name)[0] for name in kwargs]
    return {path.split(".", 1)[0] for path in paths}


def filter_tenders(
    df: pd.DataFrame,
    filters: Mapping[str, Any] | None = None,
    *,
    match: str = "all",
    **kwargs: Any,
) -> pd.DataFrame:
    """Return the rows of ``df`` whose nested fields match the filters.

    Args:
        df: DataFrame of the open-data database (JSON string columns),
            e.g. from :func:`seao_api.read_opendata`. Decoded objects
            (dicts and lists) work too.
        filters: ``{dotted_path: condition}``, e.g.
            ``{"tender.items.classification.id": ["47131832", "42181713"]}``.
            See ``_make_test`` for the condition forms.
        match: ``"all"`` (every filter must hold) or ``"any"`` (at least one).
        **kwargs: same as ``filters`` but as keywords. The name is a shortcut
            from ``SHORTCUTS`` or a path with ``__`` instead of dots
            (``tender__items__classification__id``), optionally followed by an
            operator suffix: ``_contains``, ``_startswith``, ``_regex``,
            ``_in``, ``_min``, ``_max``, ``_exists``.

    Examples:
        filter_tenders(df, item_description_contains=["ordure"])
        filter_tenders(df, classification_id_startswith="7612", buyer_contains="Laval")
        filter_tenders(df, award_amount_min=100_000, tender_start_min="2025-01-01")
        filter_tenders(df, {"parties.roles": "supplier", "tender.lots": {"exists": True}})
    """
    if match not in ("all", "any"):
        raise ValueError("match must be 'all' or 'any'")

    conditions: list[tuple[list[str], Callable[[list], bool]]] = []
    for path, cond in (filters or {}).items():
        conditions.append((path.split("."), _make_test(cond)))
    for name, cond in kwargs.items():
        path, op = _parse_kwarg(name)
        if op is not None:
            cond = {op: cond}
        conditions.append((path.split("."), _make_test(cond)))

    if not conditions:
        return df

    for keys, _ in conditions:
        if keys[0] not in df.columns:
            raise KeyError(f"Column {keys[0]!r} not in DataFrame (path {'.'.join(keys)!r})")

    # Group conditions by column so each JSON column is decoded once per row.
    by_column: dict[str, list[tuple[list[str], Callable]]] = {}
    for keys, test in conditions:
        by_column.setdefault(keys[0], []).append((keys[1:], test))

    combine = all if match == "all" else any
    mask = np.full(len(df), match == "all")
    for column, tests in by_column.items():
        values = df[column].to_numpy()
        # With "all", only rows still matching need checking; with "any", only those not yet matched.
        todo = np.flatnonzero(mask) if match == "all" else np.flatnonzero(~mask)
        for i in todo:
            obj = _parse(values[i])
            mask[i] = combine(test(get_path(obj, keys)) for keys, test in tests)

    return df[mask]
