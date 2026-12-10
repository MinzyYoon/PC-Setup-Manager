import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(autouse=True)
def isolated_user_dir(tmp_path, monkeypatch):
    d = tmp_path / "userdata"
    monkeypatch.setenv("PCSM_CONFIG_HOME", str(d))
    return d


@pytest.fixture
def config_dir():
    return ROOT / "configs"


@pytest.fixture
def templates_dir():
    return ROOT / "templates"
