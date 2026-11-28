import pytest

from seao_api import cli


def test_parse_cli_criteria_names_and_types():
    out = cli.parse_cli_criteria(
        ["regIds=6,13", "catIds=43", "searchDoc=oui", "open_on=", "suffix=mtl", "details=false",
         "isArchive=false"])
    assert out == {
        "regions": [6, 13], "categories": [43], "search_in_documents": True, "open_on": "",
        "suffix": "mtl", "details": False, "extra": {"isArchive": "false"},
    }


def test_parse_cli_criteria_query_string_form():
    assert cli.parse_cli_criteria(["regIds=6&13&catIds=43"]) == {"regions": [6, 13], "categories": [43]}
    with pytest.raises(ValueError):
        cli.parse_cli_criteria(["regIds"])
    with pytest.raises(ValueError, match="regIds"):
        cli.parse_cli_criteria(["regIds=montreal"])


def test_parse_filter_cli():
    filters, opts = cli.parse_filter_cli([
        "title_contains=véhicule,voiture", "title_regex=(?i)^(?!.*pièce).*$",
        "award_amount_min=100000", "tender_start_min=2025-01-01", "awards_exists=yes",
        "tender.items.classification.id_startswith=7612", "suffix=x", "delay=0.5",
    ])
    assert filters == {
        "title_contains": ["véhicule", "voiture"],
        "title_regex": "(?i)^(?!.*pièce).*$",
        "award_amount_min": 100000,
        "tender_start_min": "2025-01-01",
        "awards_exists": True,
        "tender__items__classification__id_startswith": "7612",
    }
    assert opts == {"suffix": "x", "delay": 0.5}


def test_parse_filter_cli_bad_regex_mentions_quoting():
    with pytest.raises(ValueError, match="single quotes"):
        cli.parse_filter_cli(["title_regex=(?!.*"])


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "seao" in capsys.readouterr().out


def test_paths_command(tmp_path, capsys):
    assert cli.main(["paths", "--data-dir", str(tmp_path / "ws")]) == 0
    out = capsys.readouterr().out
    assert str(tmp_path / "ws") in out
    assert str(tmp_path / "ws" / "opendata") in out


def test_options_after_key_values_are_accepted(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr("seao_api.save_open_tenders", lambda **kw: seen.update(kw) or "x")
    assert cli.main(["open", "regIds=6", "--output-dir", str(tmp_path), "catIds=43", "-q"]) == 0
    assert seen == {"regions": [6], "categories": [43]}


def test_unknown_option_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        cli.main(["open", "--nope"])
    assert exc.value.code == 2


def test_runtime_errors_exit_1(capsys):
    assert cli.main(["avis", "not-a-uuid"]) == 1
    assert "error:" in capsys.readouterr().err
    assert cli.main(["avis", "ef852c0d-e273-4d40-9119-68e1847e020a", "foo=1"]) == 1
    assert cli.main(["detailed"]) == 1
