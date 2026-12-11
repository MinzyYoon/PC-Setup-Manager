# 변경 이력

## [0.3.19] - 2026-12-11 · 프로그램 설치 위치 + '생성 위치'

### 추가
- 프로그램 탭 '설치 위치': 비우면 각 프로그램 기본 위치, 지정하면 `<위치>\<프로그램 이름>`으로 winget `--location` 전달
  - 경로 검증(드라이브 문자로 시작하는 절대 경로, 따옴표·특수 문자·`..` 금지), 설정에 저장
  - 설치 파일이 지원하지 않아 기본 위치에 설치되면 결과에 "지정한 위치를 지원하지 않아 기본 위치에 설치됨" 표시
  - 미리보기에 설치 위치 안내

### 변경
- 폴더 탭의 '설치 위치' → '생성 위치' (폴더 구조를 만들 드라이브라는 뜻이 분명하도록)

## [0.3.18] - 2026-12-11 · 카카오톡 직접 설치 + 기본 정의 변경 반영

### 변경
- 카카오톡: 자동 설치 → 직접 설치(공식 다운로드 페이지 안내), 회사 PC 목록에서 제외

### 추가
- 앱 업데이트로 기본 프로그램 정의가 바뀌면, 사용자가 손대지 않은 항목은 사용 목록에도 자동 반영
  (손댄 항목은 그대로). 이전 버전 기본 정의 서명: `configs/defaults/programs_history.json`

## [0.3.17] - 2026-12-11 · 실제 PC 테스트 전 편의 개선

### 추가
- 진행 카드에 지금 설치 중인 프로그램과 경과 시간 표시 (오래 걸리는 설치가 멈춘 것처럼 보이지 않게)
- 설치 중에는 창을 닫지 못하게 막고 '중지' 안내

### 변경
- zip 안에서 바로 실행했을 때 실행기 오류 문구에 "압축 풀기 후 실행" 안내

## [0.3.16] - 2026-12-11 · Library는 폴더만

### 변경
- 누적 Library(`02_Projects/00_Library`)는 폴더와 README만 만들고 하위 폴더(Textures, Meshes 등)는 만들지 않음 — 언리얼 플러그인 형태 등 구성은 사용자가 정함
- Library README에 언리얼 플러그인으로 쓰는 예시(`.uplugin` 구조, `.uproject`의 `AdditionalPluginDirectories`) 추가

### 수정
- 기본 프로그램 프리셋·폴더 구조 프리셋은 항상 앱에 들어 있는 최신 정의를 사용 (예전에 저장된 사용자 파일에서는 '내 프리셋'만 읽음)

## [0.3.15] - 2026-12-11 · 최신 버전 확인 + 예전 목록 자동 보완

### 추가
- 설치 상태 검사 때 `winget list --source winget`으로 최신 여부 확인 (읽기 전용, 설치·업데이트는 하지 않음)
  - 현재 상태: "설치됨 x · 최신" / "업데이트 있음 x → y" / winget과 연결되지 않은 프로그램은 "설치됨 x" (툴팁에 이유)
  - 보기 > "업데이트 있음" 필터, 상태 카드에 업데이트 개수
  - 한국어 머리글('사용 가능'처럼 공백 있는 열 이름), 잘린 ID(…), Google.Chrome.EXE 같은 별칭 처리

### 수정
- 예전 버전을 실행한 PC에서는 %APPDATA% 사용 목록이 예전 그대로라 새 프로그램(협업/메신저 등)이 보이지 않던 문제
  - 앱이 시작할 때 기본 목록에 새로 생긴 프로그램·카테고리·설명을 자동으로 더함 (저장 전 백업)
  - 사용자가 목록에서 지운 프로그램은 다시 넣지 않음 (`known_default_keys`로 기록), 기존 항목의 설치 정의·승인 상태는 그대로

## [0.3.14] - 2026-12-11 · MIT 라이선스 + 제3자 고지

### 추가
- `LICENSE` (MIT), `THIRD_PARTY_NOTICES.md` (PySide6/Qt LGPL-3.0, Python PSF, 설치 대상 프로그램 상표·라이선스 안내, 면책)
- `licenses/` 폴더: LGPL-3.0, GPL-3.0, PSF 전문
- 더보기 > '정보 / 라이선스…' 화면
- 휴대용 zip과 단일 EXE 빌드에 라이선스 파일 포함

