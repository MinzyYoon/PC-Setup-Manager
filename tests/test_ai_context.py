import json
from pathlib import Path

from pc_setup_manager.core import ai_context
from pc_setup_manager.core.folder_manager import FolderTarget, build_folder_plan
from pc_setup_manager.core.layouts import parse_layout

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def _layout(mode="personal"):
    return parse_layout(mode, {"display_name": "개인 PC" if mode == "personal" else "회사 PC",
                               "folders": ["00_PC_Setup", "00_PC_Setup/Logs", "01_Work", "99_Temp", "99_Temp/Unsorted"],
                               "files": {}, "library": {}})


def test_purpose_strips_number_prefix():
    assert "업무" in ai_context.purpose_of("01_Work")
    assert "임시" in ai_context.purpose_of("99_Temp")
    assert ai_context.purpose_of("05_Whatever") == ""


def test_folder_plan_adds_agents_and_claude(tmp_path):
    plan = build_folder_plan(_layout(), FolderTarget(tmp_path, 2026, "Work"), TEMPLATES)
    files = {i.action.path.name: i.action for i in plan.items if i.action.category == "file"}
    assert {"AGENTS.md", "CLAUDE.md"} <= set(files)
    agents = files["AGENTS.md"].content
    assert "`01_Work/`" in agents and "{folder_tree}" not in agents and "{mode_rules}" not in agents
    assert str(tmp_path / "Work") in agents
    assert "@AGENTS.md" in files["CLAUDE.md"].content


def test_company_rules_in_agents(tmp_path):
    plan = build_folder_plan(_layout("company"), FolderTarget(tmp_path, 2026, ""), TEMPLATES)
    agents = next(i.action for i in plan.items if getattr(i.action, "path", None) == tmp_path / "AGENTS.md")
    assert "보안 정책" in agents.content


def test_ai_files_can_be_turned_off(tmp_path):
    plan = build_folder_plan(_layout(), FolderTarget(tmp_path, 2026, ""), TEMPLATES, include_ai_files=False)
    assert not any(getattr(i.action, "path", Path()).name == "AGENTS.md" for i in plan.items)


def _env(tmp_path):
    return ai_context.build_environment(mode="personal", mode_name="개인 PC", root=tmp_path, folders=["01_Work"],
                                        library_path=None, programs=[], winget_version="v1.9", is_admin_member=True)


def test_write_environment_backs_up_previous(tmp_path):
    ok, _ = ai_context.write_environment(tmp_path, _env(tmp_path))
    assert ok
    data = json.loads((tmp_path / "ENVIRONMENT.json").read_text(encoding="utf-8"))
    assert data["generated_by"] == "PC Setup Manager" and data["folders"][0]["path"] == "01_Work"
    ok, _ = ai_context.write_environment(tmp_path, _env(tmp_path))
    assert ok and len(list((tmp_path / "Logs").glob("ENVIRONMENT_*.json"))) == 1


def test_write_environment_keeps_user_file(tmp_path):
    (tmp_path / "ENVIRONMENT.json").write_text('{"mine": true}', encoding="utf-8")
    ok, msg = ai_context.write_environment(tmp_path, _env(tmp_path))
    assert not ok and "덮어쓰지" in msg
    assert json.loads((tmp_path / "ENVIRONMENT.json").read_text(encoding="utf-8")) == {"mine": True}


def test_program_entries_skip_unknown():
    from types import SimpleNamespace as NS
    from pc_setup_manager.core.detection import Detection
    progs = [NS(key="a", name="A", category="dev", visible_in=lambda m: True),
             NS(key="b", name="B", category="dev", visible_in=lambda m: True),
             NS(key="c", name="C", category="dev", visible_in=lambda m: True)]
    det = {"a": Detection(True, "1.0", "C:/A"), "b": Detection(None)}
    out = ai_context.program_entries(NS(programs=progs), det, "personal")
    assert out == [{"key": "a", "name": "A", "category": "dev", "installed": True, "version": "1.0", "path": "C:/A"}]
