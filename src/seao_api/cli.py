"""Command-line interface: ``seao <command> ...`` (also ``python -m seao_api``).

Commands::

    seao opendata                         build or update the open-data database
    seao open [key=value ...]             open tenders -> open_tender[_<suffix>].parquet
    seao avis <uuid|url> [suffix=NAME]    one notice   -> <uuid>[_<suffix>].parquet
    seao detailed <filter=value ...>      filter the open data, fetch every notice
                                          -> filtered_avis[_<suffix>].parquet
    seao paths                            show where files are written

Run ``seao <command> --help`` for the options of each command.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable, Sequence
from typing import Any

import requests

from . import config
from ._version import __version__
from .exceptions import SEAOError

# ------------------------------------------------------- `open` arguments

# SEAO query-string name -> SEAOSearchClient.search / open_tenders argument.
_API_TO_KWARG = {
    "flTxtAnyWrds": "any_words", "flTxtAllWrds": "all_words", "flTxtNoWrds": "no_words",
    "statIds": "statuses", "catIds": "categories", "unIds": "subcategories",
    "tpIds": "types", "regIds": "regions",
    "dtePubFrm": "date_pub_from", "dtePubTo": "date_pub_to",
    "dteFermFrm": "date_ferm_from", "dteFermTo": "date_ferm_to",
    "searchDoc": "search_in_documents",
    "selDoIds": "buyer_ids", "selContIds": "contractor_ids",
}
_INT_LISTS = {"statuses", "categories", "subcategories", "types", "regions"}
_STR_LISTS = {"any_words", "all_words", "no_words", "buyer_ids", "contractor_ids"}
_BOOLS = {"search_in_documents", "all_types"}
_STRS = {"date_pub_from", "date_pub_to", "date_ferm_from", "date_ferm_to", "open_on"}
_TRUE = ("1", "true", "yes", "y", "oui")


def _to_bool(value: str) -> bool:
    return value.strip().lower() in _TRUE


_OPEN_RUN_OPTS: dict[str, Callable[[str], Any]] = {
    "max_workers": int, "requests_per_second": float, "suffix": str, "details": _to_bool,
}


def parse_cli_criteria(args: Sequence[str]) -> dict[str, Any]:
    """Turn ``key=value`` arguments into keyword arguments for
    :func:`seao_api.save_open_tenders`.

    Keys are SEAO query-string names (``regIds``, ``catIds``,
    ``flTxtAnyWrds``, ``dteFermFrm``, ...) or the Python argument names
    (``regions``, ``categories``, ``any_words``, ``open_on``, ``all_types``,
    ``details``, ``max_workers``, ``requests_per_second``, ``suffix``, ...).
    Any other key is sent to the API as is (``extra``).

    Lists are comma-separated: ``regIds=6,13``. Arguments may also be joined
    with ``&`` like a query string, and a part without ``=`` adds a value to
    the previous key, so ``"regIds=6&13"`` is the same as ``regIds=6,13``.
    """
    raw: dict[str, list[str]] = {}
    last: str | None = None
    for arg in args:
        for part in filter(None, arg.split("&")):
            if "=" in part:
                key, value = part.split("=", 1)
                key = key.strip()
                last = key
                raw.setdefault(key, []).extend(v.strip() for v in value.split(","))
            elif last is not None:
                raw[last].extend(v.strip() for v in part.split(","))
            else:
                raise ValueError(f"expected key=value, got {part!r}")

    criteria: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for key, values in raw.items():
        values = [v for v in values if v != ""] or [""]
        name = _API_TO_KWARG.get(key, key)
        try:
            if name in _INT_LISTS:
                criteria[name] = [int(v) for v in values]
            elif name in _STR_LISTS:
                criteria[name] = values
            elif name in _BOOLS:
                criteria[name] = _to_bool(values[-1])
            elif name in _STRS:
                criteria[name] = values[-1]
            elif name in _OPEN_RUN_OPTS:
                criteria[name] = _OPEN_RUN_OPTS[name](values[-1])
            else:
                extra[key] = values if len(values) > 1 else values[0]
        except ValueError:
            raise ValueError(f"invalid value for {key}: {','.join(values)!r}") from None
    if extra:
        criteria["extra"] = extra
    return criteria


# --------------------------------------------------- `detailed` arguments

_FILTER_RUN_OPTS: dict[str, Callable[[str], Any]] = {
    "suffix": str, "delay": float, "match": str, "source": str,
}


def parse_filter_cli(args: Sequence[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Turn ``key=value`` arguments into ``(filter_kwargs, run_options)`` for
    :func:`seao_api.save_filtered_avis`.

    Filter keys are :func:`seao_api.filter_tenders` keyword names
    (``title_contains``, ``buyer_contains``, ``procurement_method``,
    ``award_amount_min``, ...). A dotted path works too:
    ``tender.items.classification.id_startswith=7612``. Values are
    comma-separated lists, except for ``*_regex`` keys, whose value is kept
    whole (a regex may hold commas); repeat a ``_regex`` key to give several
    patterns. ``*_min`` / ``*_max`` values that are numbers become numbers
    (dates stay strings); ``*_exists`` values become booleans.

    Run options: ``suffix=...``, ``delay=1``, ``match=all|any`` and
    ``source=<path>`` (Parquet file to filter instead of the local database).
    """
    filters: dict[str, Any] = {}
    opts: dict[str, Any] = {}
    for arg in args:
        if "=" not in arg:
            raise ValueError(f"expected key=value, got {arg!r}")
        key, value = (s.strip() for s in arg.split("=", 1))
        if key in _FILTER_RUN_OPTS:
            try:
                opts[key] = _FILTER_RUN_OPTS[key](value)
            except ValueError:
                raise ValueError(f"invalid value for {key}: {value!r}") from None
            continue
        key = key.replace(".", "__")
        if key.endswith("_regex"):
            try:
                re.compile(value)
            except re.error as exc:
                raise ValueError(
                    f"Invalid regex for {key}: {exc}\n  received: {value}\n"
                    "  If characters are missing (e.g. '!'), the shell changed it: "
                    "put the whole key=value in single quotes, not double quotes."
                ) from None
            filters.setdefault(key, []).append(value)
            continue
        values = [v.strip() for v in value.split(",") if v.strip()]
        if key.endswith("_exists"):
            filters[key] = _to_bool(value)
        elif key.endswith(("_min", "_max")):
            filters[key] = _number_or_str(value)
        else:
            filters[key] = [*filters.get(key, []), *values]
    # A single value is the same as a list of one for filter_tenders; keep the log readable.
    filters = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in filters.items()}
    return filters, opts