## [0.3.13] - 2026-12-11 · AI 도구가 자동으로 읽는 파일

### 추가
- 폴더를 만들 때 최상위 폴더에 `AGENTS.md`(Codex·Cursor 등 공통)와 `CLAUDE.md`(Claude Code, `@AGENTS.md`로 공통 규칙 불러옴) 생성
  - 내용: PC 구분, 최상위 경로, 폴더별 용도 표, 파일 정리·삭제 확인 규칙, 회사 PC 보안 규칙
  - 이미 있으면 건너뜀 (사용자가 고친 내용을 덮어쓰지 않음)
- 세팅이 끝나면 `00_PC_Setup/ENVIRONMENT.json` 갱신: OS, winget 버전, 최상위 경로, 폴더·용도, Library 경로, 설치 확인된 프로그램·버전·경로
  - 앱이 만든 파일일 때만 교체하고 이전 파일은 `00_PC_Setup/Logs/ENVIRONMENT_<시각>.json`으로 백업, 직접 만든 같은 이름 파일은 건드리지 않음
- 더보기 메뉴 '환경 요약 파일 갱신'

## [0.3.12] - 2026-12-11 · 내 프리셋 저장 + 화면을 프로그램/폴더로 분리

### 추가
- 프로그램 프리셋 '⋯' 메뉴: 현재 체크 상태를 내 프리셋으로 저장(저장한 그대로 적용), 내 프리셋 삭제
- 폴더 구조 '⋯' 메뉴: 지금 구조를 내 프리셋으로 저장, 내 프리셋 삭제
- 저장 시 검증 → 기존 사용자 파일 백업(Backups) → 교체. 기본 프리셋은 삭제 불가, 같은 이름 거부

### 변경
- 맨 위에는 공통 설정인 'PC 종류'만 남김
- 프로그램 탭 위: 프로그램 프리셋 / 폴더 탭 위: 설치 위치(드라이브·테스트 폴더), 최상위 폴더, 폴더 구조, 대상 경로

## [0.3.11] - 2026-12-11 · 최상위 폴더 이름 + 폴더 구조 프리셋

### 변경
- '연도별 폴더' 체크 제거 → 폴더 탭의 '최상위 폴더' 이름 하나로 통일 (기본값: 올해 연도, 예: 2026 / Workspace / 빈칸=드라이브 바로 아래)
- 예전 설치 구성 파일(연도 사용)은 연도를 최상위 폴더 이름으로 불러옴

### 추가
- 폴더 구조 프리셋(`configs/defaults/folder_presets.json`, 설치 프로그램 프리셋과 별개): 기본(정리형) / 심플 / 아티스트 / Technical Artist / 개발자, 그리고 '내 구조(직접 편집한 것)'
- 회사 PC에서는 프리셋의 Career/Personal/Library 폴더를 자동으로 빼고 화면에 표시
- 고른 폴더 구조는 앱 설정에 기억. '폴더 구조 편집…'으로 저장하면 '내 구조'로 전환

## [0.3.10] - 2026-12-11 · 연도별 폴더 선택

### 추가
- 설치 위치 옆 '연도별 폴더' 체크 (기본 켜짐). 끄면 연도 대신 원하는 폴더 이름(기본 Workspace)에, 비우면 드라이브 바로 아래에 폴더 구조 생성
- 위치: 폴더 탭 위 '최상위 폴더' 줄 (연도/이름 입력 포함)
- 폴더 이름 검증(한 단계 이름, Windows 금지 문자·예약어 거부), 선택은 앱 설정에 기억, 설치 구성 저장/불러오기에도 포함

## [0.3.9] - 2026-12-11 · winget에서 찾기

### 추가
- 프로그램 관리 > winget ID 옆 [winget에서 찾기…]: 이름으로 `winget search`(조회만, 공식 winget 소스) → 결과에서 고르면 설치 방식 자동·winget ID 입력·`winget show` 검증·홈페이지 URL 채우기까지 한 번에
- 검색어는 60자 이내 안전한 문자만 허용, 명령은 인자 목록으로 실행(셸 미사용)
- 출력 파싱은 언어와 무관하게 '-----' 구분선 기준, 한글 등 전각 문자 폭 고려

## [0.3.8] - 2026-12-11 · 설명 칸 숨김

### 변경
- 목록의 '설명' 칸 제거 (복잡해 보임). 설명은 클릭 시 정보 카드와 이름 툴팁으로만 표시

