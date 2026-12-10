import pytest

from pc_setup_manager.core import config as cfg
from pc_setup_manager.core.detection import Detector, UninstallEntry
from pc_setup_manager.core.preset import ProgramChoice, SetupPreset, load_preset, save_preset


def test_preset_roundtrip_and_no_overwrite(tmp_path):
    p = SetupPreset(mode="company", drive="D:\\", year=2027,
                    programs={"python": ProgramChoice(True, "3.12"), "vlc": ProgramChoice(False)})
    path = save_preset(p, tmp_path / "a.json")
    q = load_preset(path)
    assert q.mode == "company" and q.year == 2027 and q.programs["python"].version == "3.12"
    with pytest.raises(FileExistsError):
        save_preset(p, path)


def test_detector_registry_and_command(config_dir):
    cat = cfg.load_catalog(config_dir)
    entries = [UninstallEntry("Python 3.13.1 (64-bit)", "3.13.1150.0", r"C:\Py313", ""),
               UninstallEntry("Blender", "5.3.0", "", r'"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",0')]
    det = Detector(entries, runner=lambda cmd: (1, ""))
    d = det.detect(cat.by_key("python"))
    assert d.installed and d.version == "3.13.1150.0" and d.path == r"C:\Py313"
    b = det.detect(cat.by_key("blender"))
    assert b.installed and "Blender 5.3" in b.path
    assert det.detect(cat.by_key("vlc")).installed is False
