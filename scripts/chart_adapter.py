#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" chart_adapter.py — 图表源文件定位、编号统一与容器等比适配。

策略：
1. 优先从 --figures-dir 按图号匹配图片（支持 图1.png / fig1.png / figure_1.png 等）；
2. 其次从论文 PDF 中按题注所在页抽取位图；
3. 仍缺失时生成带明确标注的占位图，绝不静默丢图；
4. 统一图号，按容器 contain 缩放，记录缩放比、留白与文件哈希。

用法：
  python chart_adapter.py --paper-profile <json> --template-profile <json> \
      --deck-plan <json> --out-dir <run_dir> [--figures-dir <dir>] \
      [--font-config config/font_pairs.json] [--rules config/layout_rules.json]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    ensure_dir,
    get_pymupdf,
    numbered_id,
    optional_import,
    read_json,
    sha256_file,
    slugify,
    write_json,
)
from layout_engine import PIL, Image, ImageDraw, ImageFont, fit_image_contain  # noqa: E402


def _match_local_image(figures_dir: Path, fid: str) -> Optional[Path]:
    if not figures_dir.exists():
        return None
    digits = re.findall(r"\d+", fid)
    if not digits:
        return None
    num = digits[-1]
    patterns = [
        "%s.*" % fid,
        "fig%s.*" % num,
        "fig_%s.*" % num,
        "figure%s.*" % num,
        "figure_%s.*" % num,
        "图%s.*" % num,
    ]
    for pattern in patterns:
        matches = sorted(figures_dir.glob(pattern))
        for m in matches:
            if m.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"):
                return m
    return None


def _extract_from_pdf(pdf_path: Path, page_no: int, out_dir: Path, fid: str) -> Optional[Path]:
    fitz, _ = get_pymupdf()
    if fitz is None:
        return None
    try:
        doc = fitz.open(str(pdf_path))
        if page_no < 1 or page_no > len(doc):
            doc.close()
            return None
        page = doc[page_no - 1]
        images = page.get_images(full=True) or []
        candidates = []
        for img in images:
            xref = img[0]
            try:
                info = doc.extract_image(xref)
            except Exception:  # noqa: BLE001
                continue
            if not info:
                continue
            ext = info.get("ext", "png")
            width = int(info.get("width", 0))
            height = int(info.get("height", 0))
            if width < 320 or height < 200:
                continue
            candidates.append((width * height, xref, info, ext))
        doc.close()
        if not candidates:
            return None
        candidates.sort(key=lambda t: -t[0])
        _, _, info, ext = candidates[0]
        out = out_dir / ("extracted_%s.%s" % (slugify(fid), ext))
        out.write_bytes(info["image"])
        return out
    except Exception:  # noqa: BLE001
        return None


def _placeholder_image(text: str, out_path: Path, font_config: Dict[str, Any]) -> Path:
    if PIL is None:
        out_path.write_bytes(b"")
        return out_path
    canvas = Image.new("RGB", (1200, 720), "#F2F2F2")
    draw = ImageDraw.Draw(canvas)
    font = None
    files = font_config.get("font_files", {}).get("Microsoft YaHei", [])
    for candidate in files:
        if Path(candidate).exists():
            try:
                font = ImageFont.truetype(candidate, 40)
                break
            except Exception:  # noqa: BLE001
                pass
    if font is None:
        font = ImageFont.load_default()
    draw.text((70, 300), "图表源文件缺失（未改写事实）", fill="#900000", font=font)
    draw.text((70, 370), text[:80], fill="#333333", font=font)
    draw.rectangle((10, 10, 1190, 710), outline="#900000", width=4)
    canvas.save(out_path, format="PNG")
    return out_path


def _figure_container(template: Dict[str, Any], rules: Dict[str, Any]) -> Tuple[float, float, str]:
    """从 figure 版式的图片占位符推导容器；无占位符时按安全区比例推导。"""
    layout_key = None
    suggestions = template.get("page_type_suggestions", {})
    fig_suggestion = suggestions.get("figure")
    if fig_suggestion:
        layout_key = fig_suggestion.get("layout_index")
    layouts = template.get("layouts", [])
    if layout_key is not None and 0 <= int(layout_key) < len(layouts):
        layout = layouts[int(layout_key)]
        for ph in layout.get("placeholders", []):
            if ph.get("role") in ("picture", "chart"):
                w, h = ph.get("width_in"), ph.get("height_in")
                if w and h:
                    return float(w), float(h), "picture_placeholder:%s" % ph.get("idx")
    slide_w = float(rules.get("slide_area_in", {}).get("width", 13.333))
    slide_h = float(rules.get("slide_area_in", {}).get("height", 7.5))
    margin = rules.get("safe_margin_in", {})
    usable_w = slide_w - float(margin.get("left", 0.6)) - float(margin.get("right", 0.6))
    max_h = slide_h * float(rules.get("chart", {}).get("max_height_ratio", 0.66))
    return round(usable_w * 0.72, 3), round(max_h, 3), "safe_area_ratio"


