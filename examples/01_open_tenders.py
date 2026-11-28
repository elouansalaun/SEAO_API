"""Open tenders: a quick in-memory look, then a saved, detailed search.

Run:  python examples/01_open_tenders.py
Requests: about 6 for step 1, then ~3 per notice for step 3 (a few dozen here).
"""

import pandas as pd

import seao_api as seao

seao.log_to_console()  # show progress messages

# 1. Every open tender in Montréal (region 6), search rows only: one search
#    request plus the label lookups. Nothing is written to disk.
df = seao.fetch_open_tenders(regions=[6], details=False)
print(f"{len(df)} open tenders in Montréal")
print(df[["numero", "titre", "nomDonneurOuvrage", "dateFermetureUtc"]].head(10).to_string(index=False))

# 2. Filter on your side with pandas: tenders closing in the next 7 days.
soon = df[df["dateFermetureUtc"] <= pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=7)]
print(f"\n{len(soon)} close within 7 days")

# 3. Keywords searched by SEAO itself (in the notice text, not only the title),
#    with full details, saved as ./seao_data/open_tender_cyber.parquet.
#    `pare-feu*` uses a wildcard. Adding search_in_documents=True would also
#    search the tender documents (a feature SEAO hides on its website), but it
#    matches many more notices, so many more requests.
path = seao.save_open_tenders(
    any_words=["cybersécurité", "SIEM", "pare-feu*"],
    suffix="cyber",
)
print(f"\nSaved to {path}")

# 4. Read it back and decode the detail sections.
saved = seao.decode_json(pd.read_parquet(path), columns=["consulter"])
for _, row in saved.head(5).iterrows():
    info = row["consulter"]["avisResumeInformation"] if row["consulter"] else {}
    print(f"- {row['numero']}: {row['titre']} | estimated amount: {info.get('montantEstimeContrat')}")
