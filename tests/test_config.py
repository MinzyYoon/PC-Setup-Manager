import json

import pytest

from pc_setup_manager.core import config as cfg
from pc_setup_manager.core import layouts


def test_catalog_loads_83_programs(config_dir):
    cat = cfg.load_catalog(config_dir)
    assert len(cat.programs) == 98
    assert {c.key for c in cat.categories} == {"basic", "office", "comm", "dev", "art", "ta", "ai", "game"}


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
    company = layouts.load_mode("company", config_dir)
    personal = layouts.load_mode("personal", config_dir)
    assert not any(f.startswith(("03_Career", "04_Personal")) for f in company.folders)
    assert "04_Personal" in personal.folders and "03_Documents" in personal.folders
    assert "00_PC_Setup/Release" in company.folders


@pytest.mark.parametrize("mutate, msg", [
    (lambda d: d["programs"][0].update(install_type="FOO"), "install_type"),
    (lambda d: d["programs"][0]["installer"].update(method="choco"), "installer.method"),
    (lambda d: d["programs"].append(dict(d["programs"][0])), "중복"),
    (lambda d: d["programs"][0].update(depends_on=["nope"]), "depends_on"),
])
def test_validation_errors(config_dir, mutate, msg):
    d = json.loads((config_dir / "defaults" / "programs.json").read_text(encoding="utf-8"))
    mutate(d)
    with pytest.raises(cfg.ConfigError, match=msg):
        cfg.parse_catalog(d)


@pytest.mark.parametrize("mutate, msg", [
    (lambda p: p["installer"].update(command="calc.exe"), "허용하지 않는"),
    (lambda p: p["installer"].update(override="/S & del C:\\x"), "사용할 수 없는 문자"),
    (lambda p: p["installer"].update(override="--force"), "우회"),
    (lambda p: p["installer"].update(source="mysource"), "공식"),
    (lambda p: p.update(detect=[{"type": "command", "command": "powershell -c evil"}]), "허용 목록"),
    (lambda p: p.update(official_url="http://example.com"), "https"),
    (lambda p: p.update(key="Bad Key"), "key"),
])
def test_no_arbitrary_commands(config_dir, mutate, msg):
    d = json.loads((config_dir / "defaults" / "programs.json").read_text(encoding="utf-8"))
    git = next(p for p in d["programs"] if p["key"] == "git")
    mutate(git)
    with pytest.raises(cfg.ConfigError, match=msg):
        cfg.parse_catalog(d)


def test_package_verified_tied_to_ids(config_dir):
    d = json.loads((config_dir / "defaults" / "programs.json").read_text(encoding="utf-8"))
    cat = cfg.parse_catalog(d)
    assert cat.by_key("git").package_verified and cat.by_key("visualstudio").package_verified
    git = next(p for p in d["programs"] if p["key"] == "git")
    git["installer"]["winget_id"] = "Evil.Package"  # JSON 직접 수정
    assert not cfg.parse_catalog(d).by_key("git").package_verified


def test_self_test_reads_bundled_defaults(capsys):
    from pc_setup_manager.main import self_test

    assert self_test() == 0
    assert "self-test OK" in capsys.readouterr().out


def test_every_default_program_has_description(config_dir):
    cat = cfg.load_catalog(config_dir)
    assert all(p.description for p in cat.programs)


def test_description_validation():
    import copy
    import json

    from pc_setup_manager.core import catalog_store as store
    from pc_setup_manager.core.config import ConfigError, parse_catalog

    data = copy.deepcopy(store.load_defaults_dict())
    data["programs"][0]["description"] = "줄\n바꿈"
    with pytest.raises(ConfigError):
        parse_catalog(data)


def test_sizes_and_format(config_dir):
    from pc_setup_manager.core import config as c
    cat = c.load_catalog(config_dir)
    assert all(p.approx_size_mb is not None for p in cat.programs)
    assert c.format_size(1500) == "1.5GB" and c.format_size(60000) == "60GB" and c.format_size(300) == "300MB"
    assert c.format_size(0).startswith("설치 없음")
