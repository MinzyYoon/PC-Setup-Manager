import copy
import json

import pytest

from pc_setup_manager.core import layouts
from pc_setup_manager.core.actions import Status
from pc_setup_manager.core.config import ConfigError
from pc_setup_manager.core.executor import Executor
from pc_setup_manager.core.folder_manager import FolderTarget, build_folder_plan
from pc_setup_manager.core.self_archive import CopyTree, build_archive_plan


def _run(mode_cfg, base, year, templates_dir, lib=None):
    plan = build_folder_plan(mode_cfg, FolderTarget(base, year), templates_dir, lib)
    return plan, Executor().run(plan)


def test_creates_everything_without_existing_parents(tmp_path, templates_dir):
    base = tmp_path / "not" / "yet" / "there"
    _, s = _run(layouts.load_active()["personal"], base, 2026, templates_dir)
    assert s[Status.FAILED] == 0 and (base / "2026" / "99_Temp" / "Unsorted").is_dir()


def _minzy(mode="personal"):
    from pc_setup_manager.core import folder_presets
    fp = next(p for p in folder_presets.load() if p.key == "pc_minzy")
    return folder_presets.build_mode(fp, mode, layouts.load_active()[mode])[0]


def test_library_created_once_and_reused_next_year(tmp_path, templates_dir):
    mode = _minzy()
    plan, _ = _run(mode, tmp_path, 2026, templates_dir)
    lib = plan.meta["library_target"]
    assert lib == tmp_path / "2026" / "02_Projects" / "00_Library"
    assert lib.is_dir() and (lib / "README.md").is_file()
    assert not any(x.is_dir() for x in lib.iterdir())  # 폴더만 만들고 하위 구성은 사용자 몫 (예: 언리얼 플러그인)
    plan27, _ = _run(mode, tmp_path, 2027, templates_dir, lib)
    assert plan27.meta.get("library_reused") == lib and "library_target" not in plan27.meta
    assert not (tmp_path / "2027" / "02_Projects" / "00_Library").exists()  # 중복 생성·복사 없음
    assert (tmp_path / "2027" / "01_Work").is_dir()  # 같은 구조를 연도만 바꿔 재사용


def test_company_has_no_personal_career_library(tmp_path, templates_dir):
    mode = layouts.load_active()["company"]
    plan, _ = _run(mode, tmp_path, 2026, templates_dir, tmp_path / "somewhere")
    root = tmp_path / "2026"
    assert not (root / "03_Career").exists() and not (root / "04_Personal").exists()
    assert not (root / "02_Projects" / "00_Library").exists()
    assert "library_target" not in plan.meta and "library_reused" not in plan.meta


@pytest.mark.parametrize("folder, msg", [
    ("../escape", "상위"), ("bad:name", "쓸 수 없습니다"), ("CON", "예약어"), ("trail.", "끝날"), ("", "빈"),
])
def test_layout_validation(folder, msg):
    d = layouts.load_active_dict()
    d["layouts"]["personal"]["folders"].append(folder)
    with pytest.raises(ConfigError, match=msg):
        layouts.parse_layouts(d)


def test_company_layout_cannot_include_personal_folders():
    d = layouts.load_active_dict()
    d["layouts"]["company"]["folders"].append("04_Personal")
    with pytest.raises(ConfigError, match="회사"):
        layouts.save_active(d)
    d = layouts.load_active_dict()
    d["layouts"]["company"]["library"] = {"enabled": True, "default_relative": "02_Projects/00_Library"}
    parsed, _ = layouts.save_active(d)
    assert parsed["company"].library.enabled is False


def test_edit_save_backup_and_disk_untouched(tmp_path, templates_dir):
    _run(layouts.load_active()["personal"], tmp_path, 2026, templates_dir)
    (tmp_path / "2026" / "01_Work" / "keep.txt").write_text("업무", encoding="utf-8")
    d = layouts.load_active_dict()
    f = d["layouts"]["personal"]["folders"]
    f[f.index("01_Work")] = "01_Jobs"           # 이름 변경
    f.remove("04_Personal")                      # 삭제
    f.append("02_Projects/Shader_Lab")           # 하위 폴더 추가
    _, backup = layouts.save_active(d)
    assert backup and backup.exists()
    plan, s = _run(layouts.load_active()["personal"], tmp_path, 2026, templates_dir)
    root = tmp_path / "2026"
    assert (root / "01_Work" / "keep.txt").read_text(encoding="utf-8") == "업무"  # 기존 폴더/파일 그대로
    assert (root / "04_Personal").is_dir()
    assert (root / "01_Jobs").is_dir() and (root / "02_Projects" / "Shader_Lab").is_dir()


