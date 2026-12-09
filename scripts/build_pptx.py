#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" build_pptx.py — 按 deck_plan 将论文内容写入指定模板，生成可编辑 PPTX。

核心原则：
- 通过 prs.slides.add_slide(layout) 创建页，优先写占位符，保证母版/版式/占位符继承真实发生；
- 字体与颜色默认继承模板主题，仅按规则显式设置字号；
- 标题过长或正文溢出时按字号阶梯下调，不低于 min_font_pt，并逐页记录决策；
- 缺失占位符时使用规则定位的文本框替代，并在偏差记录中标明；
- 讲稿写入 notes_slide。

用法：
  python build_pptx.py --template <template.pptx> --deck-plan <json> \
      --chart-manifest <json> --out <deck.pptx> --run-dir <run_dir> \
      [--rules config/layout_rules.json] [--font-config config/font_pairs.json]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    emu_to_in,
    in_to_emu,
    pt_to_emu,
    read_json,
    require_pptx,
    sha256_file,
    write_json,
)
from layout_engine import FontResolver, text_height_in, wrap_text  # noqa: E402

pptx = require_pptx()
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.oxml.xmlchemy import OxmlElement  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402


def _set_east_asian_font(run, typeface: str) -> None:
    """为 run 设置东亚字体（a:ea），不影响拉丁字体继承。"""
    if not typeface:
        return
    try:
        rPr = run._r.get_or_add_rPr()
        ea = rPr.find(qn("a:ea"))
        if ea is None:
            ea = OxmlElement("a:ea")
            rPr.append(ea)
        ea.set("typeface", typeface)
    except Exception:  # noqa: BLE001
        pass


def _fit_block(
    paragraphs: List[Dict[str, Any]],
    box_w: float,
    box_h: float,
    resolver: FontResolver,
    rules: Dict[str, Any],
    font_key: str,
    is_title: bool = False,
) -> Dict[str, Any]:
    """在字号阶梯内为整块文本选择最大可行字号，返回可解释决策。"""
    ladder = list(rules.get("font_ladder_pt", [30, 28, 26, 24, 22, 20, 18, 16]))
    min_pt = float(rules.get("title_min_font_pt", 22) if is_title else rules.get("min_font_pt", 16))
    spacing = float(rules.get("body_line_spacing", 1.18))
    gap_pt = float(rules.get("paragraph_gap_pt", 10))
    dpi = int(rules.get("measure_dpi", 144))
    attempts: List[Dict[str, Any]] = []

    for size in ladder:
        if size < min_pt:
            continue
        total = 0.0
        line_counts = []
        for para in paragraphs:
            lines, _ = wrap_text(para.get("text", ""), resolver, font_key, size, box_w, dpi)
            h = text_height_in(lines, size, spacing, dpi)
            total += h
            line_counts.append(len(lines))
        total += gap_pt * max(0, len(paragraphs) - 1) / 72.0
        attempts.append({"size_pt": size, "height_in": round(total, 4), "fits": total <= box_h, "line_counts": line_counts})
        if total <= box_h:
            return {
                "chosen_size_pt": size,
                "total_height_in": round(total, 4),
                "fits": True,
                "line_counts": line_counts,
                "attempts": attempts,
                "min_pt": min_pt,
            }

    size = min_pt
    total = 0.0
    line_counts = []
    for para in paragraphs:
        lines, _ = wrap_text(para.get("text", ""), resolver, font_key, size, box_w, dpi)
        total += text_height_in(lines, size, spacing, dpi)
        line_counts.append(len(lines))
    total += gap_pt * max(0, len(paragraphs) - 1) / 72.0
    return {
        "chosen_size_pt": size,
        "total_height_in": round(total, 4),
        "fits": total <= box_h,
        "line_counts": line_counts,
        "attempts": attempts,
        "min_pt": min_pt,
    }


