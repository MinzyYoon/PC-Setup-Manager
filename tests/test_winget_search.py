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
