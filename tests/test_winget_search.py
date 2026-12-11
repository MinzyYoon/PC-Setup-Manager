from pc_setup_manager.core.winget import WingetClient, homepage_from_show, parse_search

EN = """\r-\r\\\r   \r
Name                         Id                          Version  Match        Source
-------------------------------------------------------------------------------------
Krita                        KDE.Krita                   5.3.5.0               winget
Krita Shell Extension        KDE.KritaShellExtension     1.0.0    Tag: krita   winget
"""

KO = """이름                    ID                     버전      원본
-----------------------------------------------------------------
카카오톡                Kakao.KakaoTalk        26.10.0   winget
반디집                  Bandisoft.Bandizip     8.0       winget
"""


def test_parse_search_english():
    hits = parse_search(EN)
    assert [(h.name, h.id, h.version) for h in hits] == [
        ("Krita", "KDE.Krita", "5.3.5.0"), ("Krita Shell Extension", "KDE.KritaShellExtension", "1.0.0")]


def test_parse_search_korean_wide_chars():
    hits = parse_search(KO)
    assert [(h.name, h.id) for h in hits] == [("카카오톡", "Kakao.KakaoTalk"), ("반디집", "Bandisoft.Bandizip")]


def test_search_rejects_unsafe_query_and_runs_readonly_command():
    calls = []

    def runner(args, timeout):
        calls.append(args)
        return 0, EN

    w = WingetClient(runner=runner)
    hits, err = w.search("krita")
    assert hits and not err
    assert calls[0][:3] == ["winget", "search", "--query"] and "install" not in calls[0]
    hits, err = w.search("krita; rm -rf")
    assert not hits and err and len(calls) == 1


def test_search_no_result():
    w = WingetClient(runner=lambda a, t: (0x8A150014, "No package found matching input criteria."))
    assert w.search("zzzz") == ([], "")


def test_homepage_from_show():
    out = "Found Krita [KDE.Krita]\nPublisher: Krita Foundation\nHomepage: https://krita.org/\nLicense Url: https://x.org/l\n"
    assert homepage_from_show(out) == "https://krita.org/"


LIST_EN = """Name                       Id                         Version        Available  Source
---------------------------------------------------------------------------------------
Google Chrome              Google.Chrome.EXE          158.0.8127.109 159.0.1.2  winget
7-Zip 24.09 (x64)          7zip.7zip                  24.09                     winget
Microsoft Visual Studio C… Microsoft.VisualStudio.20… 17.12.3        17.14.1    winget
3 upgrades available.
"""

LIST_KO = """이름            ID                  버전           사용 가능      원본
------------------------------------------------------------------------
Google Chrome   Google.Chrome.EXE   158.0.8127.109 159.0.7000.12  winget
Notepad++       Notepad++.Notepad++ 8.7.1                         winget
"""

LIST_NO_UPDATES = """Name          Id                  Version Source
------------------------------------------------
Notepad++     Notepad++.Notepad++ 8.7.1   winget
"""


def test_parse_list_english_with_available():
    from pc_setup_manager.core.winget import match_listed, parse_list
    rows = parse_list(LIST_EN)
    assert [r.id for r in rows][:2] == ["Google.Chrome.EXE", "7zip.7zip"]
    assert rows[0].available == "159.0.1.2" and rows[1].available == ""
    assert match_listed(rows, "Microsoft.VisualStudio.2022.Community").available == "17.14.1"
    assert match_listed(rows, "Mozilla.Firefox") is None


def test_parse_list_korean_header_with_space():
    from pc_setup_manager.core.winget import parse_list
    rows = parse_list(LIST_KO)
    assert rows[0].version == "158.0.8127.109" and rows[0].available == "159.0.7000.12"
    assert rows[1].id == "Notepad++.Notepad++" and rows[1].available == ""


def test_parse_list_without_available_column():
    from pc_setup_manager.core.winget import parse_list
    rows = parse_list(LIST_NO_UPDATES)
    assert rows and rows[0].available == ""


def test_list_installed_codes():
    from pc_setup_manager.core.winget import WingetClient
    assert WingetClient(lambda c, t: (0, LIST_EN)).list_installed()[0].id == "Google.Chrome.EXE"
    assert WingetClient(lambda c, t: (-1, "")).list_installed() is None


def test_parse_progress():
    from pc_setup_manager.core.winget import parse_progress
    assert parse_progress("  ██████▌      12.5 MB / 50.0 MB") == 25
    assert parse_progress("  1.00 GB / 2.00 GB") == 50
    assert parse_progress("   45%") == 45
    assert parse_progress("Successfully installed") is None
    assert parse_progress("Version 1.2.3") is None
