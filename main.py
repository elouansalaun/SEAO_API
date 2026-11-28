import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATABASE_PATH = "./"

OPEN_TENDER_DB_NAME = "open_tender.parquet"
CUSTOM_LOG_NAME = "log.txt"




if __name__ == "__main__":
    # python main.py opendata                  -> build or update data/opendata/opendata.parquet
    # python main.py open                      -> every open tender -> data/custom/open_tender.parquet
    # python main.py open regIds=6,13 catIds=43 -> open tenders matching the criteria
    #   (SEAO query-string names or SEAOClient argument names; see parse_cli_criteria)
    # python main.py open regIds=6,13 suffix=mtl -> data/custom/open_tender_mtl.parquet
    if len(sys.argv) > 1 and sys.argv[1] == "open":
        from src.api.main import fetch_open_tenders, parse_cli_criteria
        fetch_open_tenders(DATABASE_PATH, **parse_cli_criteria(sys.argv[2:]))

    # python main.py avis <uuid|consult URL> [suffix=x] -> one notice -> data/custom/<uuid>[_x].parquet
    elif len(sys.argv) > 2 and sys.argv[1] == "avis":
        from src.api.main import fetch_avis, parse_cli_criteria
        opts = parse_cli_criteria(sys.argv[3:])
        unknown = (set(opts) - {"suffix", "extra"}) | set(opts.get("extra", {}))
        if unknown:
            print(f"Unknown option(s) for avis: {', '.join(sorted(unknown))} (only suffix=...)")
            sys.exit(1)
        fetch_avis(sys.argv[2], DATABASE_PATH, suffix=opts.get("suffix"))

    # python main.py detaileddb <filter key=value ...> [suffix=x] [delay=1] [match=all|any] [source=path]
    #   -> filter data/opendata/opendata.parquet with filter_tenders, fetch every matching
    #      notice from the avis API (1 s between notices) -> data/custom/filtered_avis[_x].parquet
    #   python main.py detaileddb title_contains=véhicule,voiture,moto,pickup \
    #       'title_regex=(?i)^(?!.*(?:pièce|accessoire|location|pneu|roue|batterie|huile|lubrifiant)).*$' \
    #       buyer_contains=montreal procurement_method=open main_category=goods suffix=vehicules_mtl
    #   Put regexes in SINGLE quotes: in double quotes zsh/bash history expansion rewrites "!".
    elif len(sys.argv) > 1 and sys.argv[1] == "detaileddb":
        from src.database.main import fetch_filtered_avis, parse_filter_cli
        try:
            filters, opts = parse_filter_cli(sys.argv[2:])
        except ValueError as exc:
            print(exc)
            sys.exit(1)
        if not filters:
            print("Give at least one filter, e.g. title_contains=véhicule buyer_contains=montreal")
            sys.exit(1)
        fetch_filtered_avis(
            opts.get("source"), match=opts.get("match", "all"), base_path=DATABASE_PATH,
            suffix=opts.get("suffix"), delay=opts.get("delay", 1.0), **filters,
        )

    elif len(sys.argv) > 1 and sys.argv[1] == "opendata":
        from src.atom.main import build_or_update
            
        build_or_update(DATABASE_PATH)  # builds ./data/opendata/opendata.parquet, or updates it
            

    else:
        print("Usage: python main.py opendata | open [key=value ...] | avis <uuid|url> [suffix=...]"
              " | detaileddb <filter key=value ...> [suffix=...] [delay=1]")
        sys.exit(1)