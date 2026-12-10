# 설계 결정 기록

| 날짜 | 결정 | 이유 |
|---|---|---|
| 2026-12-10 | GUI는 PySide6 | 다크 모드, 백그라운드 작업, 표/트리 위젯. EXE 크기 증가는 감수 |
| 2026-12-10 | 모든 변경은 Action/Plan으로 표현, 실행 전 계획 확인 창 필수 | 기존 파일 보호, 실행 전 확인 요구 |
| 2026-12-10 | 파일 생성은 `open(path, "x")`, 삭제 코드 없음 | 덮어쓰기·삭제 원천 차단 |
| 2026-12-10 | 같은 이름의 다른 종류(폴더 자리에 파일)는 실행하지 않고 실패로 표시 | 사용자 파일 보호 |
| 2026-12-10 | 설치 방식(install_type: AUTO/SEMI_AUTO/MANUAL)과 실행 수단(installer.method: winget/vscode_extension/manual) 분리 | 사용자 요구. 같은 수단이라도 설치 후 개입 여부가 다름 |
| 2026-12-10 | required(필수 표시)와 default_selected(개인/회사 기본 체크) 분리. 회사 기본 체크는 코드에서 항상 false | 사용자 요구, 회사 보안 |
| 2026-12-10 | 회사 사용은 company.candidate(후보)와 company.approval(UNVERIFIED/APPROVED/REJECTED) 분리, 기본 UNVERIFIED. APPROVED만 선택 가능 | 사용자 요구 |
| 2026-12-10 | GUI에서 바꾼 기본 선택·승인 상태는 `%APPDATA%\PCSetupManager\user_programs.json`에 저장, 원본 programs.json은 수정하지 않음 | 원본 설정 보호, 업데이트 시 충돌 방지 |
| 2026-12-10 | Visual Studio 기본 버전 2022 | Epic 문서: UE 5.5~5.7 기본 VS 2022 17.14, VS 2026은 5.7 실험적, 5.8부터 지원. 2022는 5.2~5.8 모두 지원 |
| 2026-12-10 | VS 워크로드: NativeGame, NativeDesktop, ManagedDesktop | Epic 문서의 UE 필수 워크로드 |
| 2026-12-10 | Python 버전 3.13 기본, 3.12/3.11 선택 | 3.11은 UE 내장 Python 계열과 맞춤 |
| 2026-12-10 | Blender 최신 기본, 4.5 LTS / 4.2 LTS 선택 | winget에 LTS별 별도 ID 존재 |
| 2026-12-10 | Unreal Engine은 MANUAL, 회사는 사내 엔진/커스텀 빌드 우선 | 런처 로그인 필요, 회사 환경 다양성 |
| 2026-12-10 | AI 도구, GitHub Desktop은 회사 후보에서 제외 | 회사 PC AI 기본 설치 금지, 개인 GitHub 분리 |
| 2026-12-10 | 설치 구성 저장은 새 파일만 (같은 이름이면 저장 거부) | 덮어쓰기 금지 |
| 2026-12-10 | 설치 감지는 읽기 전용 (레지스트리/명령/Appx/VS Code 확장/경로), winget 감지는 B단계 | A단계는 시스템 변경 없음 |
| 2026-12-10 | Windows 2차 검증은 패키지 조회(verify_packages)와 실제 설치 테스트(test_install) 분리, 설치 테스트는 사용자 확인 후 | 사용자 요구 |
