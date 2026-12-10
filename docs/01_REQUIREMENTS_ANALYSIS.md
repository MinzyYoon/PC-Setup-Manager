# 01. 요구사항 분석 및 구현 가능성 검토

- 문서 버전: v0.1 (2026-12-10)
- 기준 문서: PC Setup Manager 개발 요구사항 명세서 v1.0
- 상태: 검토 요청 중

> **2026-12-10 범위 축소 안내**: MVP는 "폴더 구조 생성 + 프로그램 설치"만 다룹니다. 이 문서의 5절(Windows 환경설정)과 6절 D1·D2·D4(라이브러리, 연도 연속성, 회사 Git 설정)는 추후 확장 시 참고용입니다. D3(앱 설정 위치)은 03 문서 A2에 반영했습니다. 4절 프로그램 목록은 `PROGRAM_VERIFICATION.md`와 `configs/programs.json`이 최신 기준입니다.

---

## 1. 기존 코드 / 스크립트 분석 결과

현재 프로젝트에는 기존 코드, 자동화 스크립트, 저장소가 없습니다. 따라서 재사용할 자산은 없고 새로 작성합니다.
기존에 사용하던 PowerShell 스크립트나 설치 목록이 PC에 있다면 공유해 주시면 `programs.json` 초안에 반영하겠습니다.

## 2. 전체 판정 요약

| 구분 | 판정 | 비고 |
|---|---|---|
| 폴더 구조 생성 (연도별, 개인/회사) | ✅ 가능 | JSON 설정 기반, 기존 폴더/파일 보호 |
| 프로그램 설치 (winget) | ✅ 대부분 가능 | 일부는 수동 설치 항목으로 분류 필요 (아래 4절) |
| 설치 상태 검사 | ✅ 가능 | winget + 레지스트리 Uninstall 키 이중 검사 |
| Git 초기화 / 설정 / LFS | ✅ 가능 | Git 설치 이후 단계로 순서 보장 필요 |
| GitHub 인증 | ⚠️ 부분 가능 | 공식 절차(Git Credential Manager, `gh auth login`)를 실행만 해주고 토큰은 저장하지 않음 |
| 프로젝트 템플릿 생성 | ✅ 가능 | 유형별 폴더 on/off |
| Windows 탐색기 설정 | ✅ 가능 | 확장자/숨김 파일은 HKCU 레지스트리, 관리자 권한 불필요 |
| 빠른 액세스 등록 | ⚠️ 부분 가능 | Shell COM(`pintohome`)으로 가능하나 공식 API가 아님 → 실패 시 수동 안내 |
| Chrome / 캡처 / 녹화 저장 경로 | ⚠️ 부분 가능 | 아래 5절 참고. Chrome은 수동 안내 권장 |
| 시스템 정보 (GPU, RAM, 드라이브 등) | ✅ 가능 | WMI/CIM 조회 (읽기 전용) |
| 드라이버 자동 설치 | ❌ 하지 않음 (명세 의도와 일치) | 하드웨어 정보 + 공식 다운로드 링크 안내 |
| 연도 변경 / 아카이브 | ✅ 가능 | 복사 → SHA-256 검증 → 사용자 확인. 원본 삭제 없음 |
| Duplicate Finder | ✅ 가능 | 크기 → 해시 순 비교, 리포트만 생성 |
| Backup Manager | ✅ 가능 | 복사 + 검증 + 로그 |
| GUI (다크모드, 진행률, 백그라운드 작업) | ✅ 가능 | PySide6 권장 (3절) |
| 단일 EXE 배포 | ✅ 가능 | 서명 없는 EXE는 SmartScreen/백신 경고 가능 (7절) |
| 회사 모드 안전장치 | ✅ 가능 | 기본값 비활성 + 정책 차단 감지 시 중단 |

## 3. 기술 선택 검토

### GUI: PySide6 권장

| 항목 | PySide6 | Tkinter |
|---|---|---|
| 다크 모드 | 기본 지원 (Qt 6.5+ 스타일, 팔레트) | 직접 구현 필요 |
| 백그라운드 작업 | `QThreadPool` + Signal로 안전한 UI 갱신 | 스레드 → UI 갱신이 번거로움 |
| 체크박스 목록, 표, 진행률 | 모델/뷰로 깔끔하게 구현 | 기본 위젯이 제한적 |
| EXE 크기 | 약 60~120MB | 약 10~20MB |
| 라이선스 | LGPL (개인/사내 사용 문제 없음) | PSF |

12개 메뉴, 상태 표시 표, 다크 모드, 진행률 요구를 고려하면 PySide6가 적합합니다. EXE 크기가 커지는 것이 유일한 단점입니다.

### 설치 엔진: winget CLI

