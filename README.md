# PC Setup Manager

개인 PC와 회사 PC에 같은 작업 폴더 구조를 만들고, 필요한 프로그램을 골라 설치하는 Windows 도구입니다.

## 다운로드

[Releases](https://github.com/MinzyYoon/pc-setup-manager/releases)에서 `PC_Setup_Portable_vX.Y.Z.zip`을 받아 **압축을 푼 뒤** `PC_Setup.exe`를 실행하세요. Python 설치는 필요 없습니다.
코드 서명이 없어 처음 실행할 때 "Windows의 PC 보호" 창이 뜨면 **추가 정보 > 실행**을 누르세요.

주요 기능: 폴더 구조 생성(프리셋), winget 프로그램 선택 설치(역할 프리셋, 설치 위치, 예상 용량, 최신 여부 확인), AI 도구 탭, AI 연동 파일(AGENTS.md / CLAUDE.md / ENVIRONMENT.json).
변경 내역: [CHANGELOG.md](CHANGELOG.md)

AI 도구 탭의 온라인 목록은 이 저장소의 `configs/defaults/ai_tools.json`을 읽습니다. 이 파일을 고치면 모든 사용자의 앱에 반영됩니다.

요구사항별 구현 여부: `docs/REQUIREMENTS_CHECK.md`

## 할 수 있는 것

- 한 화면에서 모드(개인/회사), 작업 드라이브(자동 감지), 연도, 프로그램, 버전 선택
- 연도별 폴더 구조 미리보기와 생성 (회사 모드는 03_Career, 04_Personal 제외)
- 실행 전 변경 사항 확인 창
- 프로그램별 설치 방식(자동 / 부분 자동 / 수동) 표시, 설치 상태·버전·경로 확인
- 설치 구성 저장/불러오기, 개인 기본 선택 저장, 회사 승인 상태 편집
- 실행 로그 (`%APPDATA%\PCSetupManager\Logs`, 연도 폴더의 `00_PC_Setup\Logs`에 사본)
- 테스트 경로 모드: 실제 드라이브 대신 지정한 폴더에 생성
- 설치 시작: 폴더 생성 후 프로그램 설치. 결과는 성공 / 실패 / 기존 설치됨 / 수동 설치 필요 / 추가 설정 필요로 표시, 실패 항목 재시도
- 프로그램 관리: 목록 추가·수정·삭제(필수 포함), 카테고리, 버전·옵션, winget ID 검증, JSON 가져오기/내보내기, 최초 기본 목록 복원
  - 체크 해제 = 이번 설치에서만 제외 / 목록 삭제 = 저장된 목록에서 제거 (PC의 프로그램은 제거하지 않음)
  - 실제 제거는 "설치된 앱 관리(제거)" 버튼으로 Windows 설정 화면을 열어 진행
- 폴더 구조 관리: 개인/회사 구조 편집, 프리셋, 기본 구조 복원 (설정을 바꿔도 디스크의 기존 폴더는 그대로)
- 실행 범위: 폴더 생성만 / 프로그램 설치만 / 둘 다
- 누적 Library: 한 번 만든 경로를 다음 연도에도 재사용 (회사 모드 제외)
- 앱 보관: 이 앱과 현재 설정을 `<연도>\00_PC_Setup`에 복사 (덮어쓰기 없음)

## 안전 원칙

- 기존 파일과 폴더를 삭제하거나 덮어쓰지 않습니다 (코드에 삭제 기능이 없음).
- 같은 이름의 파일이 있으면 해당 항목만 실패로 표시하고 나머지는 계속합니다.
- 회사 모드는 기본 선택이 없고, 승인됨으로 표시한 프로그램만 선택할 수 있습니다.

## 개발 환경에서 실행 (Windows)

```powershell
cd PC_Setup_Manager
powershell -ExecutionPolicy Bypass -File scripts\run_dev.ps1
```

또는 직접:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m pc_setup_manager
```

## EXE 만들기 (Python 없는 PC용)

**휴대용 폴더 버전(지금 바로 사용 가능)**: `PC_Setup_Portable` 폴더 전체를 복사하고 `PC_Setup.exe`를 실행합니다. Python 설치 불필요. 만들기: `packaging/make_portable.sh <출력 폴더>` (Linux).

**단일 EXE**: `PC_Setup.exe` 하나만 복사하면 Python 없이 실행됩니다. 만드는 방법은 둘 중 하나입니다.

1. **GitHub Actions (권장, 내 PC에 설치 없음)**: 저장소의 Actions > Build EXE > Run workflow → 완료 후 Artifacts에서 `PC_Setup` 다운로드
2. **Python 있는 Windows PC에서**: `powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -ReleaseDir "D:\2026\00_PC_Setup\Release"`

EXE는 관리자 권한을 요청하지 않습니다. EXE 옆에 `configs\`, `templates\` 폴더를 두면 포함된 기본값 대신 그것을 씁니다.

## 역할 프리셋

메인 화면 '역할 프리셋'에서 공통 기본 / 아티스트 / Technical Artist / 개발자 / 전체 선택을 고르면 필요한 프로그램이 체크됩니다. 프리셋 내용은 `configs/defaults/role_presets.json`에 있고, `%APPDATA%\PCSetupManager\role_presets.json`에 수정본을 두면 그것을 사용합니다.

## 설정 파일

| 파일 | 내용 |
|---|---|
| `configs/defaults/programs.json` | 최초 기본 프로그램 목록 34개 (복원용, 수정하지 않음) |
| `%APPDATA%\PCSetupManager\programs.json` | 실제 사용하는 목록 (프로그램 관리 화면에서 편집, 업데이트 후에도 유지) |
| `%APPDATA%\PCSetupManager\Backups\` | 목록 저장 때마다 이전 목록 백업 |
| `%APPDATA%\PCSetupManager\Presets\` | 설치 구성(프리셋) 기본 위치 |
| `configs/defaults/folder_layouts.json` | 최초 기본 폴더 구조 (개인/회사, 복원용) |
| `%APPDATA%\PCSetupManager\folder_layouts.json` | 실제 사용하는 폴더 구조 (폴더 구조 관리 화면에서 편집) |
| `%APPDATA%\PCSetupManager\settings.json` | 누적 Library 경로 등 앱 설정 |

## 문서

- `docs/01_REQUIREMENTS_ANALYSIS.md`, `docs/02_ARCHITECTURE.md`, `docs/03_DEVELOPMENT_PLAN.md`
- `docs/PROGRAM_VERIFICATION.md`: 프로그램 검증 결과 (Python 3.12/3.11, Blender LTS ID도 2026-12-10 확인)
- `docs/DECISIONS.md`, `docs/TEST_PLAN.md`, `docs/TEST_RESULTS.md`, `TODO.md`, `CHANGELOG.md`

## Windows 검증 스크립트

| 스크립트 | 하는 일 |
|---|---|
| `scripts\verify_packages.ps1` | winget 패키지 **조회만** (설치 없음) |
| `scripts\test_install.ps1 -Ids A,B` | 실제 설치 테스트. '설치'를 입력해야 실행. Windows Sandbox 권장 (`scripts\sandbox\README.md`) |

## 라이선스

MIT (`LICENSE`). 배포 파일에 함께 들어가는 PySide6(LGPL-3.0)와 Python(PSF)의 고지는 `THIRD_PARTY_NOTICES.md`와 `licenses/`에 있습니다.
