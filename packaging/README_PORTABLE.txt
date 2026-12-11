PC Setup Manager - 휴대용 폴더 버전
===================================

Python을 설치하지 않아도 실행됩니다. 이 폴더 안에 실행용 Python이 들어 있습니다.
PC 설정이나 레지스트리를 바꾸지 않고, 폴더를 지우면 흔적이 남지 않습니다.
(사용자 설정만 %APPDATA%\PCSetupManager 에 저장됩니다.)

[실행]
1. 이 폴더 전체를 원하는 위치에 복사합니다. (예: D:\2026\00_PC_Setup\Release\PC_Setup_Portable)
   PC_Setup.exe만 따로 복사하면 실행되지 않습니다. runtime, app 폴더가 같이 있어야 합니다.
2. PC_Setup.exe를 더블클릭합니다.
   "Windows의 PC 보호" 창이 뜨면 [추가 정보] > [실행]을 누릅니다. (서명되지 않은 새 프로그램이라 뜨는 경고)

[처음 확인할 것 - 실제 드라이브를 건드리지 않는 테스트]
1. 상단의 "테스트 경로"를 켭니다.
2. 아래 실행 범위를 "폴더만"으로 고릅니다.
3. [실행 계획 보기]에서 만들어질 폴더를 확인하고 [폴더 생성]을 누릅니다.
4. 결과 창과 테스트 경로에 폴더가 생겼는지 확인합니다.
5. "프로그램 관리…", "폴더 구조 관리…" 창이 열리는지 확인합니다.
프로그램 실제 설치는 아직 누르지 마세요. (설치 테스트는 별도로 진행)

[구성]
PC_Setup.exe  실행기 (runtime\pythonw.exe로 앱을 실행)
runtime\      Windows용 Python 3.13 (embeddable) + PySide6
app\          PC Setup Manager 코드, 기본 설정(configs), 템플릿(templates)

[라이선스]
PC Setup Manager: MIT (LICENSE)
함께 들어 있는 Qt for Python(PySide6, LGPL-3.0)과 Python(PSF)의 고지와 라이선스 전문: THIRD_PARTY_NOTICES.md, licenses\


[업데이트]
새 버전이 나오면 앱 아래에 '새 버전 … 업데이트' 버튼이 뜹니다. 누르면 앱 코드만 받아 바꾸고 다시 시작합니다.
(더보기 > 업데이트 확인…) 이전 버전은 backup 폴더에 남습니다.
