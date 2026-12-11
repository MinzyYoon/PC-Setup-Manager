import copy
import json

import pytest

from pc_setup_manager.core import catalog_store as store
from pc_setup_manager.core.config import ConfigError


def test_first_run_copies_defaults_and_defaults_untouched():
    before = store.defaults_path().read_bytes()
    data = store.load_active_dict()
    assert store.active_path().exists() and len(data["programs"]) == 92
    data["programs"] = data["programs"][:3]
    store.save_active(data, previous=store.load_active_dict())
    assert store.defaults_path().read_bytes() == before  # 기본 목록 보존
    assert len(store.load_active_dict()["programs"]) == 3


def test_save_validates_and_backs_up():
    cur = store.load_active_dict()
    bad = copy.deepcopy(cur)
    bad["programs"][0]["install_type"] = "NOPE"
    with pytest.raises(ConfigError):
        store.save_active(bad, previous=cur)
    assert store.load_active_dict() == cur  # 실패 시 변경 없음
    new = copy.deepcopy(cur)
    new["programs"][0]["name"] = "Chrome 수정"
    _, backup = store.save_active(new, previous=cur)
    assert backup and json.loads(backup.read_text(encoding="utf-8")) == cur
    assert store.load_active_dict()["programs"][0]["name"] == "Chrome 수정"


def test_company_approval_cannot_be_bypassed():
    cur = store.load_active_dict()
    approved = copy.deepcopy(cur)
    for p in approved["programs"]:
        if p["key"] in ("git", "vlc"):
            p["company"]["approval"] = "APPROVED"
    store.save_active(approved, previous=cur)
    cur = store.load_active_dict()
    assert next(p for p in cur["programs"] if p["key"] == "git")["company"]["approval"] == "APPROVED"

    edited = copy.deepcopy(cur)
    git = next(p for p in edited["programs"] if p["key"] == "git")
    git["installer"]["winget_id"] = "Other.Git"           # 설치 정의 변경
    vlc = next(p for p in edited["programs"] if p["key"] == "vlc")
    vlc["name"] = "VLC Player"                            # 이름만 변경
    new = store.new_program_template("mytool", "My Tool", "basic")
    new["company"].update(candidate=True, approval="APPROVED")
    new["default_selected"]["company"] = True
    new["official_url"] = "https://example.com/download"
    edited["programs"].append(new)
    store.save_active(edited, previous=cur)
    saved = {p["key"]: p for p in store.load_active_dict()["programs"]}
    assert saved["git"]["company"]["approval"] == "UNVERIFIED"
    assert saved["git"]["verification"]["package_query"] == "unverified"
    assert saved["vlc"]["company"]["approval"] == "APPROVED"
    assert saved["mytool"]["company"]["approval"] == "UNVERIFIED"
    assert saved["mytool"]["default_selected"]["company"] is False


def test_new_auto_program_not_trusted_until_verified():
    cur = store.load_active_dict()
    data = copy.deepcopy(cur)
    p = store.new_program_template("newapp", "New App", "basic")
    p.update(install_type="AUTO", installer={"method": "winget", "winget_id": "Vendor.NewApp", "source": "winget"},
             official_url="https://example.com")
    p["verification"]["package_query"] = "verified"  # 거짓 표시
    data["programs"].append(p)
    cat, _ = store.save_active(data, previous=cur)
    assert not cat.by_key("newapp").package_verified
    data = store.load_active_dict()
    np_ = next(x for x in data["programs"] if x["key"] == "newapp")
    store.mark_verified(np_, True)
    cat, _ = store.save_active(data, previous=store.load_active_dict())
    assert cat.by_key("newapp").package_verified


def test_export_import_restore(tmp_path):
    cur = store.load_active_dict()
    out = store.export_to(cur, tmp_path / "e.json")
    with pytest.raises(FileExistsError):
        store.export_to(cur, out)
    tampered = json.loads(out.read_text(encoding="utf-8"))
    for p in tampered["programs"]:
        p["company"]["approval"] = "APPROVED"
        if p["key"] == "chrome":
            p["installer"]["winget_id"] = "Fake.Chrome"
    (tmp_path / "t.json").write_text(json.dumps(tampered), encoding="utf-8")
    data, reset = store.import_from(tmp_path / "t.json", cur)
    chrome = next(p for p in data["programs"] if p["key"] == "chrome")
    assert chrome["company"]["approval"] == "UNVERIFIED" and "chrome" in reset
    store.save_active({**cur, "programs": cur["programs"][:2]}, previous=cur)
    cat, backup = store.restore_defaults()
    assert len(cat.programs) == 92 and backup.exists()


def test_merge_adds_new_default_programs_but_not_deleted(tmp_path):
    import copy as _c
    from pc_setup_manager.core import catalog_store as st
    defaults = st.load_defaults_dict()
    old = _c.deepcopy(defaults)
    # 예전 버전 목록: 협업 카테고리 없음, 설명 없음
    old["programs"] = [p for p in old["programs"] if p["category"] != "comm"]
    old["categories"] = [c for c in old["categories"] if c["key"] != "comm"]
    for p in old["programs"]:
        p.pop("description", None)
    merged, added = st.merge_new_defaults(old, defaults)
    assert "slack" in added and any(c["key"] == "comm" for c in merged["categories"])
    assert all(p.get("description") for p in merged["programs"])
    st.parse_catalog(merged)
    # 사용자가 지운 항목은 다시 넣지 않음
    merged["programs"] = [p for p in merged["programs"] if p["key"] != "slack"]
    again, added2 = st.merge_new_defaults(merged, defaults)
    assert "slack" not in {p["key"] for p in again["programs"]} and not [k for k in added2 if not k.startswith("(")]


def test_load_active_upgrades_old_user_file(isolated_user_dir):
    import json
    from pc_setup_manager.core import catalog_store as st
    d = st.load_defaults_dict()
    d["programs"] = [p for p in d["programs"] if p["key"] != "notion"]
    st.active_path().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    data = st.load_active_dict()
    assert "notion" in {p["key"] for p in data["programs"]}
    assert any(st.backup_dir().glob("programs_*.json"))


def test_untouched_default_items_follow_new_definition():
    import copy as _c
    from pc_setup_manager.core import catalog_store as st
    new_def = st.load_defaults_dict()
    old_def = _c.deepcopy(new_def)
    kakao = next(p for p in old_def["programs"] if p["key"] == "kakaotalk")
    kakao["install_type"] = "SEMI_AUTO"  # 예전 정의
    git = next(p for p in old_def["programs"] if p["key"] == "git")
    git["name"] = "Git"
    first, _ = st.merge_new_defaults(old_def, old_def)  # 예전 버전에서 서명 기록
    user = _c.deepcopy(first)
    next(p for p in user["programs"] if p["key"] == "git")["name"] = "내 Git"  # 사용자가 고친 항목
    merged, changed = st.merge_new_defaults(user, new_def)
    assert next(p for p in merged["programs"] if p["key"] == "kakaotalk")["install_type"] == "MANUAL"
    assert next(p for p in merged["programs"] if p["key"] == "git")["name"] == "내 Git"
    assert "kakaotalk" in changed
