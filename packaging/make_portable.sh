#!/usr/bin/env bash
# 휴대용 폴더 버전 만들기 (Linux 개발 환경용). Python 없는 Windows PC에서 실행되는 폴더를 만든다.
# 필요: curl, unzip, pip, x86_64-w64-mingw32-gcc, www.python.org 접속
# 사용: packaging/make_portable.sh <출력 폴더> [Python 버전, 기본 3.13.17]
set -euo pipefail
OUT=${1:?출력 폴더}; PYV=${2:-3.13.17}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/pc_setup_manager/__init__.py")
WORK=$(mktemp -d); P="$OUT/PC_Setup_Portable"
[ -e "$P" ] && { echo "이미 있음: $P (덮어쓰지 않음)"; exit 1; }
curl -sfo "$WORK/py.zip" "https://www.python.org/ftp/python/$PYV/python-$PYV-embed-amd64.zip"
mkdir -p "$P/runtime/Lib" "$P/app"
unzip -q "$WORK/py.zip" -d "$P/runtime"
printf 'python313.zip\r\n.\r\nLib\\site-packages\r\n..\\app\\src\r\n' > "$P/runtime/python313._pth"
pip install -q --target "$P/runtime/Lib/site-packages" --platform win_amd64 --only-binary=:all: \
    --python-version 3.13 --implementation cp "PySide6-Essentials==6.12.1"
S="$P/runtime/Lib/site-packages"
rm -rf "$S/bin" "$S"/PySide6/*.exe "$S/PySide6/qml" "$S/PySide6/metatypes" "$S/PySide6/include" \
       "$S/PySide6/typesystems" "$S/PySide6/glue"
find "$S/PySide6/translations" -type f ! -name '*_ko.qm' -delete
cp -a "$ROOT/src" "$ROOT/configs" "$ROOT/templates" "$ROOT/licenses" "$ROOT/LICENSE" "$ROOT/THIRD_PARTY_NOTICES.md" "$P/app/"
cp -a "$ROOT/LICENSE" "$ROOT/THIRD_PARTY_NOTICES.md" "$ROOT/licenses" "$P/"
find "$P/app" -name __pycache__ -prune -exec rm -rf {} +
x86_64-w64-mingw32-gcc -O2 -s -municode -mwindows "$ROOT/packaging/portable_launcher.c" -o "$P/PC_Setup.exe"
cp "$ROOT/packaging/README_PORTABLE.txt" "$P/README.txt"
echo "$VER" > "$P/VERSION.txt"
rm -rf "$WORK"
echo "완료: $P (v$VER)"
