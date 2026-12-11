import json

import pytest

from pc_setup_manager.core import ai_tools, catalog_store
from pc_setup_manager.core.config import ConfigError


def test_default_ai_tools_valid_and_programs_exist():
    cat = ai_tools.load()
    assert len(cat.tools) >= 20 and cat.source == "기본 목록"
    keys = {p["key"] for p in catalog_store.load_defaults_dict()["programs"]}
    missing = [t.program for t in cat.tools if t.program and t.program not in keys]
    assert missing == []


def test_fetch_validates_and_caches():
    good = json.loads(ai_tools.defaults_path().read_text(encoding="utf-8"))
    good["updated_at"] = "2027-01-01"
    good["tools"].append({**good["tools"][0], "key": "brand_new", "added": "2027-01-01"})
    cat = ai_tools.fetch("https://example.com/ai_tools.json", opener=lambda u: json.dumps(good).encode())
    assert cat.source == "온라인 목록" and ai_tools.load().updated_at == "2027-01-01"
    new = [t.key for t in cat.tools if ai_tools.is_new(t, "2026-12-11", cat.baseline)]
    assert new == ["brand_new"]


@pytest.mark.parametrize("mut", [
    lambda d: d["tools"][0].update(url="http://insecure.example.com"),
    lambda d: d["tools"][0].update(kind="nope"),
    lambda d: d.update(schema_version=2),
])
def test_fetch_rejects_bad_feed(mut):
    d = json.loads(ai_tools.defaults_path().read_text(encoding="utf-8"))
    mut(d)
    with pytest.raises(ConfigError):
        ai_tools.fetch("https://example.com/x.json", opener=lambda u: json.dumps(d).encode())
    assert not ai_tools.cache_path().exists()


def test_fetch_requires_https():
    with pytest.raises(ConfigError):
        ai_tools.fetch("http://example.com/x.json", opener=lambda u: b"{}")


def test_default_feed_url_is_https():
    from pc_setup_manager.core.config import URL_RE
    assert URL_RE.match(ai_tools.DEFAULT_FEED_URL)