## [0.3.7] - 2026-12-11 · 프로그램 설명 + 공식 사이트

### 추가
- programs.json `description` 필드 (200자 이내 한 줄): 83개 전부 한국어 한 줄 설명 작성
- 프로그램 목록에 '설명' 칸 표시
- 프로그램을 클릭하면 아래 정보 카드에 이름·설치 방식·라이선스/로그인·회사 확인 사항과 [공식 사이트 열기] 버튼
- 프로그램 관리 화면에 '설명' 입력칸 (새 프로그램 추가 시 직접 입력)

## [0.3.6] - 2026-12-11 · 오피스/원격 + Godot

### 추가
- 카테고리 '오피스 / 원격': Microsoft 365(자동+로그인, `Microsoft.Office`), Adobe Acrobat Reader(자동), 한컴오피스·한컴오피스 Viewer(직접 설치, winget 없음), TeamViewer(자동+로그인), AnyDesk(직접 설치, 2026-12-03 winget에서 제거됨)
- Godot Engine(자동, `GodotEngine.GodotEngine`), 카테고리 이름 '엔진 / Technical Artist'
- 역할 프리셋(아티스트/TA/개발자)에 Acrobat Reader 추가
- 총 83개 (자동 33 · 자동+로그인 27 · 직접 설치 23)

## [0.3.5] - 2026-12-11 · 상태 카드 + 새 디자인

### 추가
- 상태 카드 4개: 이 PC에 설치됨(설치/미설치/확인 불가), 이번에 새로 설치(선택·이미 설치·직접 설치), 새로 만들 폴더, 진행 상태(진행 중 n/전체, 지금 설치 중인 항목, 완료 후 성공·실패·추가 설정 개수)
- 프로그램 목록 '보기' 필터: 전체 / 선택한 것만 / 미설치만 / 설치됨만

### 변경
- 새 스타일시트(라이트/다크): 카드형 레이아웃, 둥근 모서리, 파란 포인트 색, 탭 밑줄, 새 체크박스·라디오·드롭다운 아이콘(`ui/assets/*.svg`), 얇은 진행 바
- '설치 시작'을 강조 버튼으로

## [0.3.4] - 2026-12-11 · 메인 화면 단순화

### 변경
- 상단을 한 줄 3단계로 정리: ① PC 종류 ② 역할 ③ 설치 위치(드라이브·연도)
- 폴더 미리보기와 프로그램 목록을 탭으로 분리 (탭 제목에 선택/생성 개수)
- 프로그램 목록: 설치 경로·참고 칸 숨김 → 이름/상태에 마우스를 올리면 표시. 체크된 항목이 있는 카테고리만 펼침
- 설치 방식 이름: 부분 자동 → 자동+로그인, 수동 → 직접 설치
- 자주 안 쓰는 버튼을 메뉴로: '프로그램 목록 관리 ▾'(기본값, 회사 승인, 추가·수정·삭제), '더보기 ▾'(구성 저장/불러오기, 앱 보관, 설치된 앱, 로그, 다크 모드)
- 테스트 폴더 경로 입력은 '테스트 폴더에 만들기'를 켰을 때만 표시. 실행 로그는 기본 숨김(더보기 > 실행 로그 보기), 환경 정보는 아래 상태 표시줄로 이동
- '실행 계획 보기' → '미리보기'

## [0.3.3] - 2026-12-11 · 대중적 툴 + 협업/메신저 추가, 필수 ✔ 표시

### 추가
- 카테고리 '협업 / 메신저': Slack, Discord, Notion, Microsoft Teams, Zoom, Google Drive, Dropbox, Miro, Frame.io Drive, 잔디, 네이버웍스, 카카오톡, Telegram, Google Workspace(웹), Jira·Confluence(웹)
- 기본: 반디집, 꿀뷰
- 아트: XnView MP, Figma, Inkscape, GIMP 3, Illustrator, After Effects, Substance 3D Sampler, Marvelous Designer, RizomUV, CLIP STUDIO PAINT
- TA/개발: Unity Hub, JetBrains Rider, Fork, Sourcetree, WinMerge, .NET SDK 10, WinDbg, Docker Desktop, GitHub Copilot(VS Code 확장)
- 총 76개. 자동 설치 항목은 모두 미러에서 winget ID 확인
- 역할 프리셋 보강 (아티스트/TA/개발자). 협업 툴은 팀마다 달라 프리셋에서 제외하고 직접 체크

