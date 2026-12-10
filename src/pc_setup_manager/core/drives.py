"""실제 존재하는 드라이브 감지 (Windows). 읽기 전용."""
from __future__ import annotations

import os
import shutil
import string
from dataclasses import dataclass

DRIVE_TYPES = {2: "이동식", 3: "로컬 디스크", 4: "네트워크", 5: "CD/DVD", 6: "RAM 디스크"}


@dataclass
class DriveInfo:
    root: str        # "D:\\"
    label: str
    kind: str
    total: int
    free: int
    is_system: bool

    @property
    def letter(self) -> str:
        return self.root[:2]

    def display(self) -> str:
        gb = 1024 ** 3
        name = f" {self.label}" if self.label else ""
        sys_mark = " · 시스템" if self.is_system else ""
        return f"{self.letter}{name} ({self.kind}{sys_mark}) 여유 {self.free / gb:,.0f} GB / {self.total / gb:,.0f} GB"


def list_drives() -> list[DriveInfo]:
    if os.name != "nt":
        return []
    import ctypes

    k32 = ctypes.windll.kernel32
    mask = k32.GetLogicalDrives()
    system_drive = os.environ.get("SystemDrive", "C:").upper()
    drives: list[DriveInfo] = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = f"{letter}:\\"
        dtype = k32.GetDriveTypeW(ctypes.c_wchar_p(root))
        if dtype not in (2, 3):  # 로컬 디스크, 이동식만 작업 드라이브 후보
            continue
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue  # 카드 리더처럼 매체가 없는 드라이브
        buf = ctypes.create_unicode_buffer(261)
        k32.GetVolumeInformationW(ctypes.c_wchar_p(root), buf, 261, None, None, None, None, 0)
        drives.append(DriveInfo(root, buf.value, DRIVE_TYPES.get(dtype, "기타"), usage.total, usage.free,
                                root[:2].upper() == system_drive))
    return drives


def suggest_work_drive(drives: list[DriveInfo]) -> DriveInfo | None:
    """시스템 드라이브가 아닌 로컬 디스크 중 여유 공간이 가장 큰 것을 제안."""
    local = [d for d in drives if d.kind == "로컬 디스크"]
    non_sys = [d for d in local if not d.is_system]
    pool = non_sys or local or drives
    return max(pool, key=lambda d: d.free) if pool else None
