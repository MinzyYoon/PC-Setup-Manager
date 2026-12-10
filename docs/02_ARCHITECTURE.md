# 02. 시스템 아키텍처 설계

- 문서 버전: v0.1 (2026-12-10)
- 상태: 검토 요청 중

> **2026-12-10 범위 축소 안내**: MVP에서는 이 구조 중 Action/Plan/Executor, config, folder_manager, installer, environment(설치 감지), 단일 설치 화면만 구현합니다. 다중 메뉴 UI(6절의 일부)와 나머지 core 모듈은 추후 확장용 설계로 남겨 둡니다. 화면 설계는 03 문서 2절을 기준으로 합니다.

---

## 1. 설계 원칙

1. **모든 변경은 "작업(Action)"으로 표현한다.** 폴더 생성, 파일 작성, 프로그램 설치, 레지스트리 변경, Git 초기화 등 시스템에 영향을 주는 모든 일은 Action 객체가 되고, 실행 전에 미리보기(Dry Run)로 보여줄 수 있다.
2. **삭제 기능을 코어에 두지 않는다.** 아카이브/백업은 복사 + 검증만 한다. 덮어쓰기는 기본 금지.
3. **OS 의존 코드를 한 곳에 모은다.** 명령 실행, 레지스트리, Shell COM은 어댑터 계층에만 두어 Linux에서도 나머지를 테스트할 수 있게 한다.
4. **설정은 JSON, 로직은 코드.** 폴더 구조, 프로그램 목록, 템플릿은 JSON/파일로 관리한다.
5. **UI는 결과를 표시만 한다.** UI는 코어 서비스를 호출하고 진행 상황 신호를 받아 그린다. 비즈니스 로직은 UI에 두지 않는다.

## 2. 계층 구조

```text
┌──────────────────────────────────────────────────────┐
│ UI (PySide6)                                          │
│  MainWindow · 메뉴별 Page · 미리보기 다이얼로그 · 로그 뷰 │
└───────────────▲──────────────────────────┬───────────┘
                │ Qt Signal (진행률/결과)    │ 요청
┌───────────────┴──────────────────────────▼───────────┐
│ Application (core/services)                           │
│  SetupService · InstallService · GitService           │
│  ProjectService · ArchiveService · DuplicateService … │
│        └─ Plan(=Action 목록) 생성 → Executor 실행       │
└───────────────▲──────────────────────────┬───────────┘
                │                          │
┌───────────────┴──────────┐   ┌───────────▼───────────┐
│ Domain                    │   │ Executor               │
│  Action / Plan / Result   │   │  Dry Run · 순차 실행     │
│  Config 모델 (dataclass)   │   │  실패 시 계속 · 재시도    │
└──────────────────────────┘   └───────────┬───────────┘
                                           │
┌──────────────────────────────────────────▼───────────┐
│ Adapters (OS 의존)                                     │
│  CommandRunner(subprocess) · WingetClient · GitClient │
│  RegistryAdapter(winreg) · ShellAdapter(COM)          │
│  SystemInfo(CIM/WMI) · FileSystem                     │
│  ※ 테스트에서는 Fake 구현으로 교체                         │
└──────────────────────────────────────────────────────┘
```

## 3. 핵심 도메인 모델

```python
class ActionStatus(Enum):
    PENDING, SUCCESS, FAILED, ALREADY_INSTALLED, MANUAL_REQUIRED, NEEDS_SETUP
    # + needs_reboot: bool (별도 플래그)

class Action(ABC):
    id: str                 # 예: "folder:D:/2026/01_Work"
    title: str              # 미리보기에 표시할 문장
    category: str           # folder / install / setting / git / file
    requires_admin: bool

    def check(self) -> bool:        # 이미 완료된 상태인가? (멱등성)
    def describe(self) -> str:      # Dry Run 설명
    def apply(self) -> ActionResult # 실제 실행
```

