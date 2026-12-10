# 요구사항 구현 점검 (2026-12-10, v0.3.0)

표기: ✅ 이미 구현되어 있었음 · 🆕 이번에 보완 · 🧪 Windows 실기 확인 필요

## 폴더 구조 관리

| 요구사항 | 상태 | 구현 내용 | 테스트 |
|---|---|---|---|
| 사전 폴더 생성 없이 전체 구조 자동 생성 | ✅ | 드라이브/테스트 경로부터 연도 폴더, 하위 폴더까지 부모 포함 생성 | `test_creates_everything_without_existing_parents`, TEST_PLAN A-7 |
| 개인/회사 폴더 구조 별도 관리 | ✅→🆕 | 기존엔 앱에 포함된 파일만 있었음 → 사용자 편집 가능한 `folder_layouts.json`(개인/회사 각각)으로 분리 | `test_layout_validation`, F-1 |
| 폴더·하위 폴더 추가, 수정, 삭제 | 🆕 | "폴더 구조 관리…" 화면: 최상위/하위 폴더 추가, 이름 변경(두 번 클릭), 설정에서 삭제 | `test_folder_editor_save`, F-2~F-4 |
| 폴더 구조 프리셋 저장/불러오기 | 🆕 | 프리셋 저장(새 파일만), 불러오기(검증 후) — `%APPDATA%\PCSetupManager\FolderPresets` | `test_preset_and_restore`, F-5 |
| 기본 폴더 구조 복원 | 🆕 | 기본 구조 `configs/defaults/folder_layouts.json` 보존, 복원 시 현재 구조 백업 | `test_preset_and_restore`, F-6 |
| JSON 관리, EXE 재빌드 없이 수정 | 🆕 | 사용 구조 `%APPDATA%\PCSetupManager\folder_layouts.json`, 저장 시 검증 + 백업 | `test_edit_save_backup_and_disk_untouched` |
| 설정에서 삭제/이름 변경해도 디스크는 그대로 | ✅ | 앱에 폴더 삭제·이동·이름 변경 코드가 없음. 이름을 바꾸면 새 이름 폴더만 추가로 만듦 | `test_edit_save_backup_and_disk_untouched`, F-7 |

## 실행 방식

| 요구사항 | 상태 | 구현 내용 | 테스트 |
|---|---|---|---|
| 폴더 생성만 | 🆕 | "실행 범위" 선택: 폴더 생성만 | `test_run_scopes`, R-1 |
| 프로그램 설치만 | 🆕 | 프로그램 설치만 (대상 경로 없이도 가능) | R-2 |
| 폴더 + 프로그램 동시 | ✅ | 기본값. 폴더 생성 후 프로그램 설치 순서 | `test_window_modes_and_run`, B-2-2 |

## 기타

| 요구사항 | 상태 | 구현 내용 | 테스트 |
|---|---|---|---|
| PC_Setup_Manager를 00_PC_Setup에 안전하게 보관 | 🆕 | "앱 보관…": EXE 실행 시 `00_PC_Setup\Release`, 소스 실행 시 `00_PC_Setup\PC_Setup_Manager`(Git 이력 포함)로 새 파일만 복사 + 현재 프로그램 목록·폴더 구조를 `Configs`에 날짜별 저장 | `test_self_archive_*`, `test_archive_plan_snapshots_configs`, X-1, X-2 |
| 2027년 이후 연도만 바꿔 재사용 | ✅ | 연도 선택만 바꾸면 같은 구조로 새 연도 폴더 생성 | `test_library_created_once_and_reused_next_year`, X-3 |
| 누적 Library 중복 생성/복사 없이 재사용 | 🆕 | 첫 생성 위치를 앱 설정에 저장, 다음 연도에는 새로 만들지 않고 기존 경로 사용. "Library 경로…"로 기존 폴더 지정 가능 | `test_library_created_once_and_reused_next_year`, `test_run_scopes`, X-3, X-4 |
| 회사 모드: Personal, Career, 개인 Library 제외 | ✅→🆕 | 회사 구조에 Career/Personal/Library 이름이 들어가면 저장 거부, 회사 Library 항상 끔 | `test_company_has_no_personal_career_library`, `test_company_layout_cannot_include_personal_folders`, A-5 |

## 이전 요청 중 유지되는 것
- 프로그램 목록 GUI 관리 (v0.2.0), 설치 자동화 (v0.2.0), 회사 승인/보안 규칙 (v0.2.0)