def _number_or_str(value: str) -> Any:
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


# ------------------------------------------------------------------ parser

_EPILOG = (
    "SEAO is a public service run by the Gouvernement du Québec. This tool is not "
    "affiliated with it. Keep the default request rate, and read the legal notice: "
    "https://github.com/elouansalaun/SEAO_API/blob/main/docs/legal.md"
)

_OPEN_HELP = """\
examples:
  seao open                                   every open tender (long: ~3 requests per notice)
  seao open details=false                     search rows only, one request
  seao open regIds=6,13 catIds=43 suffix=mtl  Montréal + Laval, category S7
  seao open flTxtAnyWrds=pompe*,cyber searchDoc=true
  seao open regions=6 --no-save               print a summary, write nothing

keys: SEAO names (regIds, catIds, unIds, tpIds, statIds, flTxtAnyWrds, flTxtAllWrds,
flTxtNoWrds, dtePubFrm, dtePubTo, dteFermFrm, dteFermTo, searchDoc, selDoIds, selContIds)
or Python names (regions, categories, any_words, ..., open_on, all_types).
run options: suffix=NAME, details=true|false, max_workers=4, requests_per_second=2.
Lists are comma-separated. Quote arguments that contain & ! * or spaces.
"""

_DETAILED_HELP = """\
examples:
  seao detailed title_contains=véhicule,voiture buyer_contains=montreal \\
      procurement_method=open main_category=goods suffix=vehicules_mtl
  seao detailed classification_id_startswith=7612 award_amount_min=100000
  seao detailed 'title_regex=(?i)^(?!.*pièce).*$' title_contains=camion

filter keys: filter_tenders shortcuts (title, buyer, supplier, classification_id,
procurement_method, main_category, award_amount, tender_start, ...) or dotted
paths (tender.items.classification.id), with an optional operator suffix:
_contains, _startswith, _regex, _in, _min, _max, _exists.
run options: suffix=NAME, delay=1, match=all|any, source=PATH.
Put regexes in SINGLE quotes: in double quotes the shell rewrites "!".
"""


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    g = common.add_argument_group("common options")
    g.add_argument("--data-dir", metavar="DIR",
                   help="results in DIR and the database in DIR/opendata")
    g.add_argument("--output-dir", metavar="DIR",
                   help="folder for result files (default: ./seao_data)")
    g.add_argument("--opendata-dir", metavar="DIR",
                   help="folder of the open-data database (default: per-user data folder)")
    g.add_argument("--requests-per-second", "--rps", dest="rps", type=float, metavar="N",
                   help=f"shared request rate (default: {config.DEFAULT_REQUESTS_PER_SECOND:g})")
    g.add_argument("-q", "--quiet", action="store_true", help="only print warnings and errors")
    g.add_argument("-v", "--verbose", action="store_true", help="print debug messages")

    parser = argparse.ArgumentParser(
        prog="seao",
        description="Download data from SEAO, Québec's public procurement system.",
        epilog=_EPILOG,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    raw = argparse.RawDescriptionHelpFormatter

    p = sub.add_parser("opendata", parents=[common], help="build or update the open-data database",
                       description="Build the open-data database from every weekly file of the "
                                   "SEAO feed, or merge only the new files into it.")
    p.add_argument("--batch-size", type=int, default=20, metavar="N",
                   help="files merged per batch (default: 20)")

    p = sub.add_parser("open", parents=[common], help="save the tenders open now",
                       description="Search SEAO for open tenders and save them with their "
                                   "details.", epilog=_OPEN_HELP, formatter_class=raw)
    p.add_argument("items", nargs="*", metavar="key=value")
    p.add_argument("--no-save", action="store_true", help="print a summary, write no file")

    p = sub.add_parser("avis", parents=[common], help="save one notice",
                       description="Fetch every public section of one notice.",
                       epilog="examples:\n  seao avis ef852c0d-e273-4d40-9119-68e1847e020a\n"
                              "  seao avis <uuid> suffix=v2\n"
                              "  seao avis 'https://seao.gouv.qc.ca/avis-resultat-recherche/"
                              "consulter?ItemId=<uuid>'", formatter_class=raw)
    p.add_argument("avis_id", metavar="UUID_OR_URL")
    p.add_argument("items", nargs="*", metavar="suffix=NAME")
    p.add_argument("--no-save", action="store_true", help="print a summary, write no file")

    p = sub.add_parser("detailed", aliases=["detaileddb"], parents=[common],
                       help="filter the open data and save the detail of each notice",
                       description="Filter the open-data database, then fetch the full detail "
                                   "of every matching notice.",
                       epilog=_DETAILED_HELP, formatter_class=raw)
    p.add_argument("items", nargs="*", metavar="key=value")

    sub.add_parser("paths", parents=[common], help="show where files are written")
    return parser


# -------------------------------------------------------------------- main


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args, extra = parser.parse_known_args(argv)
    bad = [a for a in extra if a.startswith("-")]
    if bad:
        parser.error(f"unrecognized arguments: {' '.join(bad)}")
    if extra and not hasattr(args, "items"):
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    items = [*getattr(args, "items", []), *extra]

    level = logging.WARNING if args.quiet else logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("seao_api").setLevel(level)
    logging.captureWarnings(True)

    settings: dict[str, Any] = {}
    if args.data_dir:
        settings["data_dir"] = args.data_dir
    if args.output_dir:
        settings["output_dir"] = args.output_dir
    if args.opendata_dir:
        settings["opendata_dir"] = args.opendata_dir
    if args.rps:
        settings["requests_per_second"] = args.rps

    try:
        if settings:
            config.configure(**settings)
        return _run(args, items)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except (ValueError, SEAOError, requests.RequestException) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _run(args: argparse.Namespace, items: list[str]) -> int:
    import seao_api as seao

    if args.command == "paths":
        for name, resolved in config.describe().items():
            print(f"{name:13} {resolved.path}\n{'':13} (from {resolved.detail})")
        print(f"{'database':13} {config.opendata_path()}"
              f"{'' if config.opendata_path().exists() else '  (not built yet)'}")
        return 0

    if args.command == "opendata":
        path = seao.build_or_update(batch_size=args.batch_size)
        print(path)
        return 0

    if args.command == "open":
        criteria = parse_cli_criteria(items)
        if args.no_save:
            criteria.pop("suffix", None)
            criteria.setdefault("details", False)
            df = seao.fetch_open_tenders(**criteria)
            _print_summary(df, ["numero", "titre", "nomDonneurOuvrage", "dateFermetureUtc"])
            return 0
        print(seao.save_open_tenders(**criteria))
        return 0

    if args.command == "avis":
        opts = parse_cli_criteria(items)
        unknown = (set(opts) - {"suffix", "extra"}) | set(opts.get("extra", {}))
        if unknown:
            raise ValueError(f"unknown option(s) for avis: {', '.join(sorted(unknown))} "
                             "(only suffix=NAME)")
        if args.no_save:
            df = seao.fetch_avis(args.avis_id)
            sections = [c for c in df.columns if c in seao.live.AVIS_SECTIONS and df.at[0, c]]
            _print_summary(df, ["numero", "titre", "statut", "type_avis", "nomOrganisation"])
            print(f"sections: {', '.join(sections)}")
            return 0
        print(seao.save_avis(args.avis_id, suffix=opts.get("suffix")))
        return 0

    if args.command in ("detailed", "detaileddb"):
        filters, opts = parse_filter_cli(items)
        if not filters:
            raise ValueError("give at least one filter, e.g. title_contains=véhicule "
                             "buyer_contains=montreal (see seao detailed --help)")
        path = seao.save_filtered_avis(
            opts.get("source"), match=opts.get("match", "all"), suffix=opts.get("suffix"),
            delay=opts.get("delay", 1.0), **filters,
        )
        print(path)
        return 0

    raise AssertionError(f"unhandled command {args.command!r}")


def _print_summary(df: Any, columns: list[str]) -> None:
    if df.empty:
        print("No result.")
        return
    import pandas as pd

    cols = [c for c in columns if c in df.columns]
    with pd.option_context("display.max_colwidth", 60, "display.width", 200):
        print(df[cols].to_string(index=False))
    print(f"({len(df)} rows)")


if __name__ == "__main__":
    sys.exit(main())
