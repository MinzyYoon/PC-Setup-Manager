import io
import zipfile
from datetime import datetime

import pytest

from pc_setup_manager import RUNTIME, __version__
from pc_setup_manager.core import updater


def make_zip(version="9.9.9", runtime=RUNTIME, top="PC-Setup-Manager-main", extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{top}/src/pc_setup_manager/__init__.py",
                   f'__version__ = "{version}"\nRUNTIME = "{runtime}"\n')
        z.writestr(f"{top}/src/pc_setup_manager/new_mod.py", "X = 1\n")
        z.writestr(f"{top}/configs/defaults/programs.json", "{}")
        z.writestr(f"{top}/templates/t.txt", "t")
        z.writestr(f"{top}/LICENSE", "MIT")
        z.writestr(f"{top}/tests/test_x.py", "")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


def portable(tmp_path):
    root = tmp_path / "PC_Setup_Portable"
    app = root / "app"
    (app / "src" / "pc_setup_manager").mkdir(parents=True)
    (app / "src" / "pc_setup_manager" / "__init__.py").write_text(f'__version__ = "{__version__}"\n')
    (app / "src" / "pc_setup_manager" / "old_mod.py").write_text("")
    (app / "configs").mkdir()
    (app / "templates").mkdir()
    (app / "LICENSE").write_text("old")
    (root / "VERSION.txt").write_text(__version__)
    return root, app


def test_check_and_flags():
    info = updater.check(lambda url, limit: b'__version__ = "99.0.0"\nRUNTIME = "%s"\n' % RUNTIME.encode())
    assert info.newer and not info.needs_full_download
    same = updater.check(lambda url, limit: f'__version__ = "{__version__}"\nRUNTIME = "x"\n'.encode())
    assert not same.newer and same.needs_full_download
    assert updater.version_tuple("0.3.10") > updater.version_tuple("0.3.9")


def test_changes_since():
    log = "# 변경\n\n## [0.4.1] - a\n- 새것\n\n## [0.4.0] - b\n- 그전\n\n## [0.3.0] - c\n- 옛날\n"
    text = updater.changes_since(log, "0.4.0")
    assert "새것" in text and "그전" not in text


def test_apply_replaces_app_and_keeps_backup(tmp_path):
    root, app = portable(tmp_path)
    backup = updater.apply(make_zip(), app, "9.9.9", now=datetime(2026, 1, 2, 3, 4, 5))
    assert (app / "src" / "pc_setup_manager" / "new_mod.py").is_file()
    assert not (app / "src" / "pc_setup_manager" / "old_mod.py").exists()
    assert (app / "LICENSE").read_text() == "MIT"
    assert not (app / "tests").exists()
    assert (backup / "src" / "pc_setup_manager" / "old_mod.py").is_file()
    assert (backup / "LICENSE").read_text() == "old"
    assert (root / "VERSION.txt").read_text().strip() == "9.9.9"
    assert not list(root.glob("_update_*"))


def test_apply_rejects_version_mismatch_and_bad_paths(tmp_path):
    root, app = portable(tmp_path)
    with pytest.raises(updater.UpdateError):
        updater.apply(make_zip("1.0.0"), app, "9.9.9")
    with pytest.raises(updater.UpdateError):
        updater.apply(make_zip(extra={"PC-Setup-Manager-main/../evil.txt": "x"}), app, "9.9.9")
    with pytest.raises(updater.UpdateError):
        updater.apply(b"not a zip", app, "9.9.9")
    assert (app / "src" / "pc_setup_manager" / "old_mod.py").is_file()  # 그대로
    assert not (tmp_path / "evil.txt").exists()


def test_only_https():
    with pytest.raises(updater.UpdateError):
        updater._get("http://example.com", 10)
