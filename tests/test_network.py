"""A few calls to the live SEAO API, skipped unless SEAO_NETWORK_TESTS=1.

They are kept small (a handful of requests) to stay polite to the service.
"""

import os

import pytest

import seao_api

pytestmark = [
    pytest.mark.network,
    pytest.mark.skipif(os.environ.get("SEAO_NETWORK_TESTS") != "1",
                       reason="set SEAO_NETWORK_TESTS=1 to call the live SEAO API"),
]


def test_statuses_lookup():
    with seao_api.SEAOFieldsClient() as fields:
        statuses = fields.statuses()
    assert statuses.get(6) == "Publié"


def test_search_without_results():
    with seao_api.SEAOSearchClient() as client:
        data = client.search(all_words=["zzqxwvnonexistent"], statuses=[6])
    assert data["total"] == 0
