#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" consistency_check.py — 对生成的 PPTX 做批量一致性与继承关系自检。

检查项（逐页）：
1. 页数与计划一致；
2. slideLayout 关系存在且与构建记录一致；
3. 占位符元素存在且数量与构建记录一致；
4. 标题文本存在；
5. 主张文本可在页内文本中找到；
6. 图号在计划与图表清单中一一对应；
7. 适配后的图表文件哈希出现在 PPTX 媒体中（证明图片未丢失/未被重编码）；
8. 所有形状在页面范围内；
9. 正文/标题字号不低于规则下限；
10. 备注非空；
11. 页码文本与页序一致。

用法：
  python consistency_check.py --pptx <deck.pptx> --deck-plan <json> \
      --chart-manifest <json> --inheritance <json> --out <self_check.json> \
      [--rules config/layout_rules.json]
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import emu_to_in, read_json, require_pptx, write_json  # noqa: E402

pptx = require_pptx()
from pptx import Presentation  # noqa: E402


def _all_text(slide) -> str:
    parts = []
    for shape in slide.shapes:
        try:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
        except Exception:  # noqa: BLE001
            pass
        try:
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        parts.append(cell.text)
        except Exception:  # noqa: BLE001
            pass
    return "\n".join(parts)


def _media_hashes(pptx_path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    with zipfile.ZipFile(pptx_path) as zf:
        for name in zf.namelist():
            if name.startswith("ppt/media/"):
                out[name] = hashlib.sha256(zf.read(name)).hexdigest()
    return out


def check(
    pptx_path: Path,
    plan: Dict[str, Any],
    manifest: Dict[str, Any],
    inheritance: Dict[str, Any],
    rules: Dict[str, Any],
) -> Dict[str, Any]:
    prs = Presentation(str(pptx_path))
    pages = plan.get("pages", [])
    slide_w = emu_to_in(int(prs.slide_width))
    slide_h = emu_to_in(int(prs.slide_height))
    min_pt = float(rules.get("min_font_pt", 16))
    title_min_pt = float(rules.get("title_min_font_pt", 22))
    records = {int(r["page"]): r for r in inheritance.get("slides", [])}
    media = _media_hashes(pptx_path)
    media_hash_set = set(media.values())
    charts_by_id = {c.get("id"): c for c in manifest.get("charts", [])}
    plan_refs = [r for p in pages for r in p.get("figure_refs", [])]

    checks: List[Dict[str, Any]] = []

    def add(name: str, page: Any, ok: bool, detail: str) -> None:
        checks.append({"name": name, "page": page, "status": "pass" if ok else "fail", "detail": detail})

    add("slide_count", "all", len(prs.slides) == len(pages), "slides=%d plan_pages=%d" % (len(prs.slides), len(pages)))

    expected_ids = set(plan_refs)
    manifest_ids = set(charts_by_id)
    add(
        "figure_numbering",
        "all",
        expected_ids == manifest_ids,
        "plan=%s manifest=%s" % (sorted(expected_ids), sorted(manifest_ids)),
    )

    for idx, slide in enumerate(prs.slides):
        page_no = idx + 1
        page = pages[idx] if idx < len(pages) else {}
        rec = records.get(page_no, {})
        text = _all_text(slide)

        rels = [r for r in slide.part.rels.values() if "slideLayout" in str(r.reltype)]
        add(
            "slide_layout_relation",
            page_no,
            len(rels) > 0,
            "rels=%s" % [str(r.target_part.partname) for r in rels],
        )
        if rec:
            add(
                "layout_matches_record",
                page_no,
                str(rels[0].target_part.partname) == rec.get("layout_part") if rels else False,
                "recorded=%s" % rec.get("layout_part"),
            )
            ph_count = len(slide._element.xpath(".//p:ph"))
            add(
                "placeholder_inheritance",
                page_no,
                ph_count > 0 and ph_count == int(rec.get("placeholder_count", 0)),
                "xml_ph=%d recorded=%d" % (ph_count, rec.get("placeholder_count", 0)),
            )

        title = str(page.get("title", ""))
        add("title_present", page_no, bool(title) and title[:12] in text, "title=%s" % title[:40])

        claim_text = str(page.get("claim", {}).get("text", ""))
        probe = claim_text[:14]
        add("claim_present", page_no, bool(probe) and probe in text, "probe=%s" % probe)

        for fid in page.get("figure_refs", []):
            chart = charts_by_id.get(fid, {})
            expected_hash = chart.get("sha256")
            add(
                "chart_embedded_%s" % fid,
                page_no,
                bool(expected_hash) and expected_hash in media_hash_set,
                "hash=%s" % str(expected_hash)[:12],
            )

        off_page = []
        for shape in slide.shapes:
            try:
                left = emu_to_in(int(shape.left))
                top = emu_to_in(int(shape.top))
                w = emu_to_in(int(shape.width))
                h = emu_to_in(int(shape.height))
            except Exception:  # noqa: BLE001
                continue
            if left < -0.02 or top < -0.02 or left + w > slide_w + 0.02 or top + h > slide_h + 0.02:
                off_page.append("%s(%.2f,%.2f,%.2f,%.2f)" % (getattr(shape, "name", "?"), left, top, w, h))
        add("shapes_within_page", page_no, not off_page, "; ".join(off_page[:3]) or "all within page")

        small_fonts = []
        footer_text = str(rules.get("footer", {}).get("text", ""))
        for shape in slide.shapes:
            try:
                if not shape.has_text_frame:
                    continue
            except Exception:  # noqa: BLE001
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    if run.font.size is None or not run.text.strip():
                        continue
                    run_text = run.text.strip()
                    # 页脚与页码由规则显式设为 10pt，不纳入正文/标题字号下限检查
                    if run_text == footer_text or re.fullmatch(r"\d+\s*/\s*\d+", run_text):
                        continue
                    size = run.font.size.pt
                    if size < min_pt and size < title_min_pt:
                        small_fonts.append("%s:%.1f" % (run_text[:12], size))
        add("font_size_floor", page_no, not small_fonts, "; ".join(small_fonts[:3]) or ">= %.1fpt" % min_pt)

        try:
            notes = slide.notes_slide.notes_text_frame.text or ""
        except Exception:  # noqa: BLE001
            notes = ""
        add("notes_present", page_no, len(notes.strip()) > 10, "chars=%d" % len(notes.strip()))

        display = page.get("display", {})
        if display.get("show_page_number", True):
            expected_pn = "%d / %d" % (page_no, len(pages))
            add("page_number", page_no, expected_pn in text, "expected=%s" % expected_pn)
        else:
            checks.append({"name": "page_number", "page": page_no, "status": "pass", "detail": "该页型按规则不显示页码"})

    failures = [c for c in checks if c["status"] == "fail"]
    return {
        "pptx": str(pptx_path),
        "total_checks": len(checks),
        "passed": len(checks) - len(failures),
        "failed": len(failures),
        "overall": "pass" if not failures else "fail",
        "checks": checks,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PPTX 批量一致性自检")
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--deck-plan", required=True)
    ap.add_argument("--chart-manifest", required=True)
    ap.add_argument("--inheritance", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rules", default="config/layout_rules.json")
    args = ap.parse_args(argv)

    result = check(
        Path(args.pptx),
        read_json(args.deck_plan),
        read_json(args.chart_manifest),
        read_json(args.inheritance),
        read_json(args.rules),
    )
    write_json(args.out, result)
    print("[consistency_check] %s passed=%d/%d out=%s" % (result["overall"], result["passed"], result["total_checks"], args.out))
    return 0 if result["overall"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
