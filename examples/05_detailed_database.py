"""Detailed database: every bid and contract for vehicles bought by Montréal.

Needs the open-data database (see 04_opendata_history.py).
Run:  python examples/05_detailed_database.py
Requests: 3 to 5 per matching notice, one notice per second (a few minutes
for ~100 notices). Ctrl+C stops the run and keeps what was fetched.
"""

import json

import pandas as pd

import seao_api as seao

seao.log_to_console()
seao.configure(opendata_dir="./seao_data/opendata")  # same folder as example 04

# 1. Preview the filter offline before fetching anything.
cols = {"ocid", "tender"} | seao.columns_needed(
    title_contains=["véhicule", "voiture", "camion"], buyer_contains="montreal"
)
rows = seao.read_opendata(sorted(cols))
preview = seao.filter_tenders(
    rows,
    title_contains=["véhicule", "voiture", "camion"],
    title_regex=r"^(?!.*(?:pièce|accessoire|location|pneu)).*$",  # exclude parts, rentals, tyres
    buyer_contains="montreal",
    procurement_method="open",
    main_category="goods",
)
print(f"{len(preview)} releases -> {len(seao.avis_uuids(preview))} notices to fetch")

# 2. Fetch the detail of each notice and save it (start from the preview).
path = seao.save_filtered_avis(preview, suffix="vehicules_mtl")

# 3. Bids per notice, from the "Conclusion de contrat" tab.
df = pd.read_parquet(path)
records = []
for _, row in df.dropna(subset=["conclusion_contrat"]).iterrows():
    cc = json.loads(row["conclusion_contrat"])
    bidders = list(cc.get("contrats") or [])
    for lot in cc.get("lots") or []:
        bidders += lot.get("soumissionnaires") or []
    for b in bidders:
        records.append({
            "numero": row["numero"],
            "bidder": b["nomOrganisation"],
            "neq": b.get("neq"),
            "bid": b.get("montantSoumission"),
            "won": b.get("contractant"),
            "contract": b.get("contratMontant"),
        })
bids = pd.DataFrame(records)
print(f"{len(bids)} bids from {bids['bidder'].nunique()} companies")
print(bids.groupby("bidder").agg(bids=("bid", "size"), wins=("won", "sum"))
          .sort_values("wins", ascending=False).head(10))
