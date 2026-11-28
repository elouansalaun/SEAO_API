# Examples

Runnable scripts, from the quickest to the heaviest. Each script says at the
top how many requests it sends. Results are written to `./seao_data/` in the
folder you run the script from.

| Script | What it shows | Network |
|---|---|---|
| [01_open_tenders.py](01_open_tenders.py) | In-memory search, pandas filtering, a saved keyword search with details | SEAO API, a few dozen requests |
| [02_single_notice.py](02_single_notice.py) | Every section of one notice: bids, awarded contracts, UNSPSC codes | SEAO API, 3 to 5 requests |
| [03_codes_and_buyers.py](03_codes_and_buyers.py) | Code lists (regions, categories, statuses), buyer lookup, search by buyer | SEAO API, about 10 requests |
| [04_opendata_history.py](04_opendata_history.py) | Build the open-data database, filter it, analyse awards | open.canada.ca downloads (large, first run only) |
| [05_detailed_database.py](05_detailed_database.py) | Filter the history, then fetch every matching notice in full | SEAO API, 3 to 5 requests per notice |

```bash
pip install seao-api
python examples/01_open_tenders.py
```

Read the [legal notice](../docs/legal.md) before you scale these scripts up.
