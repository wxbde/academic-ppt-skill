#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" academic-ppt-skill 公共工具：依赖检测、文件哈希、JSON 读写、单位换算、日志。

所有脚本共享本模块，保证版本记录、路径处理和错误格式一致。
本文件为纯文本源码，随提交包交付。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

EMU_PER_INCH = 914400
PT_PER_INCH = 72.0


# ---------------------------------------------------------------------------
# 依赖检测
# ---------------------------------------------------------------------------
def require_pptx():
    """导入 python-pptx，缺失时给出可操作的安装提示。"""
    try:
        import pptx  # noqa: F401
        from pptx import Presentation  # noqa: F401
        return pptx
    except ImportError as exc:
        raise SystemExit(
            "缺少依赖 python-pptx。请先执行：\n"
            "  python -m pip install python-pptx Pillow\n"
            "然后重新运行本脚本。原始错误：%s" % exc
        )


def optional_import(module_name: str):
    """尝试导入可选依赖，返回 (module_or_None, error_message)。"""
    try:
        return __import__(module_name), None
    except Exception as exc:  # noqa: BLE001 - 可选依赖失败需降级
        return None, "%s: %s" % (module_name, exc)


def get_pymupdf():
    """兼容 PyMuPDF 新旧模块名（fitz / pymupdf），返回 (module_or_None, error_message)。"""
    for name in ("fitz", "pymupdf"):
        module, error = optional_import(name)
        if module is not None:
            return module, None
    return None, error


# ---------------------------------------------------------------------------
# 文件与哈希
# ---------------------------------------------------------------------------
def sha256_file(path: str | Path) -> str:
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        if default is not None:
            return default
        raise FileNotFoundError("找不到 JSON 文件：%s" % p)
    with p.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str | Path, data: Any) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return p


def write_text(path: str | Path, text: str) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return p


def utc_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 单位换算
# ---------------------------------------------------------------------------
def emu_to_in(value: int) -> float:
    return round(float(value) / EMU_PER_INCH, 4)


def in_to_emu(value: float) -> int:
    return int(round(float(value) * EMU_PER_INCH))


def pt_to_emu(value: float) -> int:
    return int(round(float(value) * EMU_PER_INCH / PT_PER_INCH))


# ---------------------------------------------------------------------------
# 日志
# ---------------------------------------------------------------------------
class RunLogger:
    """同时写入控制台与 run.log，记录阶段耗时与状态。"""

    def __init__(self, log_path: str | Path):
        self.path = Path(log_path)
        ensure_dir(self.path.parent)
        self._lines: List[str] = []
        self._stage_start: Optional[float] = None
        self.info("run logger initialized: %s" % self.path)

    def _emit(self, level: str, message: str) -> None:
        line = "[%s] %-5s %s" % (utc_now(), level, message)
        self._lines.append(line)
        try:
            print(line, flush=True)
        except UnicodeEncodeError:
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line + "\n")

    def info(self, message: str) -> None:
        self._emit("INFO", message)

    def warn(self, message: str) -> None:
        self._emit("WARN", message)

    def error(self, message: str) -> None:
        self._emit("ERROR", message)

    def stage(self, name: str) -> None:
        if self._stage_start is not None:
            self.info("stage done in %.2fs" % (time.time() - self._stage_start))
        self.info("=== stage: %s ===" % name)
        self._stage_start = time.time()

    def finish(self) -> None:
        if self._stage_start is not None:
            self.info("stage done in %.2fs" % (time.time() - self._stage_start))
            self._stage_start = None


# ---------------------------------------------------------------------------
# 文本处理
# ---------------------------------------------------------------------------
def slugify(text: str, max_len: int = 40) -> str:
    """把任意文本转成安全文件名片段。"""
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "_", str(text)).strip("_")
    return (s[:max_len] or "item")


def truncate(text: str, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def split_sentences(text: str) -> List[str]:
    """按中英文句末标点切句，保留标点。"""
    parts = re.split(r"(?<=[。！？；.!?;])\s+", re.sub(r"\s+", " ", text).strip())
    return [p.strip() for p in parts if p.strip()]


def numbered_id(text: str) -> Optional[str]:
    """从图/表题注中抽取规范编号，如 图3 / Figure 2 / Table 1。"""
    m = re.search(r"(?:图|Figure|Fig\.?|表|Table)\s*([0-9]+(?:[.-][0-9]+)?)", str(text), re.I)
    if not m:
        return None
    prefix = "表" if re.match(r"表|Table", m.group(0), re.I) else "图"
    return "%s%s" % (prefix, m.group(1))
