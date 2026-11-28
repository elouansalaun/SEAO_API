"""Look up SEAO codes (regions, categories, statuses) and search by buyer.

Run:  python examples/03_codes_and_buyers.py
Requests: about 10.
"""

import json

import seao_api as seao

with seao.SEAOFieldsClient() as fields:      # lang="en" for English labels
    print("Statuses:", fields.statuses())
    print("Regions:", fields.regions())
    goods = fields.categories_by_nature()
    print("Natures:", list(goods))
    print("SEAO's current 'open tender' filter:", fields.open_tender_criteria())

    # Buyers are selected by UUID: look them up by name first.
    buyers = fields.find_buyers("Hydro-Québec")
    print("Buyers found:", json.dumps(buyers, ensure_ascii=False, indent=2))

    # UNSPSC codes of one category (category ids come from fields.categories()).
    codes = fields.unspsc([21])  # 21 = G8 - Matériel informatique et logiciel
    print(f"{len(codes)} UNSPSC codes in category 21, e.g. {list(codes.items())[:3]}")

# Open tenders of those buyers, through the low-level search client.
with seao.SEAOSearchClient() as client:
    data = client.open_tenders(buyer_ids=list(buyers))
print(f"{data['total']} open tenders from these buyers")
for row in data["results"][:5]:
    print(f"- [{row['numero']}] {row['titre']} (closes {row['dateFermetureUtc']})")