| Action | check() 기준 | apply() |
|---|---|---|
| CreateFolder | 폴더 존재 | `mkdir` (부모 포함). 기존 폴더 건드리지 않음 |
| WriteFileFromTemplate | 파일 존재 → SKIPPED | 새 파일만 작성. 절대 덮어쓰지 않음 |
| WingetInstall | `winget list --id -e` 성공 | `winget install …` 종료 코드 해석 |
| ManualInstall | 레지스트리/경로 검사 | 실행하지 않음. 공식 링크 안내 → MANUAL |
| VSCodeExtension | `code --list-extensions` | `code --install-extension` |
| RegistrySet | 현재 값 == 목표 값 | 이전 값을 로그에 기록 후 변경 |
| PinQuickAccess | 이미 고정됨 | Shell COM `pintohome`, 실패 시 MANUAL |
| GitInit | `.git` 존재 | `git init` + .gitignore/.gitattributes 작성 |
| GitConfig | 현재 값 일치 | `git config` (회사 모드: 기본 비활성) |
| CopyAndVerify | 대상에 동일 해시 존재 | 복사 → SHA-256 비교 |

**Plan** = Action 목록 + 의존 관계(예: Git 설치 → Git LFS → GitInit). 미리보기 화면은 Plan을 그대로 표 형태로 보여준다.

**Executor** 동작:
1. 각 Action에 대해 `check()` → 이미 되어 있으면 SKIPPED
2. Dry Run이면 `describe()`만 기록
3. 실행 중 예외 → FAILED로 기록하고 다음 Action 계속
4. 선행 Action이 실패하면 의존하는 Action은 SKIPPED(사유 포함)
5. 실패 항목만 모아 재시도 Plan 생성 가능
6. 취소 요청 시 현재 Action 완료 후 중단

## 4. 설정 파일 구조

### configs/programs.json (2026-12-10 사용자 요구 필드 반영)

실제 초안: `configs/programs.json` (34개). 프로그램 하나의 형식:

```json
{
  "key": "epic",
  "name": "Epic Games Launcher",                 // 프로그램 이름
  "category": "ta",                              // 카테고리
  "required": false,                             // 필수 여부 (개인 모드 기본 체크)
  "modes": { "personal": true, "company": true },// 개인 / 회사 PC 사용 여부 (회사=승인 목록)
  "install_type": "SEMI_AUTO",                   // AUTO / SEMI_AUTO / MANUAL
  "winget_id": "EpicGames.EpicGamesLauncher",    // winget Package ID (MANUAL은 null)
  "official_url": "https://store.epicgames.com/download", // 공식 다운로드 URL
  "detect": { "method": "winget", "winget_id": "EpicGames.EpicGamesLauncher" }, // 설치 여부 확인 방식
  "install_options": { "scope": null, "override": null },  // 추가 설치 옵션
  "requires_admin": true,                        // 관리자 권한 필요 여부
  "post_install": ["Epic 계정 로그인", "런처에서 Unreal Engine 버전 설치"], // 설치 후 설정 사항
  "license_login": { "required": true, "note": "Epic 계정 로그인 필요" },   // 라이선스/로그인
  "depends_on": [],
  "verification": { "status": "id_confirmed", "checked_at": "2026-12-10", "source": "...", "note": "" }
}
```

- `detect.method`: `winget`(`winget list --id -e` 종료 코드) / `registry`(Uninstall 키 DisplayName) / `command`(예: `git lfs version`) / `path`(와일드카드 경로) / `vscode_extension`
- `install_options`: `scope`(user/machine), `override`(설치 프로그램 인자 전체 교체, 예: Visual Studio 워크로드), `method: vscode_extension`, `alternatives`(대체 ID)
- `verification.status`: `id_confirmed` → Windows 실검증 후 `silent_verified`, 실패 시 `not_found`로 바꾸고 MANUAL 전환
- 회사 승인 목록은 별도 파일 없이 `modes.company` 값 하나로 관리 (한 곳만 고치면 됨)

### 설치 방식별 처리

| install_type | 실행 | 정상 종료 시 결과 |
|---|---|---|
| AUTO | `winget install --id <ID> -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity` (+ `--scope`, `--override`) | 성공 |
| SEMI_AUTO | AUTO와 동일하게 설치 | 추가 설정 필요 (+ `post_install` 체크리스트) |
| MANUAL | 실행하지 않음 | 수동 설치 필요 (+ 공식 링크, 설치 가이드) |

모든 방식 공통: 먼저 `detect`로 검사해서 이미 있으면 **기존 설치됨**. 실패해도 다음 프로그램으로 진행. `depends_on` 대상이 실패하면 해당 항목은 실패 사유와 함께 건너뜀.

### 결과 상태

