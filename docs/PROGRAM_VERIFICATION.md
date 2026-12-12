# 프로그램 검증 결과

- 검증일: 2026-12-10
- 기준 파일: `configs/defaults/programs.json` (schema_version 2, 최초 기본 목록)
- 1차 검증 방법: winget 공식 커뮤니티 저장소(microsoft/winget-pkgs)를 미러링하는 winstall.app, wingetly.io에서 패키지 ID 존재와 게시자 확인
- 한계: 이 개발 환경(Linux)에서는 winget 공식 소스에 직접 접속할 수 없어서 미러로 확인했습니다. **무인 설치 실동작은 Windows에서 `scripts/verify_programs.ps1`로 2차 검증**한 뒤 이 문서를 갱신합니다.

## 설치 방식 기준

| 방식 | 의미 | 결과 표시 |
|---|---|---|
| AUTO | winget으로 자동 다운로드 및 무인 설치 | 성공 / 실패 / 기존 설치됨 |
| SEMI_AUTO | winget으로 설치 후 로그인·라이선스·설정이 필요 | 설치 성공 시 **추가 설정 필요** + 체크리스트 |
| MANUAL | 자동화하지 않음. 공식 다운로드 링크와 설치 가이드 제공 | **수동 설치 필요** (이미 설치돼 있으면 기존 설치됨) |

## 요약

- 전체 83개: AUTO 33 · SEMI_AUTO 27 · MANUAL 23 (2026-12-11 아트/DCC·협업·개발·오피스 추가)
- winget ID 확인 27개, winget에 없음 3개(알캡처, PureRef, Nsight Graphics), 설계상 수동 4개(Unreal Engine, Photoshop, Substance Painter/Designer)
- 명세에서 바뀐 점
  - Photoshop / Substance는 Creative Cloud 앱을 통해서만 설치되므로 **Adobe Creative Cloud(SEMI_AUTO)** 항목을 추가하고 각 앱은 MANUAL로 분류
  - Visual Studio Community는 최신 **2026** ID(`Microsoft.VisualStudio.Community`)를 기본으로 하고, Unreal 버전이 2026을 지원하지 않으면 2022(`Microsoft.VisualStudio.2022.Community`)로 바꿀 수 있게 대체 ID를 기록
  - Git LFS는 Git for Windows에 포함되어 있어서 보통 '기존 설치됨'으로 처리
  - GitLens는 winget이 아닌 VS Code 확장 설치 방식
  - "MCP 관련 개발 환경"은 이번 MVP 목록에서 제외 (Node.js, Python 설치로 기본 요건은 충족)
- ChatGPT는 winget 소스의 `OpenAI.ChatGPT`(MSIX)로 확인되어 Microsoft Store 소스를 쓰지 않음

## 프로그램별 결과 (schema v2, 2026-12-10)

