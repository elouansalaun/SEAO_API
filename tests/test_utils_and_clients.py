import pandas as pd
import pytest
import requests

from seao_api import AvisNotFoundError, RateLimiter, SEAOAvisClient, decode_json, extract_uuid
from seao_api._utils import append_log, fmt_duration, read_processed, suffixed_name
from seao_api.clients.search import SEAOSearchClient

UUID = "ef852c0d-e273-4d40-9119-68e1847e020a"


# ----------------------------------------------------------------- utils

def test_suffixed_name():
    assert suffixed_name("open_tender") == "open_tender.parquet"
    assert suffixed_name("open_tender", "_mtl_") == "open_tender_mtl.parquet"
    for bad in ("a/b", "..", ".hidden", "c:d", "___"):
        with pytest.raises(ValueError):
            suffixed_name("x", bad)


def test_log_round_trip(tmp_path):
    log = tmp_path / "sub" / "log.txt"
    append_log(log, "PROCESSED", "r1", "week_1.json", 10)
    append_log(log, "PROCESSED", "r2", "week\t2", 5)
    assert read_processed(log) == {"r1", "r2"}
    append_log(log, "RESET", "database rebuilt from scratch")
    append_log(log, "PROCESSED", "r3", "week_3.json", 1)
    assert read_processed(log) == {"r3"}
    lines = log.read_text().splitlines()
    assert lines[0].startswith("Created: ")
    assert all(len(line.split("\t")) >= 3 for line in lines[1:])
    assert read_processed(tmp_path / "missing.txt") == set()


def test_fmt_duration():
    assert fmt_duration(65) == "1:05"
    assert fmt_duration(3725) == "1:02:05"
    assert fmt_duration(-3) == "0:00"


def test_decode_json():
    df = pd.DataFrame({"a": ['{"x": 1}', None], "b": ["plain", "text"], "c": [1, 2]})
    out = decode_json(df)
    assert out.loc[0, "a"] == {"x": 1}
    assert out.loc[1, "a"] is None
    assert out.loc[0, "b"] == "plain"
    assert df.loc[0, "a"] == '{"x": 1}'  # input untouched


# -------------------------------------------------------------- clients

def test_extract_uuid():
    assert extract_uuid(UUID.upper()) == UUID
    url = f"https://seao.gouv.qc.ca/avis-resultat-recherche/consulter?ItemId={UUID}&prov=x"
    assert extract_uuid(url) == UUID
    for bad in ("2026-1986", "20186744", "https://seao.gouv.qc.ca/"):
        with pytest.raises(ValueError):
            extract_uuid(bad)


def test_format_words():
    f = SEAOSearchClient._format_words
    assert f(["cyber", "SIEM"]) == '"cyber" "SIEM"'
    assert f(['"déjà cité"', "pomp*", " "]) == '"déjà cité" pomp*'
    assert f("seul") == '"seul"'


class FakeResponse:
    def __init__(self, status, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {"apiData": {"ok": True}}
        self.headers = headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def fast_client(responses):
    client = SEAOAvisClient(rate_limiter=RateLimiter(1e6), backoff=0)
    calls = iter(responses)

    def get(url, params=None, timeout=None):
        item = next(calls)
        if isinstance(item, Exception):
            raise item
        return item

    client._session.get = get
    return client


def test_client_retries_429_then_succeeds():
    client = fast_client([FakeResponse(429), requests.ConnectionError("x"), FakeResponse(200)])
    assert client.get_identite(UUID) == {"ok": True}


def test_client_does_not_retry_500():
    client = fast_client([FakeResponse(500), FakeResponse(200)])
    with pytest.raises(requests.HTTPError):
        client.get_identite(UUID)


def test_client_404_raises_avis_not_found():
    client = fast_client([FakeResponse(404)])
    with pytest.raises(AvisNotFoundError, match=UUID):
        client.get_identite(UUID)


def test_client_gives_up_after_max_retries():
    client = fast_client([FakeResponse(429)] * 10)
    client.max_retries = 2
    with pytest.raises(requests.HTTPError, match="429"):
        client.get_identite(UUID)


def test_client_sends_honest_user_agent():
    with SEAOAvisClient() as client:
        ua = client._session.headers["User-Agent"]
    assert ua.startswith("seao-api/") and "Mozilla" not in ua


def test_get_avis_full_follows_visibility_flags(monkeypatch):
    client = SEAOAvisClient(rate_limiter=RateLimiter(1e6))
    fetched = []

    def fake_fetch(section, uuid):
        fetched.append(section)
        if section == "consulter":
            return {"sectionContratConcluVisible": True, "sectionInfoFinaleVisible": False,
                    "sectionResultatsOuvertureVisible": True}
        if section == "resultats_ouverture":
            raise AvisNotFoundError("gone")
        return {"s": section}

    monkeypatch.setattr(client, "_fetch", fake_fetch)
    out = client.get_avis_full(UUID)
    assert set(out) == {"uuid", "identite", "consulter", "historique",
                        "conclusion_contrat", "resultats_ouverture"}
    assert out["resultats_ouverture"] is None
    assert "information_finale" not in fetched
    assert "resultats_ouverture_visualisation" not in fetched


def test_rate_limiter_spacing():
    import time

    limiter = RateLimiter(50)
    start = time.monotonic()
    for _ in range(6):
        limiter.wait()
    assert time.monotonic() - start >= 5 / 50 * 0.9
    with pytest.raises(ValueError):
        RateLimiter(0)
