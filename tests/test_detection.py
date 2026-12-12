

def test_registry_skips_hidden_entries():
    from pc_setup_manager.core.detection import Detector, UninstallEntry
    from pc_setup_manager.core.config import Program
    import dataclasses
    d = Detector([UninstallEntry("Cursor", "1.0", "", "", hidden=True)], runner=lambda c: (1, ""))
    assert d._probe_registry({"name_regex": "^Cursor"}) is None
    d2 = Detector([UninstallEntry("Cursor", "1.0", "", "")], runner=lambda c: (1, ""))
    assert d2._probe_registry({"name_regex": "^Cursor"}).installed


def test_fresh_path_adds_dirs_without_duplicates(tmp_path):
    import os
    from pc_setup_manager.core.detection import fresh_path
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    p = fresh_path(a, extra=[b + os.pathsep + a, ""])
    assert p.split(os.pathsep) == [a, b]


def test_command_probe_finds_tool_installed_after_start(tmp_path, monkeypatch):
    """앱을 켠 뒤 설치되어 시작 때 PATH에 없던 명령도 찾는다."""
    import os
    import stat
    from pc_setup_manager.core import detection
    tool = tmp_path / "newtool"
    tool.write_text("#!/bin/sh\necho 1.2.3\n")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(detection, "fresh_path", lambda: os.environ.get("PATH", "") + os.pathsep + str(tmp_path))
    det = detection.Detector(uninstall_entries=[], runner=lambda cmd: (0, "newtool 1.2.3"))
    d = det._probe_command({"command": "newtool --version"})
    assert d and d.installed and d.version == "1.2.3"


def test_cursor_detected_under_new_name_grok_build(config_dir):
    """Cursor는 2026-11-30 Grok Build로 이름이 바뀜 → 두 이름 모두 감지."""
    from pc_setup_manager.core import config as cfg
    from pc_setup_manager.core.detection import Detector, UninstallEntry
    p = cfg.load_catalog(config_dir).by_key("cursor")
    for name in ("Cursor (User)", "Grok Build", "grok build 2.0"):
        d = Detector(uninstall_entries=[UninstallEntry(name, "2.0", "", "", False)]).detect(p)
        assert d.installed, name
    assert not Detector(uninstall_entries=[UninstallEntry("Grok", "1", "", "", False)]).detect(p).installed
