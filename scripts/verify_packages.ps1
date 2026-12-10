<#
.SYNOPSIS
  프로그램 목록의 winget 패키지를 "조회만" 합니다. 아무것도 설치하지 않습니다.
.DESCRIPTION
  winget show --id <ID> --exact --source winget 으로 각 ID(버전별 ID 포함)를 확인하고
  결과를 CSV와 Markdown으로 저장합니다.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\verify_packages.ps1
#>
param(
    [string]$Catalog = "",
    [string]$OutDir = ""
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$root = Split-Path -Parent $PSScriptRoot
if (-not $Catalog) {
    $user = Join-Path $env:APPDATA "PCSetupManager\programs.json"
    $Catalog = if (Test-Path $user) { $user } else { Join-Path $root "configs\defaults\programs.json" }
}
if (-not $OutDir) { $OutDir = Join-Path $env:APPDATA "PCSetupManager\Logs" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "winget을 찾을 수 없습니다. Microsoft Store의 '앱 설치 관리자'를 확인하세요." -ForegroundColor Red
    exit 1
}
Write-Host "winget $(winget --version)"
Write-Host "목록: $Catalog"
$data = Get-Content -Raw -Encoding UTF8 $Catalog | ConvertFrom-Json

$rows = @()
foreach ($p in $data.programs) {
    if ($p.installer.method -ne "winget") { continue }
    $ids = @()
    if ($p.installer.winget_id) { $ids += $p.installer.winget_id }
    if ($p.versions) { foreach ($o in $p.versions.options) { if ($o.winget_id) { $ids += $o.winget_id } } }
    foreach ($id in ($ids | Select-Object -Unique)) {
        Write-Host -NoNewline ("조회: {0,-45}" -f $id)
        $out = winget show --id $id --exact --source winget --accept-source-agreements --disable-interactivity 2>&1 | Out-String
        $code = $LASTEXITCODE
        $type = if ($out -match "(?im)^\s*(Installer Type|설치 관리자 유형)\s*:\s*(.+)$") { $Matches[2].Trim() } else { "" }
        $ver = if ($out -match "(?im)^\s*(Version|버전)\s*:\s*(.+)$") { $Matches[2].Trim() } else { "" }
        $ok = ($code -eq 0)
        Write-Host ($(if ($ok) { " OK  $ver $type" } else { " 실패 (0x{0:X8})" -f $code }))
        $rows += [pscustomobject]@{ key = $p.key; name = $p.name; winget_id = $id; ok = $ok;
            exit_code = ("0x{0:X8}" -f $code); version = $ver; installer_type = $type }
    }
}
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$csv = Join-Path $OutDir "verify_packages_$stamp.csv"
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 $csv
$md = Join-Path $OutDir "verify_packages_$stamp.md"
$lines = @("# winget 패키지 조회 결과 ($stamp)", "", "| 프로그램 | winget ID | 결과 | 버전 | 설치 유형 |", "|---|---|---|---|---|")
foreach ($r in $rows) { $lines += "| $($r.name) | $($r.winget_id) | $(if ($r.ok) {'OK'} else {'실패 ' + $r.exit_code}) | $($r.version) | $($r.installer_type) |" }
$lines | Set-Content -Encoding UTF8 $md
$fail = ($rows | Where-Object { -not $_.ok }).Count
Write-Host ""
Write-Host "완료: $($rows.Count)개 중 실패 $fail개"
Write-Host "결과: $md"