| 카테고리 | 프로그램 | 설치 방식 | 실행 수단 | winget ID / 확장 ID | 패키지 조회 | 필수 | 개인 기본 체크 | 회사 | 관리자 | 확인 사항 |
|---|---|---|---|---|---|---|---|---|---|---|
| 기본 프로그램 | Google Chrome | AUTO | winget | `Google.Chrome` | id_confirmed_via_mirror | ★ | ✓ | 후보 | 예 |  |
| 기본 프로그램 | 알캡처 | MANUAL | manual | - | not_found | ★ | ✓ | 후보 |  | 알툴즈 기업 사용 라이선스 조건 확인 |
| 기본 프로그램 | 7-Zip | AUTO | winget | `7zip.7zip` | id_confirmed_via_mirror | ★ | ✓ | 후보 | 예 |  |
| 기본 프로그램 | Everything | AUTO | winget | `voidtools.Everything` | id_confirmed_via_mirror | ★ | ✓ | 후보 |  |  |
| 기본 프로그램 | Microsoft PowerToys | AUTO | winget | `Microsoft.PowerToys` | id_confirmed_via_mirror | ★ | ✓ | 후보 |  |  |
| 기본 프로그램 | Notepad++ | AUTO | winget | `Notepad++.Notepad++` | id_confirmed_via_mirror | ★ | ✓ | 후보 | 예 |  |
| 기본 프로그램 | PureRef | MANUAL | manual | - | not_found |  |  | 후보 |  | 개인 라이선스는 개인 용도 전용. 회사 사용은 Small business(3인 이하) 또는 Business 라이선스 필요 |
| 기본 프로그램 | OBS Studio | AUTO | winget | `OBSProject.OBSStudio` | id_confirmed_via_mirror |  |  | 후보 | 예 | 회사 화면 녹화 정책 확인 |
| 기본 프로그램 | VLC | AUTO | winget | `VideoLAN.VLC` | id_confirmed_via_mirror |  |  | 후보 | 예 |  |
| 기본 프로그램 | ShareX | AUTO | winget | `ShareX.ShareX` | id_confirmed_via_mirror |  |  | 후보 |  | 회사 화면 캡처/업로드 정책 확인 (ShareX 업로드 기능 비활성화 권장) |
| 개발 및 버전 관리 | Git for Windows | AUTO | winget | `Git.Git` | id_confirmed_via_mirror | ★ | ✓ | 후보 | 예 |  |
| 개발 및 버전 관리 | Git LFS | AUTO | winget | `GitHub.GitLFS` | id_confirmed_via_mirror |  |  | 후보 | 예 |  |
| 개발 및 버전 관리 | GitHub Desktop | SEMI_AUTO | winget | `GitHub.GitHubDesktop` | id_confirmed_via_mirror |  | ✓ | - |  | GitHub 계정 로그인 필요 |
| 개발 및 버전 관리 | Visual Studio Code | AUTO | winget | `Microsoft.VisualStudioCode` | id_confirmed_via_mirror | ★ | ✓ | 후보 |  |  |
| 개발 및 버전 관리 | GitLens (VS Code 확장) | AUTO | vscode_extension | `eamodio.gitlens` | n/a |  |  | 후보 |  |  |
| 개발 및 버전 관리 | Visual Studio Community | SEMI_AUTO | winget | `Microsoft.VisualStudio.2022.Community`, `Microsoft.VisualStudio.Community` | id_confirmed_via_mirror |  |  | 후보 | 예 | Visual Studio Community는 기업 사용 제한이 있음(일정 규모 이상 기업은 Professional/Enterprise 필요). 회사 라이선스 정책 확인 |
| 개발 및 버전 관리 | Python | AUTO | winget | `Python.Python.3.13`, `Python.Python.3.12`, `Python.Python.3.11` | id_confirmed_via_mirror | ★ | ✓ | 후보 |  |  |
| 개발 및 버전 관리 | Node.js LTS | AUTO | winget | `OpenJS.NodeJS.LTS` | id_confirmed_via_mirror |  | ✓ | 후보 | 예 |  |
| 개발 및 버전 관리 | Windows Terminal | AUTO | winget | `Microsoft.WindowsTerminal` | id_confirmed_via_mirror | ★ | ✓ | 후보 |  |  |
| 개발 및 버전 관리 | CMake | AUTO | winget | `Kitware.CMake` | id_confirmed_via_mirror |  |  | 후보 | 예 |  |
| 개발 및 버전 관리 | Perforce P4V | SEMI_AUTO | winget | `Perforce.P4V` | id_confirmed_via_mirror |  |  | 후보 | 예 | 회사 Perforce 서버/계정 정책 확인 |
| Technical Artist | Epic Games Launcher | SEMI_AUTO | winget | `EpicGames.EpicGamesLauncher` | id_confirmed_via_mirror |  |  | 후보 | 예 | 회사 Epic 계정 사용 정책 확인 |
| Technical Artist | Unreal Engine | MANUAL | manual | - | n/a |  |  | 후보 |  | 회사는 사내 엔진 또는 소스 커스텀 빌드를 쓸 수 있음. 런처 설치 대신 사내 가이드를 따름 |
| Technical Artist | Blender | AUTO | winget | `BlenderFoundation.Blender`, `BlenderFoundation.Blender.LTS.4.5`, `BlenderFoundation.Blender.LTS.4.2` | id_confirmed_via_mirror |  |  | 후보 | 예 |  |
| Technical Artist | Adobe Creative Cloud | SEMI_AUTO | winget | `Adobe.CreativeCloud` | id_confirmed_via_mirror |  |  | 후보 |  | 회사 Adobe 계정/배포 방식 확인 |
| Technical Artist | Adobe Photoshop | MANUAL | manual | - | n/a |  |  | 후보 |  | 회사 Adobe 라이선스 확인 |
| Technical Artist | Substance 3D Painter | MANUAL | manual | - | n/a |  |  | 후보 |  | 회사 Adobe 라이선스 확인 |
| Technical Artist | Substance 3D Designer | MANUAL | manual | - | n/a |  |  | 후보 |  | 회사 Adobe 라이선스 확인 |
| Technical Artist | RenderDoc | AUTO | winget | `BaldurKarlsson.RenderDoc` | id_confirmed_via_mirror |  | ✓ | 후보 | 예 |  |
| Technical Artist | NVIDIA Nsight Graphics | MANUAL | manual | - | not_found |  |  | 후보 |  | NVIDIA 개발자 계정 필요할 수 있음 |
| Technical Artist | Microsoft PIX | AUTO | winget | `Microsoft.PIX` | id_confirmed_via_mirror |  |  | 후보 | 예 |  |
| AI 개발 환경 | Cursor | SEMI_AUTO | winget | `Anysphere.Cursor` | id_confirmed_via_mirror |  | ✓ | - |  | 계정 로그인, 유료 플랜 선택 |
| AI 개발 환경 | Claude Code | SEMI_AUTO | winget | `Anthropic.ClaudeCode` | id_confirmed_via_mirror |  | ✓ | - |  | Claude 계정 로그인 |
| AI 개발 환경 | ChatGPT | SEMI_AUTO | winget | `OpenAI.ChatGPT` | id_confirmed_via_mirror |  |  | - |  | OpenAI 계정 로그인 |

