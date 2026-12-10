# TODO

## A단계 남은 확인 (Windows)
- [ ] Windows 11에서 `scripts/run_dev.ps1` 실행, `docs/TEST_PLAN.md` A단계 체크리스트 확인
- [ ] 실제 드라이브 구성 확인 후 저장소 로컬 경로 확정 (`<작업 SSD>:\2026\00_PC_Setup\PC_Setup_Manager`)
- [ ] GitHub `PC-Setup-Manager` Private 저장소 연결 (사용자 확인 후)

## B단계 (프로그램 설치 자동화)
- [ ] `scripts/verify_packages.ps1`: winget 패키지 조회만 (설치 없음)
- [ ] `scripts/test_install.ps1`: 실제 설치 테스트 (사용자 확인 후, 가능하면 Windows Sandbox)
- [ ] winget 감지 추가, 설치 실행, 종료 코드 해석
- [ ] 결과 5분류 화면, 수동 설치 체크리스트, 추가 설정 체크리스트
- [ ] 회사 모드 관리자 권한/정책 차단 처리
- [ ] VS Code 확장 설치 (GitLens)

## C단계
- [ ] PyInstaller 빌드 스크립트, Release 폴더 배포
- [ ] Python 미설치 PC 테스트

## 보류 (이번 범위 아님)
- 백업, 아카이빙, 프로젝트 관리, 라이브러리 관리, GitHub 자동 연동, Windows 환경설정 변경
