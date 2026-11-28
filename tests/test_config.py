import warnings
from pathlib import Path

import pytest

import seao_api
from seao_api import config
from seao_api.exceptions import DataLocationWarning, SEAOWarning


def test_defaults(tmp_path):
    out = config.resolve_output_dir()
    assert out.path == tmp_path / "seao_data"
    assert out.source == "default"
    od = config.resolve_opendata_dir()
    assert od.path == tmp_path / "userdata" / "opendata"
    assert od.source == "default"
    assert config.opendata_path() == od.path / "opendata.parquet"


def test_resolution_order(tmp_path, monkeypatch):
    monkeypatch.setenv("SEAO_DATA_DIR", str(tmp_path / "envdata"))
    assert config.output_dir() == tmp_path / "envdata"
    assert config.opendata_dir() == tmp_path / "envdata" / "opendata"

    monkeypatch.setenv("SEAO_OUTPUT_DIR", str(tmp_path / "envout"))
    monkeypatch.setenv("SEAO_OPENDATA_DIR", str(tmp_path / "envod"))
    assert config.output_dir() == tmp_path / "envout"
    assert config.opendata_dir() == tmp_path / "envod"

    seao_api.configure(data_dir=tmp_path / "cfg")
    assert config.output_dir() == tmp_path / "cfg"
    assert config.opendata_dir() == tmp_path / "cfg" / "opendata"

    seao_api.configure(opendata_dir=tmp_path / "cfg_od")
    assert config.opendata_dir() == tmp_path / "cfg_od"
    assert config.resolve_opendata_dir().source == "configure"

    assert config.output_dir(tmp_path / "arg") == tmp_path / "arg"
    assert config.resolve_output_dir("x").source == "argument"

    seao_api.configure(output_dir=None)  # back to the environment
    assert config.output_dir() == tmp_path / "envout"


def test_relative_paths_are_made_absolute(tmp_path):
    seao_api.configure(output_dir="rel/out")
    assert config.output_dir() == tmp_path / "rel" / "out"
    assert config.output_dir().is_absolute()


def test_ensure_output_dir_creates(tmp_path):
    path = config.ensure_output_dir()
    assert path.is_dir()


def test_opendata_default_location_warns(tmp_path):
    with pytest.warns(DataLocationWarning, match="opendata_dir"):
        path = config.ensure_opendata_dir()
    assert path.is_dir()


def test_opendata_chosen_location_does_not_warn(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DataLocationWarning)
        config.ensure_opendata_dir(tmp_path / "mine")


def test_low_disk_space_warns(tmp_path, monkeypatch):
    class Usage:
        free = 10 * 1024**2

    monkeypatch.setattr(config.shutil, "disk_usage", lambda _p: Usage())
    with pytest.warns(DataLocationWarning, match="free"):
        config.check_free_space(tmp_path, config.MIN_FREE_BYTES_OPENDATA)


def test_requests_per_second(monkeypatch):
    assert config.requests_per_second() == config.DEFAULT_REQUESTS_PER_SECOND
    monkeypatch.setenv("SEAO_REQUESTS_PER_SECOND", "1.5")
    assert config.requests_per_second() == 1.5
    seao_api.configure(requests_per_second=0.5)
    assert config.requests_per_second() == 0.5
    with pytest.raises(ValueError):
        seao_api.configure(requests_per_second=0)
    with pytest.warns(SEAOWarning, match="public service"):
        seao_api.configure(requests_per_second=20)


def test_user_agent_is_honest(monkeypatch):
    assert config.user_agent().startswith("seao-api/")
    assert "Mozilla" not in config.user_agent()
    monkeypatch.setenv("SEAO_USER_AGENT", "my-research-project/1.0 (me@example.org)")
    assert config.user_agent() == "my-research-project/1.0 (me@example.org)"
    seao_api.configure(user_agent="other/2")
    assert config.user_agent() == "other/2"


def test_shared_limiter_follows_configuration():
    from seao_api._http import shared_rate_limiter

    seao_api.configure(requests_per_second=1)
    assert shared_rate_limiter().requests_per_second == 1
    seao_api.configure(requests_per_second=3)
    assert shared_rate_limiter().requests_per_second == 3
    assert shared_rate_limiter() is shared_rate_limiter()


def test_describe_lists_both_locations():
    info = config.describe()
    assert set(info) == {"output_dir", "opendata_dir"}
    assert all(isinstance(v.path, Path) for v in info.values())
