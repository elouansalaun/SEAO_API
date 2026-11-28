import json

import pandas as pd
import pytest

import seao_api
from seao_api import config


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """Each test runs in an empty working directory, with no SEAO_* env var,
    default settings, and the per-user data folder redirected to tmp."""
    for var in list(__import__("os").environ):
        if var.startswith("SEAO_"):
            monkeypatch.delenv(var)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "default_opendata_dir", lambda: tmp_path / "userdata" / "opendata")
    seao_api.reset_configuration()
    yield
    seao_api.reset_configuration()


def make_release(ocid, rid, title, buyer, *, uuid, amount=None, method="open", category="goods",
                 classification="25101503", date="2025-01-15T10:00:00-05:00"):
    """A minimal OCDS release, shaped like SEAO's."""
    release = {
        "ocid": ocid,
        "id": rid,
        "date": date,
        "language": "fr",
        "initiationType": "tender",
        "tag": ["tender"],
        "buyer": {"id": "OP-1", "name": buyer},
        "parties": [{"id": "OP-1", "name": buyer, "roles": ["buyer"]}],
        "tender": {
            "id": f"T-{rid}",
            "title": title,
            "status": "active",
            "procurementMethod": method,
            "mainProcurementCategory": category,
            "items": [{"id": "G31", "classification": {"scheme": "UNSPSC", "id": classification}}],
            "documents": [{"url": f"https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId={uuid}"}],
        },
    }
    if amount is not None:
        release["awards"] = [{"id": "1", "value": {"amount": amount, "currency": "CAD"},
                              "suppliers": [{"id": "FO-1", "name": "ACME"}]}]
    return release


UUID_A = "11111111-1111-1111-1111-111111111111"
UUID_B = "22222222-2222-2222-2222-222222222222"
UUID_C = "33333333-3333-3333-3333-333333333333"


@pytest.fixture
def releases():
    return [
        make_release("ocds-ec9k95-1", "1", "Achat de véhicules électriques", "Ville de Montréal",
                     uuid=UUID_A, amount=250_000),
        make_release("ocds-ec9k95-1", "2", "Achat de véhicules électriques", "Ville de Montréal",
                     uuid=UUID_A, amount=260_000),
        make_release("ocds-ec9k95-2", "3", "Pièces de véhicules", "Ville de Laval",
                     uuid=UUID_B, amount=20_000, classification="25170000"),
        make_release("ocds-ec9k95-3", "4", "Services d'ingénierie", "Ville de Montréal",
                     uuid=UUID_C, method="direct", category="services", classification="81100000"),
    ]


@pytest.fixture
def opendata_df(releases):
    """Releases as they are stored in opendata.parquet (nested fields as JSON text)."""
    rows = []
    for r in releases:
        row = {k: r.get(k) for k in ("ocid", "id", "date", "language", "initiationType", "tag")}
        for k in ("parties", "buyer", "tender", "bids", "awards", "contracts", "relatedProcesses"):
            row[k] = json.dumps(r[k], ensure_ascii=False) if k in r else None
        rows.append(row)
    return pd.DataFrame(rows)


def fake_avis(uuid, numero="2025-001", titre="Titre", tabs=()):
    """A get_avis_full()-shaped payload."""
    out = {
        "uuid": uuid,
        "identite": {
            "id": 20000001, "numero": numero, "titre": titre, "typeAvisId": 3, "statutAvisId": 10,
            "nomOrganisation": "Ville de Montréal", "isArchive": False, "isContrat": False,
            "type": {"id": 3, "descriptionFr": "Avis d’appel d’offres"},
            "statut": {"id": 10, "descriptionFr": "Contrat conclu"},
        },
        "consulter": {"avisResumeInformation": {"uuid": uuid, "titre": titre}},
        "historique": {"value": []},
    }
    for tab in tabs:
        out[tab] = {"avisUUID": uuid}
    return out
