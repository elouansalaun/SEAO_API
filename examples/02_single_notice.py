"""One notice: every public section, bids and awarded contracts.

Run:  python examples/02_single_notice.py [UUID or notice URL]
Requests: 3 to 5.
"""

import sys

import seao_api as seao

uuid = sys.argv[1] if len(sys.argv) > 1 else "08ae4838-44b9-4c32-bcd0-c27de71845bf"

# The low-level client returns the parsed JSON payload as a dict.
with seao.SEAOAvisClient() as client:
    avis = client.get_avis_full(uuid)

ident = avis["identite"]
print(f"=== {ident['numero']} - {ident['titre']} ===")
print(f"Status: {ident['statut']['descriptionFr']} | Type: {ident['type']['descriptionFr']}")
print(f"Buyer: {ident['nomOrganisation']} | Archived: {ident['isArchive']}")

consulter = avis["consulter"]
tabs = [k for k, v in consulter.items() if k.startswith("section") and k.endswith("Visible") and v]
print(f"Tabs shown on SEAO: {', '.join(tabs)}")

info = consulter["avisResumeInformation"]
print(f"Published: {info['datePublicationUtc']} | Closing: {info.get('dateLimiteReceptionOffresUtc')}")
unspsc = consulter["avisResumeCategorieUnspsc"]["unspsc"]
print("UNSPSC:", ", ".join(u["descriptionFr"] for u in unspsc))

# Bids received ("Résultats d'ouverture"), present once SEAO publishes them.
results = avis.get("resultats_ouverture") or {}
for bid in results.get("soumissions") or []:
    bidder = bid["soumissionnaire"]
    amount = (bid.get("montantSoumis") or {}).get("value")  # form fields wrap their value
    print(f"  bid: {bidder['nomOrganisation']} (NEQ {bidder.get('numeroEntrepriseQuebec')}) -> {amount}")

# Contracts ("Conclusion de contrat"): one entry per bidder, winners flagged.
conclusion = avis.get("conclusion_contrat") or {}
for c in conclusion.get("contrats") or []:
    if c["contractant"]:
        print(f"  awarded: {c['nomOrganisation']} -> {c['contratMontant']} $ "
              f"on {c['dateConclusionContratUtc']}")

# The same notice as a one-row table, saved to ./seao_data/<uuid>.parquet.
path = seao.save_avis(uuid)
print(f"\nSaved to {path}")
