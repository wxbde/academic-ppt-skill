#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" extract_paper.py — 从论文/研究材料抽取主线与证据定位。

抽取内容：研究问题、方法、结果、限制，以及图/表题注与编号。
每一条都带 locator（页码 + 块号 + 原文片段）与 confidence，便于逐页复核。
不做事实改写：原文句子原样保留在 quote 字段，摘要性文字放在 text 字段。

用法：
  python extract_paper.py --paper <pdf|docx|txt|md> --out <paper_profile.json>
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    get_pymupdf,
    numbered_id,
    optional_import,
    read_json,
    sha256_file,
    split_sentences,
    truncate,
    write_json,
)

SECTION_PATTERNS = [
    ("abstract", r"^\s*(?:abstract|摘要)\b", re.I),
    ("introduction", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:introduction|引言|绪论|研究背景)\b", re.I),
    ("related_work", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:related work|相关工作|文献综述)\b", re.I),
    ("methods", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:methods?|methodology|实验方法|研究方法|方法|数据与方[法]|materials? and methods?)\b", re.I),
    ("results", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:results?|实验结果|结果与分析|研究结果|结果)\b", re.I),
    ("discussion", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:discussion|讨论|分析与讨论)\b", re.I),
    ("limitations", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:limitations?|局限性|不足与展望|局限)\b", re.I),
    ("conclusion", r"^\s*(?:\d+(?:\.\d+)*[\s.、]*)?(?:conclusions?|结论|总结与展望|结语)\b", re.I),
    ("references", r"^\s*(?:references?|参考文献)\b", re.I),
]

QUESTION_HINTS = [
    "?", "？", "研究问题", "本文研究", "本文提出", "本文探讨", "aim to", "we propose",
    "we investigate", "research question", "how to", "whether", "explore", "旨在", "针对",
]
METHOD_HINTS = [
    "方法", "算法", "数据集", "实验", "模型", "框架", "流程", "采样", "指标", "method",
    "algorithm", "dataset", "model", "framework", "we use", "we adopt", "pipeline", "protocol",
]
RESULT_HINTS = [
    "%", "提升", "下降", "显著提高", "准确", "p <", "p<", "confidence", "significant",
    "achieve", "achieved", "improved", "outperform", "results show", "达到", "相比", "分别",
]
LIMIT_HINTS = [
    "局限", "不足", "未来工作", "future work", "limitation", "however", "cannot", "remains",
    "尚未", "仍待", "受限于", "有待", "not applicable",
]


def _make_locator(page: int, block: int, quote: str) -> Dict[str, Any]:
    return {
        "page": page,
        "block": block,
        "quote": truncate(quote, 160),
    }


def _extract_pdf(path: Path) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    warnings: List[str] = []
    fitz, fitz_err = get_pymupdf()
    if fitz is not None:
        try:
            doc = fitz.open(str(path))
            pages = []
            for i, page in enumerate(doc):
                blocks = []
                try:
                    raw = page.get_text("blocks")
                    for bi, b in enumerate(raw):
                        text = b[4] if len(b) > 4 else ""
                        if text and text.strip():
                            blocks.append({"index": bi, "text": text.strip()})
                except Exception as exc:  # noqa: BLE001
                    warnings.append("page %d block extraction failed: %s" % (i + 1, exc))
                    blocks = [{"index": 0, "text": page.get_text()}]
                pages.append({"page": i + 1, "blocks": blocks, "text": "\n".join(b["text"] for b in blocks)})
            doc.close()
            return pages, "pymupdf", warnings
        except Exception as exc:  # noqa: BLE001
            warnings.append("pymupdf failed: %s" % exc)

    pdfplumber, plumber_err = optional_import("pdfplumber")
    if pdfplumber is not None:
        try:
            pages = []
            with pdfplumber.open(str(path)) as pdf:
                for i, page in enumerate(pdf.pages):
                    text = page.extract_text() or ""
                    pages.append(
                        {
                            "page": i + 1,
                            "blocks": [{"index": 0, "text": text}] if text.strip() else [],
                            "text": text,
                        }
                    )
            return pages, "pdfplumber", warnings
        except Exception as exc:  # noqa: BLE001
            warnings.append("pdfplumber failed: %s" % exc)

    pypdf, pypdf_err = optional_import("pypdf")
    if pypdf is not None:
        try:
            reader = pypdf.PdfReader(str(path))
            pages = []
            for i, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                pages.append(
                    {
                        "page": i + 1,
                        "blocks": [{"index": 0, "text": text}] if text.strip() else [],
                        "text": text,
                    }
                )
            if any(p["text"].strip() for p in pages):
                return pages, "pypdf", warnings
        except Exception as exc:  # noqa: BLE001
            warnings.append("pypdf failed: %s" % exc)

    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            pages = []
            for i, chunk in enumerate(proc.stdout.split("\f")):
                if not chunk.strip():
                    continue
                pages.append(
                    {
                        "page": i + 1,
                        "blocks": [{"index": 0, "text": chunk.strip()}],
                        "text": chunk,
                    }
                )
            return pages, "pdftotext", warnings
    except Exception as exc:  # noqa: BLE001
        warnings.append("pdftotext failed: %s" % exc)

    raise RuntimeError(
        "无法抽取 PDF 文本。可安装以下任一后端后重试："
        "python -m pip install pymupdf pdfplumber pypdf；或安装 poppler 的 pdftotext。"
        " 细节：%s | %s | %s" % (fitz_err, plumber_err, pypdf_err)
    )


