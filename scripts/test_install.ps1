<#
.SYNOPSIS
  실제 설치 테스트. 지정한 winget 패키지를 무인(--silent) 설치하고 종료 코드를 기록합니다.
.DESCRIPTION
  실제로 프로그램을 설치하므로 실행 전 확인 문구를 입력해야 합니다.
  Windows Sandbox 안에서 실행하는 것을 권장합니다 (scripts\sandbox\README.md).
  보안 우회 옵션(--force, --ignore-security-hash)은 사용하지 않습니다.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\test_install.ps1 -Ids voidtools.Everything,7zip.7zip
#>
param(
    [Parameter(Mandatory = $true)][string[]]$Ids,
    [string]$OutDir = ""
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $OutDir) { $OutDir = Join-Path $env:APPDATA "PCSetupManager\Logs" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$inSandbox = ($env:USERNAME -eq "WDAGUtilityAccount")

Write-Host "다음 프로그램을 실제로 설치합니다:" -ForegroundColor Yellow
$Ids | ForEach-Object { Write-Host "  - $_" }
if (-not $inSandbox) {
    Write-Host "주의: Windows Sandbox가 아닌 실제 PC입니다. 이 PC에 프로그램이 설치됩니다." -ForegroundColor Red
}
$answer = Read-Host "계속하려면 '설치'를 입력하세요"
if ($answer -ne "설치") { Write-Host "취소했습니다. 아무것도 설치하지 않았습니다."; exit 0 }

$rows = @()
foreach ($id in $Ids) {
    Write-Host "설치: $id"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    winget install --id $id --exact --source winget --silent --no-upgrade --accept-package-agreements `
        --accept-source-agreements --disable-interactivity
    $code = $LASTEXITCODE
    $sw.Stop()
    $hex = "0x{0:X8}" -f $code
    Write-Host "  종료 코드 $hex ($([int]$sw.Elapsed.TotalSeconds)초)"
    $rows += [pscustomobject]@{ winget_id = $id; exit_code = $hex; seconds = [int]$sw.Elapsed.TotalSeconds;
        sandbox = $inSandbox }
}
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$csv = Join-Path $OutDir "test_install_$stamp.csv"
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 $csv
Write-Host "결과: $csv"
Write-Host "종료 코드 의미: winget error <코드> 로 확인할 수 있습니다."
