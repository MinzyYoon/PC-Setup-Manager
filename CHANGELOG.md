# 변경 이력

## [0.2.0] - 2026-12-10 · B단계 (설치 자동화) + 프로그램 관리

### 추가
- winget 설치 연결: `--silent --no-upgrade --exact --source winget`, 공식 종료 코드 표로 결과 판단 (출력 문구 파싱 안 함)
- 설치 방식별 처리: AUTO → 성공 / SEMI_AUTO → 추가 설정 필요 + 체크리스트 / MANUAL → 공식 링크 + 수동 설치 필요
- 결과 화면 5분류 (성공, 실패, 기존 설치됨, 수동 설치 필요, 추가 설정 필요) + 재부팅 필요 표시, 실패 항목 재시도, 중지 버튼
- 의존 순서 정렬 (Git → Claude Code, VS Code → GitLens). 선행 항목 실패 시 해당 항목만 실패
- 회사 모드: 관리자 그룹이 아니면 관리자 권한 항목은 "IT 요청 필요", 정책 차단 감지 시 이후 winget 설치 중단
- INSTALL_LIST.md에 실행 결과 섹션 추가 (기존 내용 보존)
- 프로그램 관리 화면: 추가, 수정, 복제, 목록에서 삭제(필수 포함), 카테고리 추가/이름 변경/삭제, 필수·기본 체크·사용 모드·회사 승인, 설치 방식·수단, winget ID, URL, 범위, 추가 옵션, 버전 표, 감지 방법, winget ID 검증(조회만), JSON 내보내기/가져오기, 최초 기본 목록 복원
- 목록 저장소 분리: 기본 `configs/defaults/programs.json`(보존) / 사용 `%APPDATA%\PCSetupManager\programs.json` / 저장 때마다 `Backups\` 백업
- "설치된 앱 관리(제거)" 버튼: Windows 설정의 설치된 앱 화면을 엶 (앱이 직접 제거하지 않음)
- Windows 스크립트: `verify_packages.ps1`(조회만), `test_install.ps1`('설치' 입력 후 실제 설치), Windows Sandbox 설정

### 보안 규칙
- 설치 수단은 winget / VS Code 확장 / 수동 안내만. installer에 다른 필드(명령, 스크립트)가 있으면 저장 거부
- 추가 설치 옵션에 위험 문자(& | ; < > 백틱 $ % ^)와 `--force`, `--ignore-security-hash` 금지. winget 소스는 공식 `winget`만
- 감지 명령은 허용 목록(버전 확인 명령)만
- winget ID는 검증 당시 ID(`verified_ids`)와 같을 때만 자동 설치. JSON을 직접 고쳐 ID가 바뀌어도 자동으로 미검증 처리
- 새로 추가되거나 설치 정보가 바뀐 프로그램은 회사 승인 자동 초기화. 회사 기본 체크는 항상 꺼짐

### 변경
- `configs/programs.json` → `configs/defaults/programs.json`. `user_programs.json` 방식 폐지 (사용 목록에 직접 저장)
- 실행 버튼 "폴더 생성 실행" → "설치 시작" (폴더 생성 후 프로그램 설치)
- 목록 삭제 시 다른 항목의 의존 연결도 함께 정리 (필수 프로그램도 삭제 가능)

## [0.1.0] - 2026-12-10 · A단계 (GUI + 폴더 생성)

### 추가
- 단일 화면 GUI (PySide6): 모드, 드라이브 자동 감지, 연도, 테스트 경로, 프로그램 체크박스, 버전 선택, 다크 모드
- 연도별 폴더 구조 미리보기와 생성, 00_PC_Setup 기본 문서 템플릿, Release 폴더
- 실행 계획 확인 창, 진행률, 결과 요약
- 실행 계획 엔진 (Action / Plan / Executor): 실패해도 계속, 덮어쓰기·삭제 없음
- 설치 상태 감지 (레지스트리, 명령, Appx, VS Code 확장, 경로): 버전과 경로 표시
- 설치 구성 저장/불러오기, 개인 기본 선택 저장, 회사 승인 상태 편집
- 실행 로그 (.log + .jsonl)
- programs.json 스키마 v2: required / default_selected(개인·회사) / company(candidate·approval=UNVERIFIED) 분리, install_type과 installer.method 분리, Python·Visual Studio·Blender 버전 선택
- 단위 테스트 21개 + GUI 스모크 테스트 1개

### 문서
- 요구사항 분석, 아키텍처, 개발 계획(v0.4), 프로그램 검증, 설계 결정, 테스트 계획/결과