def _extract_docx(path: Path) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    docx, err = optional_import("docx")
    if docx is None:
        raise RuntimeError("无法读取 DOCX，请执行 python -m pip install python-docx。原始错误：%s" % err)
    doc = docx.Document(str(path))
    blocks = []
    for i, para in enumerate(doc.paragraphs):
        if para.text.strip():
            blocks.append({"index": i, "text": para.text.strip()})
    for ti, table in enumerate(doc.tables):
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows if any(c.text.strip() for c in row.cells)]
        if rows:
            blocks.append({"index": 1000 + ti, "text": "\n".join(rows)})
    pages = [{"page": 1, "blocks": blocks, "text": "\n".join(b["text"] for b in blocks)}]
    return pages, "python-docx", []


def _extract_plain(path: Path) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = [{"index": i, "text": b.strip()} for i, b in enumerate(re.split(r"\n\s*\n", text)) if b.strip()]
    pages = [{"page": 1, "blocks": blocks, "text": text}]
    return pages, "plain-text", []


def extract_pages(path: Path) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix in (".docx", ".doc"):
        return _extract_docx(path)
    return _extract_plain(path)


def _match_section_header(line: str) -> Optional[str]:
    stripped = line.strip()
    if len(stripped) > 90:
        return None
    for key, pattern, flags in SECTION_PATTERNS:
        if re.search(pattern, stripped, flags):
            return key
    return None