- 회사 후보 항목의 승인 상태는 모두 **UNVERIFIED**(확인 전, 선택 불가)로 시작합니다. GUI의 "회사 승인 상태 편집"에서 바꿉니다.
- 버전 선택: Python(3.13 기본, 3.12, 3.11), Visual Studio(2022 기본, 2026), Blender(최신 기본, 4.5 LTS, 4.2 LTS). 3.12, 3.11, LTS ID는 winget 카탈로그 검색 결과 기준이며 B단계 조회 스크립트로 재확인합니다.
- Visual Studio: Epic 공식 문서 기준 UE 5.5~5.7 기본 VS 2022(17.14), VS 2026은 5.7 실험적, 5.8부터 지원 → 2022 기본.
- PureRef: 개인 라이선스는 개인 용도 전용, 회사는 Small business(3인 이하) 또는 Business 라이선스 필요.

## 2026-12-11 추가 (아트 / DCC)

| 프로그램 | 방식 | winget ID | 근거 / 비고 |
|---|---|---|---|
| Autodesk Maya | MANUAL | - | winget 공식 패키지 없음. Autodesk 계정/Autodesk Access 설치, 라이선스 필요 |
| Autodesk 3ds Max | MANUAL | - | 위와 같음 |
| Maxon ZBrush | MANUAL | - | Maxon App으로 설치·라이선스 |
| SideFX Houdini | MANUAL | - | SideFX Launcher 설치 권장. Apprentice는 비상업용 |
| Marmoset Toolbag | MANUAL | - | 공식 사이트 설치, 라이선스 필요 |
| Krita | AUTO | `KDE.Krita` | winstall.app에서 ID 확인(5.3.5.0). 무인 설치는 Windows 2차 검증 대상 |

## 2026-12-11 추가 2 (대중적 툴, 협업/메신저)

