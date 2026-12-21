from pathlib import Path

import pytest

from promo_filter.config import Config

ENV = {
    "TG_API_ID": "12345",
    "TG_API_HASH": "abc",
    "TG_BOT_TOKEN": "1:xyz",
    "TG_OWNER_ID": "999",
    "PROMO_DATA_DIR": "/tmp/promo",
}


def test_from_env_parses_values():
    config = Config.from_env(ENV)
    assert config.api_id == 12345
    assert config.owner_id == 999
    assert config.data_dir == Path("/tmp/promo")


def test_from_env_reports_missing_variable():
    env = {k: v for k, v in ENV.items() if k != "TG_BOT_TOKEN"}
    with pytest.raises(ValueError, match="TG_BOT_TOKEN"):
        Config.from_env(env)


def test_from_env_rejects_non_numeric_id():
    with pytest.raises(ValueError, match="TG_OWNER_ID"):
        Config.from_env({**ENV, "TG_OWNER_ID": "@eu"})


def test_data_dir_defaults_to_project():
    env = {k: v for k, v in ENV.items() if k != "PROMO_DATA_DIR"}
    assert Config.from_env(env).data_dir.joinpath("pyproject.toml").exists()