| 상태 | 의미 |
|---|---|
| SUCCESS (성공) | AUTO 설치 완료 |
| FAILED (실패) | 설치 실패, 정책 차단, 권한 부족 포함. 사유 표시, 재시도 가능 |
| ALREADY_INSTALLED (기존 설치됨) | 감지되어 건너뜀 |
| MANUAL_REQUIRED (수동 설치 필요) | MANUAL 항목 또는 winget 자체를 쓸 수 없는 경우 |
| NEEDS_SETUP (추가 설정 필요) | SEMI_AUTO 설치 완료, 로그인/라이선스/설정 남음 |

재부팅 필요는 별도 표시(배지)로 붙입니다.

### 관리자 권한과 회사 보안 정책

- 앱은 일반 권한으로 실행하고, 스스로 관리자 권한을 얻으려 하지 않습니다. UAC 창은 winget/설치 프로그램이 띄우는 정식 창뿐입니다.
- 회사 모드:
  - 실행 전에 현재 계정이 관리자 그룹인지 확인. 관리자가 아니면 `requires_admin=true` 항목은 실행하지 않고 "IT 요청 필요"로 표시 (FAILED가 아니라 MANUAL_REQUIRED)
  - UAC 거부, 정책 차단(AppLocker/WDAC, winget 비활성화 정책 `EnableAppInstaller` 등) 감지 시 해당 항목 중단, 나머지 계속, 로그 기록
  - `--force`, `--ignore-security-hash`, 비공식 소스 추가, 정책 레지스트리 수정 같은 우회 옵션은 코드에 두지 않음
  - 기본 체크 없음, `modes.company=true` 항목만 표시

### configs/defaults/folder_layouts.json (예시, v0.3.0부터 개인·회사 통합)

```json
{
  "mode": "personal",
  "folders": [
    "00_PC_Setup/Configs", "00_PC_Setup/Scripts", "00_PC_Setup/Templates", "00_PC_Setup/Logs",
    "01_Work", "02_Projects", "03_Career", "04_Personal",
    "99_Temp/Downloads", "99_Temp/Captures", "99_Temp/Recordings", "99_Temp/Unsorted"
  ],
  "setup_files": ["README.md", "INSTALL_LIST.md", "WINDOWS_SETTINGS.md", "DEV_SETTINGS.md", "CHANGELOG.md"],
  "allow_install": true,
  "allow_external_services": true,
  "allow_ai_tools": true,
  "library": { "enabled": true }
}
```

회사 모드: `03_Career`, `04_Personal` 없음, `allow_install=false`, `allow_external_services=false`, `allow_ai_tools=false`, `library.enabled=false`가 기본값.

### 사용자 설정 (%APPDATA%\PCSetupManager\settings.json)

```json
{
  "mode": "personal",
  "work_drive": "D:",
  "archive_drive": "E:",
  "year": 2026,
  "library_path": "D:/2026/02_Projects/00_Library",
  "selected_programs": ["git", "vscode"],
  "theme": "dark",
  "projects": [{ "name": "Shader_Lab", "path": "D:/2026/02_Projects/Shader_Lab" }]
}
```

인증 정보(토큰, 비밀번호)는 어떤 설정 파일에도 저장하지 않는다.

## 5. 소스 구조 (명세 14절 기반, 일부 추가)

```text
PC_Setup_Manager/
├── src/pc_setup_manager/
│   ├── main.py                  # 진입점
│   ├── ui/
│   │   ├── main_window.py       # 사이드바 메뉴 + 페이지 스택
│   │   ├── pages/               # dashboard.py, pc_setup.py, install.py, logs.py …
│   │   ├── widgets/             # 상태 배지, 진행률 바, 미리보기 표
│   │   ├── workers.py           # QRunnable 기반 백그라운드 실행
│   │   └── theme.py             # 라이트/다크
│   ├── core/
│   │   ├── actions.py           # Action, Plan, Result (추가)
│   │   ├── executor.py          # Dry Run / 실행 / 재시도 (추가)
│   │   ├── config.py            # JSON 로드·검증 (추가)
│   │   ├── environment.py
│   │   ├── folder_manager.py
│   │   ├── installer.py
│   │   ├── git_manager.py
│   │   ├── windows_settings.py
│   │   ├── project_manager.py
│   │   ├── library_manager.py
│   │   ├── archive_manager.py
│   │   ├── duplicate_finder.py
│   │   └── backup_manager.py
│   ├── adapters/                # (추가) OS 의존 코드 격리
│   │   ├── command_runner.py
│   │   ├── winget.py
│   │   ├── registry.py
│   │   ├── shell.py
│   │   └── system_info.py
│   └── utils/                   # 로깅, 경로, 해시
├── configs/defaults/ (folder_layouts.json, programs.json)
├── templates/ (project/, gitignore/, ai_rules/, pc_setup/)
├── scripts/  (bootstrap.ps1, build.ps1)
├── tests/    (unit/, fakes/)
├── docs/
└── requirements.txt, README.md, CLAUDE.md, AGENTS.md, TODO.md, CHANGELOG.md
```

