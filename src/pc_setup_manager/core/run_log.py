"""실행 로그: 사람이 읽는 .log + 기계용 .jsonl. 항상 새 파일로 기록한다."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from . import paths
from .actions import STATUS_LABEL, PlanItem


class RunLogger:
    def __init__(self, kind: str, log_dir: Path | None = None):
        self.dir = log_dir or paths.app_log_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{stamp}_{kind}"
        n = 0
        while (self.dir / f"{base}.log").exists():  # 같은 초에 두 번 실행해도 덮어쓰지 않음
            n += 1
            base = f"{stamp}_{kind}_{n}"
        self.text_path = self.dir / f"{base}.log"
        self.json_path = self.dir / f"{base}.jsonl"
        self.lines: list[str] = []

    def _write(self, line: str, record: dict) -> None:
        self.lines.append(line)
        with open(self.text_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        with open(self.json_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def info(self, msg: str, **extra) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        self._write(f"[{now}] {msg}", {"time": now, "level": "INFO", "message": msg, **extra})

    def action(self, item: PlanItem) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        r = item.result
        status = r.status.value if r else "NONE"
        label = STATUS_LABEL.get(r.status, status) if r else ""
        msg = f"{label:<10} {item.action.describe()}" + (f" - {r.message}" if r and r.message else "")
        self._write(f"[{now}] {msg}", {"time": now, "level": "ACTION", "id": item.action.id,
                                        "status": status, "message": r.message if r else ""})

    def copy_to(self, target_dir: Path) -> Path | None:
        """연도 폴더의 Logs로 사본 저장 (새 파일만)."""
        if not target_dir.is_dir():
            return None
        dst = target_dir / self.text_path.name
        if dst.exists():
            return None
        shutil.copyfile(self.text_path, dst)
        jdst = target_dir / self.json_path.name
        if not jdst.exists():
            shutil.copyfile(self.json_path, jdst)
        return dst
