# TODO

## Windows 확인 (사용자)
- [ ] `scripts\run_dev.ps1` 실행, `docs/TEST_PLAN.md`의 A단계, 프로그램 관리(P), 폴더 구조(F), 실행 범위(R), 앱 보관/연도/Library(X) 확인
- [ ] `scripts\verify_packages.ps1` 실행 (조회만, 설치 없음) → 결과 공유
- [ ] 실제 설치 테스트 `scripts\test_install.ps1` (**사용자 확인 후**, Windows Sandbox 권장)
- [ ] 실제 드라이브 구성 확인 후 저장소 로컬 경로 확정 (`<작업 SSD>:\2026\00_PC_Setup\PC_Setup_Manager`)
- [ ] GitHub `PC-Setup-Manager` Private 저장소 연결 (GitHub 계정 연결 + 사용자 확인 후)

## B단계 남은 일
- [ ] 실제 설치 결과로 설치 감지(레지스트리 이름 패턴) 보정
- [ ] `winget list`를 감지 방법에 추가할지 결정 (현재는 속도 때문에 미사용)

## C단계
- [x] PyInstaller 빌드 스크립트 (`scripts/build.ps1`, `packaging/PC_Setup.spec`), `00_PC_Setup\Release` 배포
- [x] GitHub Actions Windows 빌드 (`.github/workflows/build.yml`)
- [ ] 실제 Windows EXE 빌드 (GitHub 연결 후 Actions, 또는 Python 있는 PC에서 build.ps1)
- [ ] Python 미설치 PC / Sandbox에서 EXE 실행 테스트

## 보류 (이번 범위 아님)
- 백업, 아카이빙(이전 연도 이동), 프로젝트 관리, Library 내용 관리, GitHub 자동 연동, Windows 환경설정 변경
- 앱 안에서 프로그램 직접 제거 (현재는 Windows '설치된 앱' 화면 연결만)