winget ID는 winstall.app / wingetly.io 미러에서 확인 (공식 CDN은 개발 환경에서 차단). 무인 설치는 Windows 2차 검증 대상.

| 프로그램 | 카테고리 | 방식 | ID | 비고 |
|---|---|---|---|---|
| 반디집 (Bandizip) | 기본 프로그램 | AUTO | `Bandisoft.Bandizip` | 개인 무료, 기업 유료 |
| 꿀뷰 (Honeyview) | 기본 프로그램 | AUTO | `Bandisoft.Honeyview` | 회사 설치 허용 여부 확인 |
| Discord | 협업 / 메신저 | SEMI_AUTO | `Discord.Discord` | 회사 메신저 정책 확인 |
| Slack | 협업 / 메신저 | SEMI_AUTO | `SlackTechnologies.Slack` | 회사 워크스페이스 사용 여부 확인 |
| Notion | 협업 / 메신저 | SEMI_AUTO | `Notion.Notion` | 회사 문서 도구 정책 확인 |
| 카카오톡 | 협업 / 메신저 | SEMI_AUTO | `Kakao.KakaoTalk` | 회사 메신저 정책 확인 |
| Microsoft Teams | 협업 / 메신저 | SEMI_AUTO | `Microsoft.Teams` | 새 Teams(MSIX) |
| Zoom | 협업 / 메신저 | SEMI_AUTO | `Zoom.Zoom` | 회사 화상회의 도구 확인 |
| Google Drive (데스크톱) | 협업 / 메신저 | SEMI_AUTO | `Google.GoogleDrive` | 회사 Google Workspace 사용 여부·외부 공유 정책 확인 |
| Dropbox | 협업 / 메신저 | SEMI_AUTO | `Dropbox.Dropbox` | 외부 클라우드 공유 정책 확인 |
| Miro | 협업 / 메신저 | SEMI_AUTO | `Miro.Miro` | 회사 Miro 계정 확인 |
| Frame.io Drive | 협업 / 메신저 | SEMI_AUTO | `Frameio.FrameioDrive` | 영상/이미지 리뷰·공유. 웹(frame.io)만 써도 됨 |
| 잔디 (JANDI) | 협업 / 메신저 | SEMI_AUTO | `TossLab.JANDI` | 회사 메신저 확인 |
| 네이버웍스 (NAVER WORKS) | 협업 / 메신저 | SEMI_AUTO | `WorksMobile.NAVERWORKS` | 회사 메신저 확인 |
| Telegram | 협업 / 메신저 | SEMI_AUTO | `Telegram.TelegramDesktop` | 회사 메신저 정책 확인 |
| Google Workspace (Chat·Meet·Docs, 웹) | 협업 / 메신저 | MANUAL | - | 웹 서비스. 설치 없이 브라우저에서 사용 |
| Jira · Confluence (웹) | 협업 / 메신저 | MANUAL | - | 웹 서비스. 설치 없이 브라우저에서 사용 |
| JetBrains Rider | 개발 및 버전 관리 | SEMI_AUTO | `JetBrains.Rider` | 회사 JetBrains 라이선스 확인 |
| Fork (Git 클라이언트) | 개발 및 버전 관리 | AUTO | `Fork.Fork` | 평가판 후 유료 |
| Sourcetree | 개발 및 버전 관리 | AUTO | `Atlassian.Sourcetree` | 회사 설치 허용 여부 확인 |
| WinMerge | 개발 및 버전 관리 | AUTO | `WinMerge.WinMerge` | 오픈소스. 회사 설치 허용 여부 확인 |
| .NET SDK 10 | 개발 및 버전 관리 | AUTO | `Microsoft.DotNet.SDK.10` | 회사 설치 허용 여부 확인 |
| WinDbg | 개발 및 버전 관리 | AUTO | `Microsoft.WinDbg` | Microsoft Store(MSIX) 앱 |
| Docker Desktop | 개발 및 버전 관리 | SEMI_AUTO | `Docker.DockerDesktop` | 250인 이상 기업은 유료 구독 필요 |
| XnView MP | 아트 / DCC | AUTO | `XnSoft.XnViewMP` | 텍스처/DDS 등 이미지 뷰어 |
| Figma | 아트 / DCC | SEMI_AUTO | `Figma.Figma` | 회사 Figma 조직 계정 확인 |
| Inkscape | 아트 / DCC | AUTO | `Inkscape.Inkscape` | 오픈소스(GPL). 회사 설치 허용 여부 확인 |
| GIMP 3 | 아트 / DCC | AUTO | `GIMP.GIMP.3` | 오픈소스(GPL). 회사 설치 허용 여부 확인 |
| Adobe Illustrator | 아트 / DCC | MANUAL | - | Creative Cloud 앱에서 설치 |
| Adobe After Effects | 아트 / DCC | MANUAL | - | Creative Cloud 앱에서 설치 |
| Substance 3D Sampler | 아트 / DCC | MANUAL | - | Creative Cloud 앱에서 설치 |
| Marvelous Designer | 아트 / DCC | MANUAL | - | winget 공식 패키지 없음 |
| RizomUV | 아트 / DCC | MANUAL | - | winget 공식 패키지 없음 |
| CLIP STUDIO PAINT | 아트 / DCC | MANUAL | - | winget 공식 패키지 없음 |
| Unity Hub | Technical Artist | SEMI_AUTO | `Unity.UnityHub` | 회사 Unity 라이선스(Pro/Enterprise) 확인 |
| GitHub Copilot (VS Code 확장) | AI 개발 환경 | AUTO | GitHub.copilot | code --install-extension 으로 설치 |

