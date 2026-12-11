from pc_setup_manager.core import elevation, paths


def test_resume_file_only_from_user_dir(tmp_path):
    ok = paths.user_data_dir() / "_resume_selection.json"
    ok.write_text("{}", encoding="utf-8")
    assert elevation.resume_file_from_argv(["--resume-selection", str(ok)]) == ok
    other = tmp_path / "x.json"
    other.write_text("{}", encoding="utf-8")
    assert elevation.resume_file_from_argv(["--resume-selection", str(other)]) is None
    assert elevation.resume_file_from_argv([]) is None


def test_relaunch_command_dev():
    exe, args = elevation.relaunch_command()
    assert args == ["-m", "pc_setup_manager"]


def test_not_windows_noop():
    if not elevation.IS_WINDOWS:
        assert elevation.is_elevated() is None and elevation.relaunch_as_admin() is False
