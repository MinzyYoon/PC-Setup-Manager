# 변경 이력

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
