"""Open-data history: build the local database, then analyse it with pandas.

Run:  python examples/04_opendata_history.py
The first run downloads every weekly file (a few hundred files, several
hundred MB on disk; expect a long run). Later runs only fetch new weeks.
These files come from open.canada.ca, not from the SEAO API.
"""

import pandas as pd

import seao_api as seao

seao.log_to_console()

# Keep the database inside this project instead of the per-user data folder
# (remove this line to share one database between all your projects).
seao.configure(opendata_dir="./seao_data/opendata")

db = seao.build_or_update()
print(f"Database: {db}")

# Read only the columns you need: the full table is several GB in memory.
df = seao.read_opendata(["ocid", "id", "date", "tag", "buyer", "tender", "awards"])

# Filter on nested fields without writing JSON parsing yourself.
hits = seao.filter_tenders(
    df,
    title_contains=["déneigement", "deneigement"],
    buyer_contains="laval",
)
print(f"{len(hits)} releases about snow removal for Laval")

# Each process (ocid) has several releases: keep the latest one.
hits = hits.assign(date_utc=pd.to_datetime(hits["date"], utc=True, format="ISO8601"))
latest = hits.sort_values("date_utc").groupby("ocid").tail(1)

# Decode the nested columns you need, then flatten.
latest = seao.decode_json(latest, columns=["tender", "awards"])
rows = []
for _, r in latest.iterrows():
    for award in r["awards"] or []:
        rows.append({
            "ocid": r["ocid"],
            "title": r["tender"]["title"] if r["tender"] else None,
            "supplier": award["suppliers"][0]["name"],
            "amount": (award.get("value") or {}).get("amount"),
            "date": award.get("date"),
        })
awards = pd.DataFrame(rows)
print(awards.sort_values("amount", ascending=False).head(10).to_string(index=False))
print("\nTotal awarded by supplier:")
print(awards.groupby("supplier")["amount"].sum().sort_values(ascending=False).head(10))
