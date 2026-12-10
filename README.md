# PC Setup Manager

개인 PC와 회사 PC에 같은 작업 폴더 구조를 만들고, 필요한 프로그램을 골라 설치하는 Windows 도구입니다.

현재 단계: **A단계 (GUI + 폴더 생성)**. 프로그램 설치 자동화는 B단계에서 연결합니다.

## 할 수 있는 것 (A단계)

- 한 화면에서 모드(개인/회사), 작업 드라이브(자동 감지), 연도, 프로그램, 버전 선택
- 연도별 폴더 구조 미리보기와 생성 (회사 모드는 03_Career, 04_Personal 제외)
- 실행 전 변경 사항 확인 창
- 프로그램별 설치 방식(자동 / 부분 자동 / 수동) 표시, 설치 상태·버전·경로 확인
- 설치 구성 저장/불러오기, 개인 기본 선택 저장, 회사 승인 상태 편집
- 실행 로그 (`%APPDATA%\PCSetupManager\Logs`, 연도 폴더의 `00_PC_Setup\Logs`에 사본)
- 테스트 경로 모드: 실제 드라이브 대신 지정한 폴더에 생성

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

## 설정 파일

| 파일 | 내용 |
|---|---|
| `configs/programs.json` | 프로그램 목록 (34개), 설치 방식, 버전, 회사 후보/승인 |
| `configs/personal.json` | 개인 PC 폴더 구조 |
| `configs/company.json` | 회사 PC 폴더 구조 |
| `%APPDATA%\PCSetupManager\user_programs.json` | GUI에서 저장한 개인 기본 선택, 회사 승인 상태 |

## 문서

- `docs/01_REQUIREMENTS_ANALYSIS.md`, `docs/02_ARCHITECTURE.md`, `docs/03_DEVELOPMENT_PLAN.md`
- `docs/PROGRAM_VERIFICATION.md`: 프로그램 검증 결과
- `docs/DECISIONS.md`, `docs/TEST_PLAN.md`, `docs/TEST_RESULTS.md`, `TODO.md`, `CHANGELOG.md`
