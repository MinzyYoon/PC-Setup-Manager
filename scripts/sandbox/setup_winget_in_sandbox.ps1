<#
  Windows Sandbox 안에서만 실행: winget(WinGet 패키지 관리자)을 준비합니다.
  Microsoft 문서의 방법(Microsoft.WinGet.Client 모듈의 Repair-WinGetPackageManager)을 사용합니다.
#>
$ErrorActionPreference = "Stop"
if ($env:USERNAME -ne "WDAGUtilityAccount") {
    Write-Host "이 스크립트는 Windows Sandbox 안에서만 실행합니다." -ForegroundColor Red
    exit 1
}
Install-PackageProvider -Name NuGet -Force | Out-Null
Install-Module -Name Microsoft.WinGet.Client -Force -Repository PSGallery | Out-Null
Repair-WinGetPackageManager -AllUsers
winget --version