def test_preset_and_restore(tmp_path):
    d = layouts.load_active_dict()
    d["layouts"]["personal"]["folders"].append("05_Extra")
    p = layouts.save_preset(d, tmp_path / "preset.json")
    with pytest.raises(FileExistsError):
        layouts.save_preset(d, p)
    layouts.save_active(layouts.load_preset(p))
    assert "05_Extra" in layouts.load_active()["personal"].folders
    parsed, _ = layouts.restore_defaults()
    assert "05_Extra" not in parsed["personal"].folders
    assert json.loads(layouts.defaults_path().read_text(encoding="utf-8"))  # 기본 파일 보존


def test_self_archive_copies_new_files_only(tmp_path):
    src = tmp_path / "app"
    (src / "src").mkdir(parents=True)
    (src / "src" / "a.py").write_text("A", encoding="utf-8")
    (src / "__pycache__").mkdir()
    (src / "__pycache__" / "x.pyc").write_bytes(b"x")
    dst = tmp_path / "2026" / "00_PC_Setup" / "PC_Setup_Manager"
    (dst / "src").mkdir(parents=True)
    (dst / "src" / "a.py").write_text("내 수정본", encoding="utf-8")
    (src / "b.txt").write_text("B", encoding="utf-8")
    r = CopyTree(src, dst).apply()
    assert r.status is Status.SUCCESS
    assert (dst / "src" / "a.py").read_text(encoding="utf-8") == "내 수정본"  # 덮어쓰지 않음
    assert (dst / "b.txt").exists() and not (dst / "__pycache__").exists()
    assert CopyTree(src, dst).apply().status is Status.ALREADY_EXISTS


def test_self_archive_destination_inside_source_is_skipped(tmp_path):
    src = tmp_path / "repo"
    src.mkdir()
    (src / "f.txt").write_text("1", encoding="utf-8")
    dst = src / "out" / "copy"
    CopyTree(src, dst).apply()
    assert (dst / "f.txt").exists() and not (dst / "out").exists()


def test_archive_plan_snapshots_configs(tmp_path):
    plan = build_archive_plan(FolderTarget(tmp_path, 2026))
    Executor().run(plan)
    cfgs = list((tmp_path / "2026" / "00_PC_Setup" / "Configs").glob("*.json"))
    assert {p.name.split("_2")[0] for p in cfgs} == {"programs", "folder_layouts"}
    assert (tmp_path / "2026" / "00_PC_Setup" / "PC_Setup_Manager" / "src" / "pc_setup_manager" / "main.py").exists()


def test_portable_root_detection(tmp_path, monkeypatch):
    import sys

    from pc_setup_manager.core import paths, self_archive

    root = tmp_path / "PC_Setup_Portable"
    (root / "runtime").mkdir(parents=True)
    (root / "app").mkdir()
    (root / "PC_Setup.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(root / "runtime" / "pythonw.exe"))
    assert paths.portable_root() == root.resolve()
    assert self_archive.app_source() == (root.resolve(), "portable")
    (root / "PC_Setup.exe").unlink()
    assert paths.portable_root() is None


def test_folder_presets_valid_for_both_modes(config_dir):
    from pc_setup_manager.core import folder_presets, layouts

    presets = folder_presets.load()
    assert [p.key for p in presets] == ["standard", "simple", "artist", "ta", "developer", "pc_minzy"]
    modes = layouts.load_active()
    for p in presets:
        personal, _ = folder_presets.build_mode(p, "personal", modes["personal"])
        company, removed = folder_presets.build_mode(p, "company", modes["company"])
        assert "00_PC_Setup" in personal.folders and not company.library.enabled
        assert all("personal" not in f.lower() and "career" not in f.lower() for f in company.folders)


def test_pc_minzy_preset_keeps_original_structure():
    m = _minzy()
    for f in ("03_Career", "04_Personal/Photos", "04_Personal/Videos", "99_Temp/Recordings"):
        assert f in m.folders
    assert m.library.enabled
    c = _minzy("company")
    assert not any(f.startswith(("03_Career", "04_Personal")) for f in c.folders) and not c.library.enabled