def detect_sections(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按页/块/行顺序识别章节，保留每个段落的页码与块号。

    章节标题可能位于 PDF 抽取出的大块文本中间（尤其 pypdf/pdftotext 单块），
    因此逐行扫描，而不是只看块的第一行。
    """
    sections: List[Dict[str, Any]] = []

    def new_section(kind: str, header: str, page_no: int) -> Dict[str, Any]:
        sec = {
            "type": kind,
            "header": header[:120],
            "start_page": page_no,
            "paragraphs": [],
        }
        sections.append(sec)
        return sec

    current: Optional[Dict[str, Any]] = None
    for page in pages:
        for block in page.get("blocks", []):
            lines = [ln for ln in block.get("text", "").splitlines() if ln.strip()]
            if not lines:
                continue
            pending: List[str] = []
            for line in lines:
                header = _match_section_header(line)
                if header:
                    if pending and current is not None:
                        joined = " ".join(pending).strip()
                        current["paragraphs"].append(
                            {"text": joined, "locator": _make_locator(page["page"], block["index"], joined)}
                        )
                        pending = []
                    current = new_section(header, line, page["page"])
                    continue
                if current is None:
                    current = new_section("front_matter", "(标题/作者/未分类开头)", page["page"])
                pending.append(line.strip())
            if pending and current is not None:
                joined = " ".join(pending).strip()
                current["paragraphs"].append(
                    {"text": joined, "locator": _make_locator(page["page"], block["index"], joined)}
                )
    return sections


def _sentences_of(sections: List[Dict[str, Any]], types: List[str]) -> List[Dict[str, Any]]:
    out = []
    for sec in sections:
        if sec["type"] not in types:
            continue
        for para in sec["paragraphs"]:
            for sent in split_sentences(para["text"]):
                if len(sent) < 12:
                    continue
                out.append({"text": sent, "locator": para["locator"], "section": sec["type"]})
    return out


def _score_sentence(text: str, hints: List[str]) -> int:
    low = text.lower()
    return sum(1 for h in hints if h.lower() in low)


def _pick(items: List[Dict[str, Any]], hints: List[str], limit: int, confidence_base: str) -> List[Dict[str, Any]]:
    ranked = []
    for item in items:
        score = _score_sentence(item["text"], hints)
        if score > 0:
            ranked.append((score, item))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["locator"]["page"], pair[1]["locator"]["block"]))
    out = []
    for score, item in ranked[:limit]:
        confidence = "high" if score >= 2 else confidence_base
        out.append(
            {
                "text": item["text"],
                "locator": item["locator"],
                "section": item["section"],
                "confidence": confidence,
                "hint_hits": score,
            }
        )
    return out


def _extract_captions(pages: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    figures: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    pattern = re.compile(
        r"^\s*(?:图|表|figure|fig\.?|table)\s*([0-9]+(?:[.-][0-9]+)?)\s*[:：.、\-—]?\s*(.{4,240})$",
        re.I,
    )
    for page in pages:
        for block in page.get("blocks", []):
            for line in block.get("text", "").splitlines():
                m = pattern.match(line.strip())
                if not m:
                    continue
                kind = "table" if re.match(r"表|table", line.strip(), re.I) else "figure"
                cid = numbered_id(line) or ("表" if kind == "table" else "图") + m.group(1)
                entry = {
                    "id": cid,
                    "caption": line.strip()[:300],
                    "locator": _make_locator(page["page"], block["index"], line),
                }
                (tables if kind == "table" else figures).append(entry)
    # 去重（同一编号可能跨块重复）
    for collection in (figures, tables):
        seen = set()
        unique = []
        for item in collection:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            unique.append(item)
        collection[:] = unique
    return figures, tables


def extract(paper_path: str) -> Dict[str, Any]:
    path = Path(paper_path).resolve()
    if not path.exists():
        raise FileNotFoundError("论文材料不存在：%s" % path)
    pages, backend, warnings = extract_pages(path)
    sections = detect_sections(pages)
    figures, tables = _extract_captions(pages)

    intro = _sentences_of(sections, ["front_matter", "abstract", "introduction"])
    methods = _sentences_of(sections, ["methods"])
    results = _sentences_of(sections, ["results"])
    limits = _sentences_of(sections, ["limitations", "discussion", "conclusion"])

    research_question = _pick(intro, QUESTION_HINTS, 3, "medium")
    method_items = _pick(methods or intro, METHOD_HINTS, 5, "medium")
    result_items = _pick(results, RESULT_HINTS, 6, "medium")
    limit_items = _pick(limits, LIMIT_HINTS, 4, "low")

    uncertainties: List[str] = []
    if not research_question:
        uncertainties.append("未从引言中识别到明确研究问题句；请人工确认后用 --overrides 补充。")
    if not methods:
        uncertainties.append("未识别到独立方法章节；方法条目从引言/摘要中抽取，置信度较低。")
    if not results:
        uncertainties.append("未识别到独立结果章节；结果条目可能为空。")
    if not limit_items:
        uncertainties.append("未识别到显式限制章节；限制页采用保守表述并标注不确定性。")

    title = ""
    for page in pages[:1]:
        for block in page.get("blocks", [])[:3]:
            for line in block.get("text", "").splitlines():
                if line.strip() and len(line.strip()) > 8:
                    title = line.strip()[:200]
                    break
            if title:
                break
        if title:
            break

    return {
        "paper": {
            "path": str(path),
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "extract_backend": backend,
            "warnings": warnings,
        },
        "page_count": len(pages),
        "title_guess": title,
        "sections": [
            {
                "type": sec["type"],
                "header": sec["header"],
                "start_page": sec["start_page"],
                "paragraph_count": len(sec["paragraphs"]),
            }
            for sec in sections
        ],
        "mainline": {
            "research_question": research_question,
            "methods": method_items,
            "results": result_items,
            "limitations": limit_items,
        },
        "figures": figures,
        "tables": tables,
        "uncertainties": uncertainties,
        "notes": [
            "text 与 quote 均为原文句子，未做改写；汇报页的凝练表述在 plan_deck.py 中生成并记录来源。",
            "confidence 为启发式打分结果，仅表示证据强度，不代表事实正确性。",
        ],
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="抽取论文主线与证据定位")
    ap.add_argument("--paper", required=True, help="论文材料路径（pdf/docx/txt/md）")
    ap.add_argument("--out", required=True, help="输出 paper_profile.json 路径")
    ap.add_argument("--overrides", help="可选：人工补充 JSON，字段覆盖 mainline 中的条目")
    args = ap.parse_args(argv)

    profile = extract(args.paper)
    if args.overrides:
        overrides = read_json(args.overrides, {})
        for key, value in overrides.items():
            if key in profile["mainline"]:
                profile["mainline"][key] = value
                profile.setdefault("overrides_applied", []).append(key)
    write_json(args.out, profile)
    print(
        "[extract_paper] backend=%s pages=%d figures=%d tables=%d out=%s"
        % (
            profile["paper"]["extract_backend"],
            profile["page_count"],
            len(profile["figures"]),
            len(profile["tables"]),
            args.out,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
