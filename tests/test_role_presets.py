import json

import pytest

from pc_setup_manager.core import catalog_store as store
from pc_setup_manager.core import role_presets
from pc_setup_manager.core.config import ConfigError, load_catalog


def test_default_role_presets_reference_known_programs(config_dir):
    cat = load_catalog(config_dir)
    keys = {p.key for p in cat.programs}
    roles = role_presets.load()
    assert [r.key for r in roles] == ["basic", "artist", "ta", "developer", "ue_verse", "all"]
    for r in roles:
        assert set(r.programs) <= keys, r.key


def test_resolve_personal_includes_required_and_role(config_dir):
    cat = load_catalog(config_dir)
    roles = {r.key: r for r in role_presets.load()}
    required = {p.key for p in cat.programs if p.required}
    basic = role_presets.resolve(roles["basic"], cat, "personal")
    assert basic.keys == required
    artist = role_presets.resolve(roles["artist"], cat, "personal")
    assert {"maya", "3dsmax", "zbrush", "blender"} <= artist.keys and required <= artist.keys
    everything = role_presets.resolve(roles["all"], cat, "personal")
    assert everything.keys == {p.key for p in cat.programs if p.selectable_in("personal")}


def test_resolve_company_only_approved(config_dir):
    cat = load_catalog(config_dir)
    ta = next(r for r in role_presets.load() if r.key == "ta")
    res = role_presets.resolve(ta, cat, "company")
    assert res.keys == set()  # 기본값은 모두 UNVERIFIED
    assert "maya" in res.not_selectable and "cursor" not in res.not_selectable  # cursor는 회사 후보 아님(숨김)


def test_user_override_and_validation(tmp_path):
    store.active_path()  # 사용자 폴더 생성
    role_presets.user_path().write_text(json.dumps(
        {"schema_version": 1, "presets": [{"key": "basic", "name": "예전 기본", "programs": []},
                                          {"key": "mine", "name": "내 구성", "programs": ["git", "nope"], "custom": True}]}),
        encoding="utf-8")
    roles = role_presets.load()
    keys = [r.key for r in roles]
    assert keys[-1] == "mine" and keys.count("basic") == 1  # 기본 프리셋은 앱의 최신 정의, 사용자 파일에서는 내 프리셋만
    assert next(r for r in roles if r.key == "basic").name != "예전 기본"
    with pytest.raises(ConfigError):
        role_presets.parse({"schema_version": 1, "presets": [{"key": "A B", "name": "x"}]})


def test_missing_programs_added_from_defaults_without_touching_existing():
    data = store.load_active_dict()
    data["programs"] = [p for p in data["programs"] if p["key"] not in ("maya", "krita")]
    data["categories"] = [c for c in data["categories"] if c["key"] != "art"]
    for p in data["programs"]:
        if p["category"] == "art":
            p["category"] = "ta"
    data["programs"][0]["name"] = "내가 바꾼 이름"
    new, added = store.add_from_defaults(data, ["maya", "krita", "git"])
    assert added == ["maya", "krita"]
    assert new["programs"][0]["name"] == "내가 바꾼 이름"
    assert any(c["key"] == "art" for c in new["categories"])
    store.save_active(new, previous=data)
