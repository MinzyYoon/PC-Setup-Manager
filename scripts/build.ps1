# PC_Setup.exe 빌드 (Python이 있는 Windows PC에서 한 번만 실행). 결과 EXE는 Python 없는 PC에서도 실행됨.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\build.ps1 [-ReleaseDir "D:\2026\00_PC_Setup\Release"]
# 기존 파일은 덮어쓰지 않는다. Release에 같은 이름이 있으면 시간을 붙인 새 이름으로 복사한다.
param([string]$ReleaseDir = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv")) { python -m venv .venv }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -q -r requirements-dev.txt
$env:PYTHONPATH = "$root\src"
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "테스트 실패: 빌드를 중단합니다." }
& $py -m PyInstaller -y --distpath dist --workpath build packaging\PC_Setup.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 실패" }
$exe = Join-Path $root "dist\PC_Setup.exe"
$p = Start-Process -FilePath $exe -ArgumentList "--self-test" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "EXE self-test 실패 ($($p.ExitCode))" }
Write-Host "빌드 완료: $exe"
if ($ReleaseDir) {
    New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
    $ver = (& $py -c "import sys; sys.path.insert(0, 'src'); import pc_setup_manager as m; print(m.__version__)").Trim()
    $dest = Join-Path $ReleaseDir "PC_Setup_v$ver.exe"
    if (Test-Path $dest) { $dest = Join-Path $ReleaseDir ("PC_Setup_v{0}_{1}.exe" -f $ver, (Get-Date -Format "yyyyMMdd_HHmmss")) }
    Copy-Item $exe $dest
    Write-Host "배포 복사: $dest"
}