- `winget install --id <ID> -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity`
- 설치 여부: `winget list --id <ID> -e` 종료 코드 + `winget export`(JSON)로 전체 목록 확보
- **주의**: winget 텍스트 출력은 시스템 언어(한국어)에 따라 바뀌므로 텍스트 파싱에 의존하지 않고 종료 코드와 JSON만 사용
- 새 Windows 11에서는 App Installer(winget)가 구버전이거나 소스 동기화가 안 된 경우가 있음 → `bootstrap.ps1`에서 확인 후 안내
- 설치 프로그램별로 UAC 창이 뜰 수 있음. 앱 자체는 일반 권한으로 실행하고, 필요한 설치만 UAC로 승격되도록 함

## 4. 프로그램 설치 목록 검토

> winget ID는 1차 조사 결과이며, MVP 단계에서 Windows 환경에서 `winget show --id <ID> -e`로 하나씩 검증한 뒤 `programs.json`에 확정합니다.
> 이 개발 환경은 Linux라 지금 실제 검증은 불가합니다.

### 자동 설치 (winget) 후보

| 프로그램 | winget ID (검증 예정) | 비고 |
|---|---|---|
| Google Chrome | Google.Chrome | |
| 7-Zip | 7zip.7zip | |
| Everything | voidtools.Everything | |
| PowerToys | Microsoft.PowerToys | |
| Notepad++ | Notepad++.Notepad++ | |
| PureRef | IdeaSpark.PureRef | 공식 사이트는 다운로드 시 기부 페이지 거침. winget 존재 여부 확인 필요 |
| OBS Studio | OBSProject.OBSStudio | |
| VLC | VideoLAN.VLC | |
| ShareX | ShareX.ShareX | |
| Git for Windows | Git.Git | |
| Git LFS | GitHub.GitLFS | Git for Windows에 포함되어 있어 `git lfs install`만 필요할 수 있음 |
| GitHub Desktop | GitHub.GitHubDesktop | |
| VS Code | Microsoft.VisualStudioCode | |
| Visual Studio Community | Microsoft.VisualStudio.2022.Community (또는 2026 버전 ID) | 워크로드를 `--override`로 지정. 사용할 UE 버전과 호환되는 VS 버전 확인 필요 |
| Python | Python.Python.3.12 등 | 버전 고정 필요 |
| Node.js LTS | OpenJS.NodeJS.LTS | |
| Windows Terminal | Microsoft.WindowsTerminal | Windows 11에는 기본 포함 → 대부분 건너뜀 |
| CMake | Kitware.CMake | |
| Perforce P4V | Perforce.P4V | |
| Epic Games Launcher | EpicGames.EpicGamesLauncher | |
| Blender | BlenderFoundation.Blender | |
| RenderDoc | BaldurKarlsson.RenderDoc | |
| Microsoft PIX | Microsoft.PIX | |
| Cursor | Anysphere.Cursor | 확인됨 ([winstall](https://winstall.app/apps/Anysphere.Cursor)) |
| Claude Code | Anthropic.ClaudeCode | 확인됨 ([winstall](https://winstall.app/apps/Anthropic.ClaudeCode)). 공식 설치 스크립트 방식도 있음 |
| ChatGPT | Microsoft Store 소스 (msstore) | Store 앱이라 회사 PC에서 차단될 수 있음 |

### winget이 아닌 방식

| 프로그램 | 방식 | 이유 |
|---|---|---|
| GitLens | `code --install-extension eamodio.gitlens` | VS Code 확장이라 winget 대상이 아님 |
| 알캡처 | 공식 다운로드 페이지 안내 (winget 등록 여부 확인 후 결정) | 국내 프로그램으로 winget 미등록 가능성 높음 |
| NVIDIA Nsight Graphics | 공식 다운로드 페이지 안내 | NVIDIA 개발자 로그인 필요 가능성 |

### 수동 설치 항목 (라이선스 / 로그인 필요)

| 프로그램 | 안내 방식 |
|---|---|
| Unreal Engine | Epic Games Launcher 설치 후 런처에서 엔진 버전 설치 안내. 설치 경로/버전은 검사 항목으로 표시 |
| Unreal Insights | 엔진 설치 여부와 함께 확인 항목 |
| Adobe Photoshop | Creative Cloud 설치 및 로그인 안내 |
| Substance 3D Painter / Designer | Creative Cloud 또는 Adobe 계정 안내 |

### 정의가 필요한 항목

- **MCP 관련 개발 환경**: 범위가 넓습니다. 제안: Node.js LTS + Python + `uv`(Python MCP 서버 실행용) 설치 확인으로 정의. 다른 의도가 있으면 알려주세요.

## 5. Windows 환경설정 검토

| 설정 | 방법 | 판정 |
|---|---|---|
| 파일 확장자 표시 | `HKCU\...\Explorer\Advanced\HideFileExt = 0` | ✅ 이전 값 기록 후 변경, 되돌리기 가능 |
| 숨김 파일 표시 | `HKCU\...\Explorer\Advanced\Hidden = 1` | ✅ 동일 |
| 빠른 액세스 등록 | Shell COM `pintohome` | ⚠️ 비공식 방법. 실패 시 수동 안내 |
| 99_Temp 하위 폴더 생성 | 폴더 생성 | ✅ |
| Chrome 다운로드 경로 | 정책 레지스트리를 쓰면 Chrome에 "조직에서 관리" 표시가 뜸, Preferences 파일 직접 수정은 불안정 | ⚠️ 수동 안내 권장 |
| ShareX 저장 경로 | 설정 JSON 수정 (프로그램 종료 상태에서) | ⚠️ 가능하나 버전 의존적 → 2차 |
| OBS 녹화 경로 | 프로필 `basic.ini` 수정 | ⚠️ 가능하나 첫 실행 이후에만 파일 존재 → 2차 |
| 알캡처 저장 경로 | 공식 설정 방법 불명확 | 수동 안내 |
| Windows 다운로드 폴더 위치 변경 | Known Folder 이동 API | ⚠️ 위험도 높음 → 수동 안내만 권장 |
| PATH 확인 (Python/Git/Node) | `where` / 레지스트리 조회 | ✅ 읽기 전용 |
| VS Code 확장 설치 | `code --install-extension` | ✅ |
| Windows Update 상태 | 읽기 전용 조회 + 설정 화면 열기 | ✅ |

## 6. 구조상 결정이 필요한 사항

명세 내용 중 서로 맞물리는 부분이 있어 결정이 필요합니다. 각 항목에 제안을 적었습니다.

### D1. 공용 라이브러리 위치 vs 연도 폴더
명세: 라이브러리는 `2026/02_Projects/00_Library`에 두되 연도마다 복사하지 않음.
문제: 2027년이 되면 `2027/02_Projects/`에는 라이브러리가 없게 됩니다.
**제안**: 라이브러리의 실제 경로는 설정 파일(`library_path`)로 관리하고, 처음 만든 위치(예: `D:/2026/02_Projects/00_Library`)를 계속 사용합니다. 새 연도 폴더에는 복사하지 않고, 필요하면 바로가기(.lnk)만 생성합니다. 추후 SSD/HDD 별도 경로로 옮기는 것도 설정값 변경만으로 가능합니다.

### D2. 00_PC_Setup의 연도 간 연속성
명세: `00_PC_Setup`은 연도 폴더 안에 있지만 Git 이력은 이어져야 함.
**제안**: 새 연도 생성 시 이전 연도의 `00_PC_Setup`을 **복사**(Git 이력 포함)하고 이전 것은 그대로 둡니다. 원격 저장소(GitHub Private)를 쓰면 새 연도에서 clone하는 방식도 지원합니다. 이동이 아닌 복사이므로 원본은 보존됩니다.

### D3. 프로그램 자체 설정 저장 위치
**제안**: 앱 설정은 `%APPDATA%\PCSetupManager\settings.json`에 저장하고, 사용자가 원하면 `00_PC_Setup/Configs/`로 내보내기/불러오기합니다. 그래야 연도 폴더가 없는 새 PC에서도 바로 실행됩니다.

### D4. 회사 모드 Git 전역 설정
회사 PC에는 이미 회사용 `git config --global` 값이 있을 수 있습니다.
**제안**: 회사 모드에서는 전역 설정을 덮어쓰지 않고 현재 값만 표시합니다. 변경은 사용자가 명시적으로 선택한 경우에만 합니다.

## 7. 위험 요소 및 제약

| 위험 | 영향 | 대응 |
|---|---|---|
| 개발 환경이 Linux | Windows 실제 동작(winget, 레지스트리, UAC)은 여기서 검증 불가 | 핵심 로직은 OS 독립적으로 분리해 단위 테스트. Windows 의존 부분은 모의(mock) 테스트 후 사용자의 Windows PC에서 실기 테스트 필요 |
| 서명 없는 EXE | SmartScreen 경고, 백신 오탐 | `--onedir` 빌드 옵션 제공, 오탐 시 대응 가이드. 코드 서명 인증서는 선택 사항 |
| winget 패키지 ID 변경 | 설치 실패 | ID를 JSON으로 관리, 실행 시 `winget show`로 사전 검증 |
| 회사 보안 정책 (AppLocker, 프록시, Store 차단) | 실행 또는 설치 실패 | 회사 모드 기본값 비활성, 차단 감지 시 해당 작업 중단 및 로그 |
| 설치 중 재부팅 필요 (VS, 드라이버 등) | 후속 작업 실패 | winget 종료 코드로 재부팅 필요 여부 표시, 재실행 시 이어서 진행 |
| 대용량 아카이브/중복 검색 | 시간 오래 걸림 | 백그라운드 처리, 진행률, 취소 버튼 |

## 8. 결론

명세의 모든 기능은 구현 가능하며, 드라이버 설치와 일부 앱 저장 경로 변경처럼 공식 방법이 없는 항목은 명세 방침대로 수동 안내로 처리합니다.
위 6절의 결정 사항(D1~D4)과 4절의 "MCP 관련 개발 환경" 정의만 확인되면 MVP 구현을 시작할 수 있습니다.
