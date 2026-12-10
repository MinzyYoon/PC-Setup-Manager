# Windows Sandbox에서 설치 테스트

실제 PC를 건드리지 않고 설치를 시험하는 방법입니다. Windows 11 Pro/Enterprise에서 "Windows 샌드박스" 기능이 켜져 있어야 합니다.

1. `PCSetupTest.wsb`의 `HostFolder`를 저장소 경로로 바꾸고 더블클릭해 샌드박스를 엽니다. 저장소는 읽기 전용으로 연결됩니다.
2. 샌드박스 안 PowerShell(관리자)에서 winget을 준비합니다.
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\PCSM\scripts\sandbox\setup_winget_in_sandbox.ps1
   ```
3. 패키지 조회(설치 없음):
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\PCSM\scripts\verify_packages.ps1 -OutDir C:\Users\WDAGUtilityAccount\Desktop
   ```
4. 실제 설치 테스트(확인 문구 입력 필요):
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\PCSM\scripts\test_install.ps1 -Ids voidtools.Everything,7zip.7zip -OutDir C:\Users\WDAGUtilityAccount\Desktop
   ```
5. 결과 CSV를 복사해 두고 샌드박스를 닫으면 설치한 내용은 모두 사라집니다.
