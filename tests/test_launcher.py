from types import SimpleNamespace as NS

from pc_setup_manager.core.detection import Detection
from pc_setup_manager.core.launcher import find_launch_target, find_shortcut


def _prog(name, key, raw=None):
    return NS(name=name, key=key, raw=raw or {})


def test_shortcut_match_and_skip_uninstall(tmp_path):
    sm = tmp_path / "Programs"
    (sm / "Blender").mkdir(parents=True)
    (sm / "Blender" / "Blender 4.5.lnk").write_text("")
    (sm / "Blender" / "Uninstall Blender.lnk").write_text("")
    (sm / "Notepad++.lnk").write_text("")
    assert find_shortcut(_prog("Blender", "blender"), [sm]).name == "Blender 4.5.lnk"
    assert find_shortcut(_prog("Notepad++", "notepadpp"), [sm]).name == "Notepad++.lnk"
    assert find_shortcut(_prog("Maya", "maya"), [sm]) is None


def test_fallback_exe_then_folder(tmp_path):
    exe = tmp_path / "app" / "tool.exe"
    exe.parent.mkdir()
    exe.write_text("")
    p = _prog("Some Tool", "sometool")
    assert find_launch_target(p, Detection(True, "1", str(exe)), [tmp_path / "none"]) == exe
    assert find_launch_target(p, Detection(True, "1", str(exe.parent)), []) == exe.parent
    assert find_launch_target(p, Detection(True, "1", ""), []) is None