### 변경
- 필수 표시를 ★ → ✔ 로 변경

## [0.3.2] - 2026-12-11 · 역할 프리셋 + 아트/DCC 프로그램 + 필수 칸

### 추가
- 역할 프리셋(`configs/defaults/role_presets.json`): 공통 기본 / 아티스트(2D/3D) / Technical Artist / 개발자 / 전체 선택. 메인 화면 '역할 프리셋'에서 고르면 필수 + 역할 프로그램을 체크. 수정본은 `%APPDATA%\PCSetupManager\role_presets.json`
- 회사 모드에서는 프리셋을 골라도 승인된 프로그램만 체크 (미승인 개수 표시)
- 프리셋 프로그램이 내 목록에 없으면 확인 후 기본 목록에서 추가 (기존 항목 유지, 저장 전 백업)
- 카테고리 '아트 / DCC' 추가. Blender, Creative Cloud, Photoshop, Substance 2종을 이동
- 프로그램 6개 추가 (총 40개): Maya, 3ds Max, ZBrush, Houdini, Marmoset Toolbag (수동 설치, 공식 페이지 안내), Krita (자동, winget `KDE.Krita`)
- 프로그램 목록에 '필수' 칸을 따로 표시 (이름 옆 표시 제거)

## [0.3.1] - 2026-12-10 · 휴대용 폴더 버전 + EXE 빌드 준비

### 추가
- 휴대용 폴더 버전(`PC_Setup_Portable`): PC_Setup.exe 실행기 + Windows용 Python 3.13.17(embeddable) + PySide6. Python 설치 없이 실행, 시스템 변경 없음
- `packaging/make_portable.sh`, `packaging/portable_launcher.c`, `packaging/README_PORTABLE.txt`
- 휴대용 폴더로 실행 중이면 "앱 보관"이 폴더 전체를 `00_PC_Setup/Release/PC_Setup_Portable`에 새 파일만 복사
- `packaging/PC_Setup.spec`: 단일 EXE(PC_Setup.exe), 콘솔 창 없음, 관리자 권한 요청 안 함, 기본 설정·템플릿 포함
- `scripts/build.ps1`: Python 있는 Windows PC에서 테스트 → 빌드 → EXE self-test → Release 복사(덮어쓰기 없음)
- `.github/workflows/build.yml`: GitHub Windows 서버에서 빌드 (Python 없는 PC용 EXE를 Artifacts로 제공)
- `PC_Setup.exe --self-test`: 포함된 설정·템플릿·Qt 로드만 확인 (파일 생성 없음)
- Linux에서 같은 spec으로 빌드해 self-test 통과 확인 (Windows 단일 EXE는 아직 미빌드)

### 확인 한계
- 휴대용 폴더는 Linux에서 구성·모듈 포함 여부·self-test(같은 app 폴더)만 확인. Wine 실행은 이 환경에서 실패해 Windows 실행은 사용자 PC 확인 필요

## [0.3.0] - 2026-12-10 · 폴더 구조 관리 + 실행 범위 + 앱 보관

### 추가
- 폴더 구조 관리 화면: 개인/회사 탭, 최상위·하위 폴더 추가, 이름 변경, 설정에서 삭제, 프리셋 저장/불러오기, 기본 구조 복원
- 폴더 구조 저장소: 기본 `configs/defaults/folder_layouts.json`(보존) / 사용 `%APPDATA%\PCSetupManager\folder_layouts.json` / 저장 시 백업
- 폴더 이름 검증: 상위 경로(..), 드라이브 경로, Windows 금지 문자, 예약어(CON 등), 끝 공백·마침표 거부
- 누적 Library: 처음 만든 경로를 앱 설정에 저장하고 다음 연도부터 재사용 (중복 생성·복사 없음), "Library 경로…"로 기존 폴더 지정
- 실행 범위 선택: 폴더 생성만 / 프로그램 설치만 / 둘 다
- 앱 보관: PC Setup Manager(EXE 또는 소스+Git)를 `<연도>\00_PC_Setup`에 새 파일만 복사, 현재 설정 스냅샷 저장
- `docs/REQUIREMENTS_CHECK.md`: 요구사항별 구현 여부

### 변경
- `configs/personal.json`, `configs/company.json` → `configs/defaults/folder_layouts.json` 하나로 통합
- 회사 구조에 Career/Personal/Library 이름이 있으면 저장 거부, 회사 Library는 항상 끔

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
