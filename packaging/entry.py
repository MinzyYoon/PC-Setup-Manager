"""PyInstaller 진입점 (패키지 상대 import를 쓰기 위해 별도 파일로 둔다)."""
import sys

from pc_setup_manager.main import main

if __name__ == "__main__":
    sys.exit(main())