## 2026-12-11 추가 3 (오피스 / 원격 / 엔진)

| 프로그램 | 방식 | ID | 비고 |
|---|---|---|---|
| Microsoft 365 | SEMI_AUTO | `Microsoft.Office` | Microsoft 365 Apps for enterprise. 회사는 보통 IT가 배포 |
| Adobe Acrobat Reader | AUTO | `Adobe.Acrobat.Reader.64-bit` | |
| 한컴오피스 / Viewer | MANUAL | - | winget 공식 패키지 없음 |
| TeamViewer | SEMI_AUTO | `TeamViewer.TeamViewer` | 원격 도구: 회사 보안 정책 확인 |
| AnyDesk | MANUAL | (`AnyDesk.AnyDesk` 제거됨) | 2026-12-03 winget 저장소에서 제거 확인 |
| Godot Engine | AUTO | `GodotEngine.GodotEngine` | 포터블, 자동 감지 없음 |

## Windows 2차 검증 (두 단계로 분리)

1. **패키지 조회** `scripts/verify_packages.ps1` — 설치하지 않음. `winget show --id <ID> -e --source winget`으로 존재, 게시자, 설치 유형(msi/exe/inno/msix), 범위(user/machine) 확인 → `verification.package_query`
2. **실제 설치 테스트** `scripts/test_install.ps1` — **사용자 확인 후에만 실행**, Windows Sandbox 권장. `--silent` 설치 중 창/UAC 여부, 종료 코드 확인 → `verification.silent_install`

## 2026-12-12 추가: 게임 / 런처 (개인 PC 전용)

winget ID는 wingetly.io(winget-pkgs 미러)의 gaming 태그에서 확인. 무인 설치는 Windows에서 2차 검증 필요.

| 프로그램 | 설치 방식 | winget ID | 비고 |
|---|---|---|---|
| Steam | SEMI_AUTO | `Valve.Steam` | 로그인·라이브러리 위치 지정 |
| Battle.net | SEMI_AUTO | `Blizzard.BattleNet` | |
| EA app | SEMI_AUTO | `ElectronicArts.EADesktop` | Origin 후속 |
| Ubisoft Connect | SEMI_AUTO | `Ubisoft.Connect` | |
| GOG GALAXY | SEMI_AUTO | `GOG.Galaxy` | |