def adapt(
    paper: Dict[str, Any],
    template: Dict[str, Any],
    plan: Dict[str, Any],
    out_dir: Path,
    figures_dir: Optional[Path] = None,
    font_config_path: Optional[Path] = None,
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    rules = rules or {}
    font_config = read_json(font_config_path) if font_config_path else {}
    raw_dir = ensure_dir(out_dir / "chart_sources")
    adapted_dir = ensure_dir(out_dir / "charts")
    container_w, container_h, container_source = _figure_container(template, rules)
    pdf_path = Path(paper.get("paper", {}).get("path", ""))

    caption_by_id = {f.get("id"): f for f in paper.get("figures", []) if f.get("id")}
    ref_ids = [r for r in plan.get("figure_refs", []) if r]
    if not ref_ids:
        ref_ids = list(caption_by_id.keys())

    charts: List[Dict[str, Any]] = []
    for idx, fid in enumerate(ref_ids, start=1):
        caption = caption_by_id.get(fid, {})
        page_no = int(caption.get("locator", {}).get("page", 0) or 0)
        source: Optional[Path] = None
        origin = "none"
        if figures_dir:
            source = _match_local_image(figures_dir, fid)
            if source:
                origin = "figures_dir"
        if source is None and pdf_path.suffix.lower() == ".pdf":
            source = _extract_from_pdf(pdf_path, page_no, raw_dir, fid)
            if source:
                origin = "pdf_page_%d" % page_no
        if source is None:
            placeholder = raw_dir / ("placeholder_%s.png" % slugify(fid))
            source = _placeholder_image(caption.get("caption", fid), placeholder, font_config)
            origin = "placeholder_generated"

        target = adapted_dir / ("chart_%02d_%s.png" % (idx, slugify(fid)))
        fit = fit_image_contain(
            source,
            container_w,
            container_h,
            target,
            dpi=int(rules.get("chart", {}).get("target_dpi", 200)),
            background=rules.get("chart", {}).get("letterbox_color", "#FFFFFF"),
        )
        charts.append(
            {
                "id": fid,
                "caption": caption.get("caption", ""),
                "caption_locator": caption.get("locator", {}),
                "source_path": str(source),
                "source_origin": origin,
                "adapted_path": str(target),
                "container_in": {"width": container_w, "height": container_h},
                "container_source": container_source,
                "fit": fit,
                "sha256": sha256_file(target) if target.exists() else None,
                "warnings": [] if origin != "placeholder_generated" else ["图表源文件缺失，已生成标注占位图；不得据此解读数值"],
            }
        )

    return {
        "container_in": {"width": container_w, "height": container_h, "source": container_source},
        "charts": charts,
        "numbering_policy": "图号来自论文题注；正文引用由 deck_plan.figure_refs 统一生成",
        "warnings": [w for c in charts for w in c["warnings"]],
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="图表源文件定位与等比适配")
    ap.add_argument("--paper-profile", required=True)
    ap.add_argument("--template-profile", required=True)
    ap.add_argument("--deck-plan", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--figures-dir")
    ap.add_argument("--font-config", default="config/font_pairs.json")
    ap.add_argument("--rules", default="config/layout_rules.json")
    args = ap.parse_args(argv)

    paper = read_json(args.paper_profile)
    template = read_json(args.template_profile)
    plan = read_json(args.deck_plan)
    rules = read_json(args.rules) if Path(args.rules).exists() else {}
    manifest = adapt(
        paper,
        template,
        plan,
        Path(args.out_dir),
        Path(args.figures_dir) if args.figures_dir else None,
        Path(args.font_config) if Path(args.font_config).exists() else None,
        rules,
    )
    out = write_json(Path(args.out_dir) / "chart_manifest.json", manifest)
    print("[chart_adapter] charts=%d out=%s" % (len(manifest["charts"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
