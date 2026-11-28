import pytest

from seao_api import columns_needed, filter_tenders, get_path


def titles(df):
    return sorted(set(df["tender"].str.extract(r'"title": "([^"]+)"')[0]))


def test_contains_is_case_and_accent_insensitive(opendata_df):
    out = filter_tenders(opendata_df, title_contains="VEHICULE")
    assert titles(out) == ["Achat de véhicules électriques", "Pièces de véhicules"]


def test_several_filters_all(opendata_df):
    out = filter_tenders(opendata_df, title_contains="véhicule", buyer_contains="montreal")
    assert list(out["id"]) == ["1", "2"]


def test_match_any(opendata_df):
    out = filter_tenders(opendata_df, match="any", buyer_contains="laval", procurement_method="direct")
    assert list(out["id"]) == ["3", "4"]


def test_regex_excludes(opendata_df):
    out = filter_tenders(opendata_df, title_contains="véhicule", title_regex=r"^(?!.*pièce).*$")
    assert list(out["id"]) == ["1", "2"]


def test_min_max_numbers(opendata_df):
    assert list(filter_tenders(opendata_df, award_amount_min=255_000)["id"]) == ["2"]
    assert list(filter_tenders(opendata_df, award_amount_max=50_000)["id"]) == ["3"]


def test_dates(opendata_df):
    assert len(filter_tenders(opendata_df, {"date": {"min": "2025-01-01"}})) == 4
    assert len(filter_tenders(opendata_df, {"date": {"max": "2024-12-31"}})) == 0


def test_startswith_and_exists(opendata_df):
    assert list(filter_tenders(opendata_df, classification_id_startswith="2510")["id"]) == ["1", "2"]
    assert list(filter_tenders(opendata_df, awards_exists=False)["id"]) == ["4"]
    assert list(filter_tenders(opendata_df, date_min="2025-01-01")["id"]) == ["1", "2", "3", "4"]


def test_dotted_path_and_list_equality(opendata_df):
    out = filter_tenders(opendata_df, {"tender.mainProcurementCategory": ["services", "works"]})
    assert list(out["id"]) == ["4"]


def test_callable_condition(opendata_df):
    out = filter_tenders(opendata_df, {"awards.value.amount": lambda v: v > 100_000})
    assert list(out["id"]) == ["1", "2"]


def test_no_filter_returns_input(opendata_df):
    assert filter_tenders(opendata_df) is opendata_df


def test_unknown_column_and_operator(opendata_df):
    with pytest.raises(KeyError, match="nope"):
        filter_tenders(opendata_df, {"nope.x": 1})
    with pytest.raises(ValueError, match="Unknown operator"):
        filter_tenders(opendata_df, {"tender.title": {"like": "x"}})
    with pytest.raises(ValueError):
        filter_tenders(opendata_df, match="some", title="x")


def test_get_path_traverses_lists():
    obj = {"items": [{"c": {"id": 1}}, {"c": {"id": 2}}, {"x": 3}]}
    assert get_path(obj, ["items", "c", "id"]) == [1, 2]


def test_columns_needed():
    assert columns_needed(title_contains="x", award_amount_min=1) == {"tender", "awards"}
    assert columns_needed({"parties.roles": "buyer"}, buyer="x") == {"parties", "buyer"}
    assert columns_needed() == set()
