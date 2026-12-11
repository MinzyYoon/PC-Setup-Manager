/* PC_Setup.exe (휴대용 폴더 버전 실행기)
 * 같은 폴더의 runtime\pythonw.exe로 앱을 실행하고 종료 코드를 그대로 돌려준다.
 * 관리자 권한을 요청하지 않으며, 파일이나 설정을 바꾸지 않는다.
 * 빌드: x86_64-w64-mingw32-gcc -O2 -municode -mwindows portable_launcher.c -o PC_Setup.exe */
#include <windows.h>
#include <wchar.h>

static const wchar_t *skip_program_name(const wchar_t *cmd) {
    if (*cmd == L'"') {
        cmd++;
        while (*cmd && *cmd != L'"') cmd++;
        if (*cmd) cmd++;
    } else {
        while (*cmd && *cmd != L' ' && *cmd != L'\t') cmd++;
    }
    while (*cmd == L' ' || *cmd == L'\t') cmd++;
    return cmd;
}

int WINAPI wWinMain(HINSTANCE h, HINSTANCE p, LPWSTR a, int n) {
    (void)h; (void)p; (void)a; (void)n;
    wchar_t dir[MAX_PATH], py[MAX_PATH], cmd[4096];
    DWORD len = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) return 2;
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (slash) *slash = 0;
    _snwprintf(py, MAX_PATH, L"%ls\\runtime\\pythonw.exe", dir);
    py[MAX_PATH - 1] = 0;
    if (GetFileAttributesW(py) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"runtime\\pythonw.exe를 찾을 수 없습니다.\n\nzip 파일 안에서 바로 실행했다면, 먼저 마우스 오른쪽 > \"압축 풀기\"로 폴더를 푼 뒤 그 안의 PC_Setup.exe를 실행하세요.\n(폴더 전체: PC_Setup.exe, runtime, app)",
                    L"PC Setup Manager", MB_ICONERROR);
        return 3;
    }
    const wchar_t *args = skip_program_name(GetCommandLineW());
    _snwprintf(cmd, 4096, L"\"%ls\" -I -m pc_setup_manager %ls", py, args);
    cmd[4095] = 0;
    STARTUPINFOW si; PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si); si.cb = sizeof si; ZeroMemory(&pi, sizeof pi);
    if (!CreateProcessW(py, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"PC Setup Manager를 시작하지 못했습니다.", L"PC Setup Manager", MB_ICONERROR);
        return 4;
    }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
    return (int)code;
}
