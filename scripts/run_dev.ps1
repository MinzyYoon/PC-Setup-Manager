# 개발용 실행: Python 가상환경을 만들고 앱을 실행합니다. 시스템 설정은 바꾸지 않습니다.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -r requirements-dev.txt
$env:PYTHONPATH = "$root\src"
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m pc_setup_manager