명세 대비 추가한 것: `actions.py`, `executor.py`, `config.py`, `adapters/`. 미리보기·Dry Run·테스트 가능성을 위해 필요합니다.

## 6. 실행 흐름 (명세 3절 매핑)

| 명세 단계 | 담당 | 비고 |
|---|---|---|
| 1~2 실행, 모드 선택 | UI · config | 마지막 선택 기억 |
| 3 환경 검사 | environment + installer.detect | 백그라운드, 읽기 전용 |
| 4~6 드라이브/아카이브/연도 | UI · system_info | 드라이브 목록과 여유 공간 표시 |
| 7~9 폴더·프로그램·설정·Git 선택 | UI | 체크박스, 모드별 기본값 |
| 10 미리보기 | SetupService.build_plan → Dry Run | 변경될 항목만 강조, 건너뛸 항목 회색 |
| 11~12 실행 | Executor (QThreadPool) | 진행률, 취소 |
| 13 결과 | 결과 표 | 성공/실패/건너뜀/수동/재부팅 필요, 실패만 재시도 |
| 14 로그 저장 | utils.logging | 아래 7절 |

## 7. 로그

- 사람용 로그: `<연도>/00_PC_Setup/Logs/2026-12-10_153000_setup.log`
- 기계용 로그(JSON Lines): 같은 폴더 `*.jsonl` — Action id, 상태, 소요 시간, 명령, 종료 코드, 이전 레지스트리 값
- 연도 폴더 생성 전 단계의 로그: `%LOCALAPPDATA%\PCSetupManager\Logs`
- 실행 결과 요약은 `INSTALL_LIST.md`에 설치 상태·버전 표로 갱신(새 섹션 추가 방식, 기존 내용 보존)

## 8. 권한 처리

- 앱은 일반 권한으로 실행한다.
- winget 설치는 설치 프로그램이 필요 시 UAC를 띄운다.
- HKLM 등 관리자 권한이 필요한 Action은 `requires_admin=True`로 표시하고, 미리보기에서 별도로 보여준다. 실행 시 해당 Action만 묶어서 승격된 보조 프로세스로 실행한다 (Phase 3 이후, MVP는 관리자 권한 작업 없음).

## 9. 테스트 전략

| 수준 | 내용 | 실행 환경 |
|---|---|---|
| 단위 테스트 | Config 검증, Plan 생성, Executor(Fake 어댑터), 폴더/템플릿 생성(임시 폴더), 해시/중복 검색 | Linux (이 환경) · Windows |
| 어댑터 테스트 | winget 종료 코드 해석, 레지스트리 읽기/쓰기 | Windows 전용 (`@pytest.mark.windows`) |
| 수동 실기 테스트 | 체크리스트 기반 (`docs/TEST_PLAN.md`) | 사용자 Windows PC, 가능하면 VM/Windows Sandbox |

Windows Sandbox(Windows 11 Pro 이상)에서 EXE를 테스트하면 실제 PC를 건드리지 않고 설치 흐름을 검증할 수 있어 권장합니다.

## 10. 배포

- `scripts/build.ps1`: PyInstaller로 `PC_Setup.exe` 빌드 (`--onefile --windowed`, 아이콘, 버전 정보)
- `--onedir` 빌드도 함께 제공 (실행 속도, 백신 오탐 감소)
- `scripts/bootstrap.ps1`: Python 없이 winget 상태 확인, 최신 Release EXE 다운로드 (선택)
- GitHub Releases로 버전 관리, `CHANGELOG.md` 연동