def _write_paragraphs(
    text_frame,
    paragraphs: List[Dict[str, Any]],
    size_pt: float,
    resolver: FontResolver,
    font_key: str,
    rules: Dict[str, Any],
) -> None:
    text_frame.clear()
    for i, para in enumerate(paragraphs):
        p = text_frame.paragraphs[0] if i == 0 else text_frame.add_paragraph()
        p.level = int(para.get("level", 0))
        try:
            p.space_after = Pt(float(rules.get("paragraph_gap_pt", 10)))
            p.line_spacing = float(rules.get("body_line_spacing", 1.18))
        except Exception:  # noqa: BLE001
            pass
        run = p.add_run()
        run.text = str(para.get("text", ""))
        run.font.size = Pt(size_pt)
        if para.get("bold"):
            run.font.bold = True
        pair = resolver.pair(font_key)
        _set_east_asian_font(run, pair.get("east_asian"))


def _role_map_for_layout(template: Dict[str, Any], layout_index: int) -> Dict[int, str]:
    for layout in template.get("layouts", []):
        if layout.get("global_index") == layout_index:
            return {int(p["idx"]): p.get("role", "body") for p in layout.get("placeholders", []) if p.get("idx") is not None}
    return {}


def _layout_by_global_index(prs, global_index: int):
    """兼容多母版模板：按 template_profile 的全局索引定位版式。"""
    count = 0
    for master in prs.slide_masters:
        for layout in master.slide_layouts:
            if count == global_index:
                return layout
            count += 1
    return prs.slide_layouts[0] if len(prs.slide_layouts) else None


def _total_layouts(prs) -> int:
    return sum(len(m.slide_layouts) for m in prs.slide_masters) or len(prs.slide_layouts)


def _layout_index_for(template: Dict[str, Any], layout_key: str) -> Optional[int]:
    suggestion = template.get("page_type_suggestions", {}).get(layout_key)
    if suggestion and suggestion.get("layout_index") is not None:
        return int(suggestion["layout_index"])
    return None


def _placeholder_by_role(slide, role_map: Dict[int, str], role: str):
    for ph in slide.placeholders:
        if role_map.get(int(ph.placeholder_format.idx)) == role:
            return ph
    # 兜底：按占位符类型名推断
    for ph in slide.placeholders:
        ptype = getattr(ph.placeholder_format.type, "name", "")
        if role == "title" and "TITLE" in str(ptype):
            return ph
        if role == "subtitle" and "SUBTITLE" in str(ptype):
            return ph
        if role == "body" and str(ptype) in ("BODY", "OBJECT", "CONTENT", "TEXT"):
            return ph
    return None


def _add_textbox(slide, left: float, top: float, width: float, height: float, text: str, size_pt: float, resolver: FontResolver, font_key: str):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size_pt)
    pair = resolver.pair(font_key)
    _set_east_asian_font(run, pair.get("east_asian"))
    return box


def _inheritance_record(slide) -> Dict[str, Any]:
    layout = slide.slide_layout
    master = layout.slide_master
    ph_elements = slide._element.xpath(".//p:ph")
    idxs = []
    for el in ph_elements:
        idxs.append(el.get("idx"))
    rel_targets = []
    for rel in slide.part.rels.values():
        if "slideLayout" in str(rel.reltype):
            rel_targets.append(str(rel.target_part.partname))
    return {
        "layout_name": getattr(layout, "name", ""),
        "layout_part": str(layout.part.partname),
        "master_name": getattr(master, "name", ""),
        "master_part": str(master.part.partname),
        "slide_layout_rels": rel_targets,
        "placeholder_idx_in_slide_xml": idxs,
        "placeholder_count": len(idxs),
        "layout_inherited": len(rel_targets) > 0 and len(idxs) > 0,
    }


