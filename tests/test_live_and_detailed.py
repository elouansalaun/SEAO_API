import json

import pandas as pd
import pytest

import seao_api
from seao_api import detailed, live
from seao_api.exceptions import AvisNotFoundError, ResultLimitWarning

from .conftest import UUID_A, UUID_B, UUID_C, fake_avis


class FakeAvisClient:
    calls: list = []
    fail: set = set()

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def close(self):
        pass

    def get_avis_full(self, uuid):
        FakeAvisClient.calls.append(uuid)
        if uuid in FakeAvisClient.fail:
            raise AvisNotFoundError(f"Avis {uuid} not found")
        return fake_avis(uuid, numero=f"N-{uuid[:4]}", tabs=("conclusion_contrat",))


class FakeSearchClient:
    capped = False

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def open_tenders(self, **criteria):
        FakeSearchClient.criteria = criteria
        rows = [
            {"uuid": UUID_A, "numero": "A", "titre": "Pompes", "typeAvisId": 3, "statutAvisId": 6,
             "categorieId": 43, "regionIds": [6], "dateFermetureUtc": "2026-12-01T16:00:00Z"},
            {"uuid": UUID_B, "numero": "B", "titre": "Cyber", "typeAvisId": 3, "statutAvisId": 6,
             "categorieId": 43, "regionIds": [6, 13], "dateFermetureUtc": "2026-12-02T16:00:00Z"},
        ]
        return {"results": rows, "total": 2, "depassementLimitResultats": FakeSearchClient.capped}


class FakeFieldsClient(FakeSearchClient):
    def notice_types(self):
        return {3: "Avis d’appel d’offres"}

    def all_statuses(self):
        return {6: "Publié"}

    def categories(self):
        return {43: "S7 - Services de santé"}

    def regions(self):
        return {6: "Montréal", 13: "Laval"}


@pytest.fixture(autouse=True)
def fake_network(monkeypatch):
    FakeAvisClient.calls = []
    FakeAvisClient.fail = set()
    FakeSearchClient.capped = False
    for mod in (live, detailed):
        monkeypatch.setattr(mod, "SEAOAvisClient", FakeAvisClient)
    monkeypatch.setattr(live, "SEAOSearchClient", FakeSearchClient)
    monkeypatch.setattr(live, "SEAOFieldsClient", FakeFieldsClient)


# ------------------------------------------------------------------ live

def test_fetch_avis_writes_nothing(tmp_path):
    df = seao_api.fetch_avis(UUID_A.upper())
    assert len(df) == 1
    assert df.at[0, "uuid"] == UUID_A
    assert df.at[0, "statut"] == "Contrat conclu"
    assert json.loads(df.at[0, "conclusion_contrat"]) == {"avisUUID": UUID_A}
    assert not (tmp_path / "seao_data").exists()


def test_save_avis(tmp_path):
    path = seao_api.save_avis(UUID_A, suffix="v2")
    assert path == tmp_path / "seao_data" / f"{UUID_A}_v2.parquet"
    assert pd.read_parquet(path).at[0, "numero"] == "N-1111"
    log = (tmp_path / "seao_data" / "log.txt").read_text()
    assert "\tAVIS\t" in log and "conclusion_contrat" in log


def test_save_avis_failure_logs_and_raises(tmp_path):
    FakeAvisClient.fail = {UUID_A}
    with pytest.raises(AvisNotFoundError):
        seao_api.save_avis(UUID_A, output_dir=tmp_path / "out")
    assert "\tFAILED\t" in (tmp_path / "out" / "log.txt").read_text()
    assert not list((tmp_path / "out").glob("*.parquet"))


def test_save_avis_rejects_bad_input_before_any_request():
    with pytest.raises(ValueError):
        seao_api.save_avis("2026-1986")
    with pytest.raises(ValueError):
        seao_api.save_avis(UUID_A, suffix="../x")
    assert FakeAvisClient.calls == []


def test_fetch_open_tenders_without_details():
    df = seao_api.fetch_open_tenders(regions=[6], details=False)
    assert list(df["uuid"]) == [UUID_A, UUID_B]
    assert "consulter" not in df.columns
    assert df.at[1, "regions"] == ["Montréal", "Laval"]
    assert str(df["dateFermetureUtc"].dtype).startswith("datetime64")
    assert FakeSearchClient.criteria == {"regions": [6]}
    assert FakeAvisClient.calls == []


def test_save_open_tenders_with_details(tmp_path):
    FakeAvisClient.fail = {UUID_B}
    path = seao_api.save_open_tenders(categories=[43], suffix="s7", max_workers=2)
    df = pd.read_parquet(path)
    assert path.name == "open_tender_s7.parquet"
    assert df.set_index("uuid").loc[UUID_B, "fetch_error"].startswith("AvisNotFoundError")
    assert df.set_index("uuid").loc[UUID_A, "consulter"] is not None
    log = (tmp_path / "seao_data" / "log.txt").read_text()
    assert "OPEN_SEARCH" in log and "found=2" in log and "failed=1" in log


def test_capped_search_warns():
    FakeSearchClient.capped = True
    with pytest.warns(ResultLimitWarning):
        seao_api.fetch_open_tenders(details=False)


# -------------------------------------------------------------- detailed

def test_avis_uuids_groups_releases(opendata_df):
    assert detailed.avis_uuids(opendata_df) == {
        UUID_A: ["ocds-ec9k95-1"], UUID_B: ["ocds-ec9k95-2"], UUID_C: ["ocds-ec9k95-3"],
    }


def test_fetch_filtered_avis_from_dataframe(opendata_df):
    out = seao_api.fetch_filtered_avis(opendata_df, title_contains="véhicule", delay=0)
    assert list(out["uuid"]) == [UUID_A, UUID_B]
    assert list(out.columns) == detailed.COLUMNS
    assert str(out["id"].dtype) == "Int64"


def test_save_filtered_avis_from_database(tmp_path, opendata_df, monkeypatch):
    od = tmp_path / "od"
    od.mkdir()
    opendata_df.to_parquet(od / "opendata.parquet")
    read_columns = []
    real_read = pd.read_parquet
    monkeypatch.setattr(detailed.pd, "read_parquet",
                        lambda p, columns=None: read_columns.append(columns) or real_read(p, columns=columns))
    FakeAvisClient.fail = {UUID_C}

    path = seao_api.save_filtered_avis(buyer_contains="montreal", suffix="mtl", delay=0,
                                       opendata_dir=od)
    assert read_columns == [["buyer", "ocid", "tender"]]  # only what the filter needs
    out = real_read(path)
    assert path.name == "filtered_avis_mtl.parquet"
    assert list(out["uuid"]) == [UUID_A, UUID_C]
    assert out.set_index("uuid").loc[UUID_C, "fetch_error"].startswith("AvisNotFoundError")
    log = (tmp_path / "seao_data" / "log.txt").read_text()
    assert "FILTER_AVIS" in log and "avis=2" in log and "failed=1" in log


def test_fetch_filtered_avis_validates_arguments(opendata_df):
    with pytest.raises(ValueError):
        seao_api.fetch_filtered_avis(opendata_df, delay=-1)
    with pytest.raises(ValueError):
        seao_api.save_filtered_avis(opendata_df, suffix="a/b")
