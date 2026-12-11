from pathlib import Path

from pc_setup_manager.core import config as cfg
from pc_setup_manager.core import layouts
from pc_setup_manager.core.actions import Check, Status
from pc_setup_manager.core.executor import Executor
from pc_setup_manager.core.folder_manager import FolderTarget, build_folder_plan
from pc_setup_manager.core.run_log import RunLogger


def _run(mode, tmp_path, config_dir, templates_dir, year=2026):
    plan = build_folder_plan(layouts.load_mode(mode, config_dir), FolderTarget(tmp_path, year), templates_dir)
    return plan, Executor().run(plan)


def test_personal_structure(tmp_path, config_dir, templates_dir):
    plan, summary = _run("personal", tmp_path, config_dir, templates_dir)
    root = tmp_path / "2026"
    for d in ("00_PC_Setup/Logs", "00_PC_Setup/Release", "01_Work", "02_Projects", "03_Documents",
              "04_Personal", "99_Temp/Downloads", "99_Temp/Captures"):
        assert (root / d).is_dir(), d
    readme = (root / "00_PC_Setup/README.md").read_text(encoding="utf-8")
    assert "2026" in readme and "개인 PC" in readme and "{year}" not in readme
    assert summary[Status.FAILED] == 0


def test_company_structure_has_no_career_personal(tmp_path, config_dir, templates_dir):
    _run("company", tmp_path, config_dir, templates_dir)
    root = tmp_path / "2026"
    assert (root / "01_Work").is_dir() and (root / "99_Temp").is_dir()
    assert not (root / "03_Career").exists()
    assert not (root / "04_Personal").exists()


def test_rerun_skips_everything(tmp_path, config_dir, templates_dir):
    _run("personal", tmp_path, config_dir, templates_dir)
    plan, summary = _run("personal", tmp_path, config_dir, templates_dir)
    assert plan.count(Check.TODO) == 0
    assert summary[Status.SUCCESS] == 0
    assert summary[Status.ALREADY_EXISTS] == len(plan.items)


def test_existing_files_not_overwritten(tmp_path, config_dir, templates_dir):
    root = tmp_path / "2026"
    (root / "00_PC_Setup").mkdir(parents=True)
    mine = root / "00_PC_Setup" / "README.md"
    mine.write_text("내가 쓴 내용", encoding="utf-8")
    keep = root / "01_Work" / "project.txt"
    keep.parent.mkdir()
    keep.write_text("작업 파일", encoding="utf-8")
    _, summary = _run("personal", tmp_path, config_dir, templates_dir)
    assert mine.read_text(encoding="utf-8") == "내가 쓴 내용"
    assert keep.read_text(encoding="utf-8") == "작업 파일"
    assert summary[Status.FAILED] == 0


def test_conflict_is_reported_not_replaced(tmp_path, config_dir, templates_dir):
    root = tmp_path / "2026"
    root.mkdir()
    blocker = root / "01_Work"
    blocker.write_text("같은 이름의 파일", encoding="utf-8")
    plan, summary = _run("personal", tmp_path, config_dir, templates_dir)
    assert blocker.is_file() and blocker.read_text(encoding="utf-8") == "같은 이름의 파일"
    assert summary[Status.FAILED] == 1  # 해당 항목만 실패, 나머지는 계속
    assert (root / "02_Projects").is_dir()


def test_one_failure_does_not_stop_others(tmp_path, config_dir, templates_dir, monkeypatch):
    from pc_setup_manager.core import actions

    plan = build_folder_plan(layouts.load_mode("personal", config_dir), FolderTarget(tmp_path, 2026), templates_dir)
    target = plan.items[3].action
    monkeypatch.setattr(target, "apply", lambda: (_ for _ in ()).throw(PermissionError("거부됨")))
    summary = Executor().run(plan)
    assert summary[Status.FAILED] == 1
    assert summary[Status.SUCCESS] == len(plan.items) - 1


def test_run_log_written_and_copied(tmp_path, config_dir, templates_dir):
    logger = RunLogger("folders", tmp_path / "applogs")
    plan = build_folder_plan(layouts.load_mode("personal", config_dir), FolderTarget(tmp_path, 2026), templates_dir)
    Executor(logger).run(plan)
    assert logger.text_path.exists() and logger.json_path.exists()
    copied = logger.copy_to(tmp_path / "2026" / "00_PC_Setup" / "Logs")
    assert copied and copied.exists()
    assert logger.copy_to(tmp_path / "2026" / "00_PC_Setup" / "Logs") is None  # 두 번째는 덮어쓰지 않음


def test_folder_target_without_year(tmp_path, config_dir, templates_dir):
    import pytest

    from pc_setup_manager.core.config import ConfigError
    from pc_setup_manager.core.folder_manager import check_root_name

    assert FolderTarget(tmp_path, 2026).year_root == tmp_path / "2026"
    assert FolderTarget(tmp_path, 2026, "Workspace").year_root == tmp_path / "Workspace"
    assert FolderTarget(tmp_path, 2026, "").year_root == tmp_path
    plan = build_folder_plan(layouts.load_mode("personal", config_dir), FolderTarget(tmp_path, 2026, ""), templates_dir)
    plan.refresh()
    assert any(str(i.action.describe()).find("00_PC_Setup") >= 0 for i in plan.items)
    for bad in ("a/b", "..", "CON", "x:y", "name."):
        with pytest.raises(ConfigError):
            check_root_name(bad)
    assert check_root_name("  ") == ""