def build(
    template_path: str,
    plan: Dict[str, Any],
    chart_manifest: Dict[str, Any],
    out_path: str,
    rules: Dict[str, Any],
    resolver: FontResolver,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prs = Presentation(str(template_path))
    slide_w = emu_to_in(int(prs.slide_width))
    slide_h = emu_to_in(int(prs.slide_height))
    margin = rules.get("safe_margin_in", {})
    safe = {
        "left": float(margin.get("left", 0.6)),
        "top": float(margin.get("top", 0.45)),
        "width": slide_w - float(margin.get("left", 0.6)) - float(margin.get("right", 0.6)),
        "height": slide_h - float(margin.get("top", 0.45)) - float(margin.get("bottom", 0.55)),
    }

    charts_by_id = {c.get("id"): c for c in chart_manifest.get("charts", [])}
    inheritance: List[Dict[str, Any]] = []
    decisions: List[Dict[str, Any]] = []
    fallbacks: List[Dict[str, Any]] = []

    total_pages = len(plan.get("pages", []))
    for page in plan.get("pages", []):
        page_no = int(page.get("page_no", 0))
        page_type = page.get("page_type", "content")
        type_rules = rules.get("page_types", {}).get(page_type, {})
        layout_key = page.get("layout_key", "content")
        # 模板 profile 的页型建议在调用方通过 rules._layout_suggestions 注入
        injected = rules.get("_layout_suggestions", {})
        suggestion = injected.get(layout_key)
        layout_index = int(suggestion["layout_index"]) if suggestion and suggestion.get("layout_index") is not None else None

        if layout_index is None or layout_index >= _total_layouts(prs):
            layout_index = 0
            fallbacks.append(
                {
                    "page": page_no,
                    "type": "layout_missing",
                    "detail": "版式键 %s 无对应索引，回退到第一个版式" % layout_key,
                }
            )
        layout = _layout_by_global_index(prs, layout_index)
        role_map = rules.get("_role_maps", {}).get(str(layout_index), {})
        slide = prs.slides.add_slide(layout)
        page_decisions: Dict[str, Any] = {
            "page": page_no,
            "page_type": page_type,
            "layout_index": layout_index,
            "layout_name": getattr(layout, "name", ""),
            "text_fits": [],
            "images": [],
        }

        # 标题
        title_paras = [{"text": page.get("title", ""), "bold": True, "level": 0}]
        title_ph = _placeholder_by_role(slide, role_map, "title")
        if title_ph is not None:
            box = {
                "w": emu_to_in(int(title_ph.width)),
                "h": emu_to_in(int(title_ph.height)),
            }
            fit = _fit_block(title_paras, box["w"], box["h"], resolver, rules, "heading", is_title=True)
            _write_paragraphs(title_ph.text_frame, title_paras, fit["chosen_size_pt"], resolver, "heading", rules)
            page_decisions["text_fits"].append({"role": "title", **fit, "box_in": box})
            if not fit["fits"]:
                fallbacks.append(
                    {
                        "page": page_no,
                        "type": "title_overflow",
                        "detail": "标题在最小字号 %.1fpt 下仍可能溢出，按原样保留供人工处理" % fit["min_pt"],
                    }
                )
        else:
            _add_textbox(
                slide,
                safe["left"],
                safe["top"],
                safe["width"],
                0.8,
                page.get("title", ""),
                float(type_rules.get("title_font_pt", 30)),
                resolver,
                "heading",
            )
            fallbacks.append({"page": page_no, "type": "title_placeholder_missing", "detail": "使用安全区文本框替代标题占位符"})

        # 正文（主张 + 要点）
        body_paras: List[Dict[str, Any]] = []
        claim = page.get("claim", {})
        if claim.get("text"):
            body_paras.append({"text": "主张：%s" % claim["text"], "bold": True, "level": 0})
        for b in page.get("bullets", []):
            if b.get("text"):
                body_paras.append({"text": "• %s" % b["text"], "level": 1})
        if body_paras:
            body_ph = _placeholder_by_role(slide, role_map, "body")
            if body_ph is not None:
                box = {"w": emu_to_in(int(body_ph.width)), "h": emu_to_in(int(body_ph.height))}
            else:
                box = {"w": safe["width"] * 0.56, "h": safe["height"] * 0.78}
            fit = _fit_block(body_paras, box["w"], box["h"], resolver, rules, "body", is_title=False)
            if body_ph is not None:
                _write_paragraphs(body_ph.text_frame, body_paras, fit["chosen_size_pt"], resolver, "body", rules)
            else:
                shape = _add_textbox(
                    slide,
                    safe["left"],
                    safe["top"] + 0.9,
                    box["w"],
                    box["h"],
                    "",
                    fit["chosen_size_pt"],
                    resolver,
                    "body",
                )
                _write_paragraphs(shape.text_frame, body_paras, fit["chosen_size_pt"], resolver, "body", rules)
                fallbacks.append({"page": page_no, "type": "body_placeholder_missing", "detail": "使用规则定位文本框替代正文占位符"})
            page_decisions["text_fits"].append({"role": "body", **fit, "box_in": box})
            if not fit["fits"]:
                fallbacks.append(
                    {
                        "page": page_no,
                        "type": "body_overflow",
                        "detail": "正文在最小字号 %.1fpt 下仍超出容器；未压缩到不可读，待人工拆页" % fit["min_pt"],
                    }
                )

        # 图表
        for fid in page.get("figure_refs", []):
            chart = charts_by_id.get(fid)
            if not chart:
                fallbacks.append({"page": page_no, "type": "chart_missing", "detail": "图号 %s 无对应适配文件" % fid})
                continue
            img_path = chart.get("adapted_path")
            if not img_path or not Path(img_path).exists():
                fallbacks.append({"page": page_no, "type": "chart_file_missing", "detail": str(img_path)})
                continue
            pic_ph = _placeholder_by_role(slide, role_map, "picture") or _placeholder_by_role(slide, role_map, "chart")
            if pic_ph is not None:
                try:
                    pic_ph.insert_picture(img_path)
                    page_decisions["images"].append({"id": fid, "mode": "picture_placeholder", "idx": int(pic_ph.placeholder_format.idx)})
                except Exception as exc:  # noqa: BLE001
                    fallbacks.append({"page": page_no, "type": "picture_insert_failed", "detail": str(exc)})
            else:
                container = chart_manifest.get("container_in", {})
                w = float(container.get("width", safe["width"] * 0.55))
                h = float(container.get("height", safe["height"] * 0.7))
                w = min(w, safe["width"])
                h = min(h, safe["height"] * 0.8)
                left = min(safe["left"] + safe["width"] - w, slide_w - w - 0.2)
                left = max(left, 0.2)
                top = min(safe["top"] + 0.9, slide_h - h - 0.2)
                slide.shapes.add_picture(img_path, Inches(left), Inches(top), width=Inches(w), height=Inches(h))
                page_decisions["images"].append({"id": fid, "mode": "safe_area_textbox_fallback", "left_in": left, "top_in": top})
                fallbacks.append({"page": page_no, "type": "picture_placeholder_missing", "detail": "按图表容器规则放入安全区右侧"})

        # 页脚与页码
        footer_rules = rules.get("footer", {})
        if type_rules.get("show_footer", True) and footer_rules.get("enabled", True):
            f_ph = _placeholder_by_role(slide, role_map, "footer")
            if f_ph is not None:
                f_ph.text_frame.text = str(footer_rules.get("text", ""))
                for p in f_ph.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(float(footer_rules.get("font_pt", 10)))
            else:
                pos = footer_rules.get("position_in", {})
                f_left = float(margin.get("left", 0.62))
                f_width = min(float(pos.get("width", 8)), slide_w - f_left - 0.2)
                f_height = float(pos.get("height", 0.3))
                f_top = min(float(pos.get("top", slide_h - 0.48)), slide_h - f_height - 0.05)
                _add_textbox(
                    slide,
                    f_left,
                    f_top,
                    f_width,
                    f_height,
                    str(footer_rules.get("text", "")),
                    float(footer_rules.get("font_pt", 10)),
                    resolver,
                    "caption",
                )
                fallbacks.append({"page": page_no, "type": "footer_placeholder_missing", "detail": "按规则位置添加页脚文本框"})

        pn_rules = rules.get("page_number", {})
        if type_rules.get("show_page_number", True) and pn_rules.get("enabled", True):
            text = str(pn_rules.get("format", "{n} / {total}")).format(n=page_no, total=total_pages)
            pn_ph = _placeholder_by_role(slide, role_map, "page_number")
            if pn_ph is not None:
                pn_ph.text_frame.text = text
                for p in pn_ph.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(float(pn_rules.get("font_pt", 10)))
            else:
                pos = pn_rules.get("position_in", {})
                pn_width = float(pos.get("width", 1.0))
                pn_left = min(float(pos.get("left", slide_w - 1.6)), slide_w - pn_width - 0.2)
                pn_height = float(pos.get("height", 0.3))
                pn_top = min(float(pos.get("top", slide_h - 0.48)), slide_h - pn_height - 0.05)
                _add_textbox(
                    slide,
                    pn_left,
                    pn_top,
                    pn_width,
                    pn_height,
                    text,
                    float(pn_rules.get("font_pt", 10)),
                    resolver,
                    "caption",
                )
                fallbacks.append({"page": page_no, "type": "page_number_placeholder_missing", "detail": "按规则位置添加页码文本框"})

        # 讲稿 / 备注
        try:
            slide.notes_slide.notes_text_frame.text = str(page.get("notes", ""))
        except Exception as exc:  # noqa: BLE001
            fallbacks.append({"page": page_no, "type": "notes_write_failed", "detail": str(exc)})

        inheritance.append({"page": page_no, **_inheritance_record(slide)})
        decisions.append(page_decisions)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))

    report = {
        "pptx": {"path": str(out), "sha256": sha256_file(out), "size_bytes": out.stat().st_size},
        "slides": inheritance,
        "decisions": decisions,
        "fallbacks": fallbacks,
        "slide_size_in": {"width": slide_w, "height": slide_h},
        "theme_font_policy": "未显式指定的字体/颜色保持模板主题继承；仅字号按 layout_rules 设置。",
        "notes": [
            "inheritance.layout_inherited=true 表示该页存在 slideLayout 关系且含占位符元素。",
            "text_fits.attempts 记录字号阶梯逐档测量结果，可复算。",
        ],
    }
    return report, {"inheritance": inheritance, "decisions": decisions, "fallbacks": fallbacks}


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成可编辑 PPTX")
    ap.add_argument("--template", required=True)
    ap.add_argument("--deck-plan", required=True)
    ap.add_argument("--chart-manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--template-profile")
    ap.add_argument("--rules", default="config/layout_rules.json")
    ap.add_argument("--font-config", default="config/font_pairs.json")
    args = ap.parse_args(argv)

    rules = read_json(args.rules)
    if args.template_profile and Path(args.template_profile).exists():
        tpl = read_json(args.template_profile)
        rules["_layout_suggestions"] = tpl.get("page_type_suggestions", {})
        rules["_role_maps"] = {
            str(l.get("global_index")): {
                int(p["idx"]): p.get("role", "body")
                for p in l.get("placeholders", [])
                if p.get("idx") is not None
            }
            for l in tpl.get("layouts", [])
        }
    resolver = FontResolver(args.font_config)
    plan = read_json(args.deck_plan)
    manifest = read_json(args.chart_manifest)
    report, _ = build(args.template, plan, manifest, args.out, rules, resolver)
    write_json(Path(args.run_dir) / "inheritance_report.json", report)
    print("[build_pptx] slides=%d out=%s fallbacks=%d" % (len(report["slides"]), args.out, len(report["fallbacks"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
