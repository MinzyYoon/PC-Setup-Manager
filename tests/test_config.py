import json

import pytest

from pc_setup_manager.core import config as cfg


def test_catalog_loads_34_programs(config_dir):
    cat = cfg.load_catalog(config_dir)
    assert len(cat.programs) == 34
    assert {c.key for c in cat.categories} == {"basic", "dev", "ta", "ai"}


def test_required_and_default_selected_are_separate(config_dir):
    cat = cfg.load_catalog(config_dir)
    assert cat.by_key("alcapture").required is True
    for key in ("alcapture", "githubdesktop", "nodejs", "cursor", "claudecode", "renderdoc"):
        assert cat.by_key(key).default_selected["personal"], key
    assert cat.by_key("gitlens").default_selected["personal"] is False
    assert cat.by_key("nodejs").required is False  # 기본 체크지만 필수는 아님


def test_company_defaults_off_and_unverified(config_dir):
    cat = cfg.load_catalog(config_dir)
    for p in cat.programs:
        assert p.default_selected["company"] is False
        assert p.company_approval == "UNVERIFIED"
        assert not p.selectable_in("company")  # 승인 전에는 선택 불가


def test_install_type_and_method_are_separate(config_dir):
    cat = cfg.load_catalog(config_dir)
    gl = cat.by_key("gitlens")
    assert gl.install_type == "AUTO" and gl.installer["method"] == "vscode_extension"
    assert cat.by_key("epic").install_type == "SEMI_AUTO" and cat.by_key("epic").installer["method"] == "winget"
    for p in cat.programs:
        if p.install_type == "MANUAL":
            assert p.installer["method"] == "manual"


def test_versions(config_dir):
    cat = cfg.load_catalog(config_dir)
    vs = cat.by_key("visualstudio")
    assert vs.default_version == "2022"
    assert vs.winget_id_for(None) == "Microsoft.VisualStudio.2022.Community"
    assert vs.winget_id_for("2026") == "Microsoft.VisualStudio.Community"
    assert cat.by_key("python").winget_id_for("3.11") == "Python.Python.3.11"
    assert cat.by_key("blender").winget_id_for("lts-4.5") == "BlenderFoundation.Blender.LTS.4.5"


def test_ai_tools_not_company_candidates(config_dir):
    cat = cfg.load_catalog(config_dir)
    for key in ("cursor", "claudecode", "chatgpt", "githubdesktop"):
        assert not cat.by_key(key).visible_in("company")


def test_company_mode_excludes_career_personal(config_dir):
    company = cfg.load_mode("company", config_dir)
    personal = cfg.load_mode("personal", config_dir)
    assert not any(f.startswith(("03_Career", "04_Personal")) for f in company.folders)
    assert "03_Career" in personal.folders and "04_Personal" in personal.folders
    assert "00_PC_Setup/Release" in company.folders


def test_user_overrides_roundtrip(config_dir):
    cfg.save_user_overrides(personal_default_selected=["git", "vscode"],
                            company_approval={"git": "APPROVED", "vlc": "REJECTED", "bad": "NOPE"})
    cat = cfg.load_catalog(config_dir)
    assert [p.key for p in cat.programs if p.default_selected["personal"]] == ["git", "vscode"]
    assert cat.by_key("git").selectable_in("company")
    assert not cat.by_key("vlc").visible_in("company")
    # 저장해도 원본 programs.json은 바뀌지 않음
    raw = json.loads((config_dir / "programs.json").read_text(encoding="utf-8"))
    assert all(p["company"]["approval"] == "UNVERIFIED" for p in raw["programs"])


@pytest.mark.parametrize("mutate, msg", [
    (lambda d: d["programs"][0].update(install_type="FOO"), "install_type"),
    (lambda d: d["programs"][0]["installer"].update(method="choco"), "installer.method"),
    (lambda d: d["programs"].append(dict(d["programs"][0])), "중복"),
    (lambda d: d["programs"][0].update(depends_on=["nope"]), "depends_on"),
])
def test_validation_errors(config_dir, mutate, msg):
    d = json.loads((config_dir / "programs.json").read_text(encoding="utf-8"))
    mutate(d)
    with pytest.raises(cfg.ConfigError, match=msg):
        cfg.parse_catalog(d)
