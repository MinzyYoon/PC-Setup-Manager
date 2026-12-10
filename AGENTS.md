# AGENTS.md

이 저장소는 PC Setup Manager (Python 3.11+, PySide6, Windows 11 대상)입니다.

## 규칙
- 기존 파일/폴더를 삭제하거나 덮어쓰는 코드를 추가하지 않는다. 파일 생성은 `open(..., "x")`.
- 시스템에 영향을 주는 작업은 `core/actions.py`의 Action으로 만들고, 실행 전에 계획 화면으로 보여준다.
- 프로그램 목록: 기본 `configs/defaults/programs.json`(수정 금지, 복원용), 사용 목록 `%APPDATA%\PCSetupManager\programs.json`. 코드에 하드코딩하지 않는다.
- 설치 수단은 winget / vscode_extension / manual만. 임의 명령·스크립트 실행 기능을 추가하지 않는다.
- OS 의존 코드(레지스트리, 드라이브, 명령 실행)는 `core/detection.py`, `core/drives.py`처럼 분리하고, 테스트는 가짜 입력으로 한다.
- 회사 모드에서 보안 정책이나 관리자 권한을 우회하는 옵션을 넣지 않는다.
- 사용자 대상 문구와 문서는 한국어.

## 명령
- 테스트: `PYTHONPATH=src python -m pytest -q` (GUI 테스트는 `QT_QPA_PLATFORM=offscreen`)
- 실행: `PYTHONPATH=src python -m pc_setup_manager`

## 기록
- 설계 결정: `docs/DECISIONS.md`, 변경: `CHANGELOG.md`, 남은 일: `TODO.md`, 테스트: `docs/TEST_RESULTS.md`
