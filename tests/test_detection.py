

def test_registry_skips_hidden_entries():
    from pc_setup_manager.core.detection import Detector, UninstallEntry
    from pc_setup_manager.core.config import Program
    import dataclasses
    d = Detector([UninstallEntry("Cursor", "1.0", "", "", hidden=True)], runner=lambda c: (1, ""))
    assert d._probe_registry({"name_regex": "^Cursor"}) is None
    d2 = Detector([UninstallEntry("Cursor", "1.0", "", "")], runner=lambda c: (1, ""))
    assert d2._probe_registry({"name_regex": "^Cursor"}).installed
