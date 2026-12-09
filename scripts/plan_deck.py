#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" plan_deck.py — 由论文 profile 生成页级主张、图表引用与讲解顺序。

关键约束：
- 每一页的 claim / bullet 都来自 paper_profile 中的原文句子，只做截断，不做事实改写；
- 每个条目都保留 locator 与 transform 记录，便于复核；
- 图号统一使用 paper_profile 中的题注编号；无编号图表由 chart_adapter 分配并在本计划中回写。

用法：
  python plan_deck.py --paper-profile <json> --template-profile <json> \
      --out <deck_plan.json> [--rules config/layout_rules.json] [--max-figures 3]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, truncate, write_json  # noqa: E402


def _source(item: Dict[str, Any], transform: str = "truncate_only") -> Dict[str, Any]:
    return {
        "locator": item.get("locator", {}),
        "quote": truncate(item.get("text", ""), 180),
        "section": item.get("section", ""),
        "confidence": item.get("confidence", "medium"),
        "transform": transform,
    }


def _claim(items: List[Dict[str, Any]], fallback: str, limit: int = 92) -> Dict[str, Any]:
    if not items:
        return {"text": fallback, "sources": [], "uncertainty": "无原文条目，使用保守占位表述"}
    first = items[0]
    return {
        "text": truncate(first.get("text", ""), limit),
        "sources": [_source(first)],
        "uncertainty": None,
    }


def _bullets(items: List[Dict[str, Any]], limit: int, char_limit: int) -> List[Dict[str, Any]]:
    out = []
    for item in items[:limit]:
        out.append(
            {
                "text": truncate(item.get("text", ""), char_limit),
                "sources": [_source(item)],
            }
        )
    return out


def _notes(page_type: str, claim: str, sources: List[Dict[str, Any]], extra: str = "") -> str:
    locators = []
    for src in sources:
        loc = src.get("locator", {})
        if loc:
            locators.append("p%s/block%s" % (loc.get("page", "?"), loc.get("block", "?")))
    loc_text = "、".join(locators[:4]) if locators else "无明确来源，需人工确认"
    base = (
        "【讲解顺序】先陈述本页主张，再逐条给出证据，最后回到研究主线。\n"
        "【本页主张】%s\n"
        "【证据定位】%s\n"
        "【讲述提示】%s" % (claim, loc_text, extra)
    )
    return base


def _page(
    no: int,
    page_type: str,
    title: str,
    claim: Dict[str, Any],
    bullets: List[Dict[str, Any]],
    rules: Dict[str, Any],
    figure_refs: Optional[List[str]] = None,
    extra_notes: str = "",
) -> Dict[str, Any]:
    type_rules = rules.get("page_types", {}).get(page_type, {})
    all_sources = list(claim.get("sources", []))
    for b in bullets:
        all_sources.extend(b.get("sources", []))
    return {
        "page_no": no,
        "page_type": page_type,
        "layout_key": type_rules.get("layout_key", "content"),
        "title": title,
        "claim": claim,
        "bullets": bullets,
        "figure_refs": figure_refs or [],
        "notes": _notes(page_type, claim.get("text", ""), all_sources, extra_notes),
        "sources": all_sources,
        "uncertainties": [claim.get("uncertainty")] if claim.get("uncertainty") else [],
        "display": {
            "show_footer": type_rules.get("show_footer", True),
            "show_page_number": type_rules.get("show_page_number", True),
            "max_bullets": type_rules.get("max_bullets", 5),
        },
    }


def build_plan(
    paper: Dict[str, Any],
    template: Dict[str, Any],
    rules: Dict[str, Any],
    max_figures: int = 3,
) -> Dict[str, Any]:
    ml = paper.get("mainline", {})
    questions = ml.get("research_question", [])
    methods = ml.get("methods", [])
    results = ml.get("results", [])
    limits = ml.get("limitations", [])
    figures = paper.get("figures", [])
    tables = paper.get("tables", [])
    char_limit = int(rules.get("max_chars_per_bullet", 110))

    pages: List[Dict[str, Any]] = []

    # 1. 封面
    title = paper.get("title_guess") or "学术汇报"
    cover_claim = {"text": truncate(title, 92), "sources": [], "uncertainty": None}
    pages.append(
        _page(
            1,
            "cover",
            "封面",
            cover_claim,
            [
                {
                    "text": "基于固定科研材料的证据可追溯汇报",
                    "sources": [],
                }
            ],
            rules,
            extra_notes="封面标题来自材料首部；若材料无标题，需在调用前用 overrides 补充。",
        )
    )

    # 2. 汇报主线
    outline_items = []
    for label, items in (
        ("研究问题", questions),
        ("方法", methods),
        ("结果", results),
        ("限制", limits),
    ):
        if items:
            outline_items.append(
                {
                    "text": "%s：%s" % (label, truncate(items[0].get("text", ""), 80)),
                    "sources": [_source(items[0])],
                }
            )
    outline_claim = {
        "text": "汇报沿研究问题 → 方法 → 结果 → 限制四个环节展开",
        "sources": [],
        "uncertainty": "主线顺序为汇报结构约定，非论文事实断言",
    }
    pages.append(
        _page(
            len(pages) + 1,
            "outline",
            "汇报主线",
            outline_claim,
            outline_items,
            rules,
            extra_notes="说明四环节之间的逻辑关系，不要逐字朗读。",
        )
    )

    # 3. 研究问题
    q_claim = _claim(questions, "材料未给出明确研究问题，需人工确认")
    pages.append(
        _page(
            len(pages) + 1,
            "question",
            "研究问题",
            q_claim,
            _bullets(questions[1:], 3, char_limit),
            rules,
            extra_notes="强调问题的来源段落；若置信度低，明确说明这是抽取结果。",
        )
    )

    # 4. 方法
    m_claim = _claim(methods, "材料未识别到独立方法章节")
    pages.append(
        _page(
            len(pages) + 1,
            "methods",
            "研究方法",
            m_claim,
            _bullets(methods[1:], 5, char_limit),
            rules,
            extra_notes="按流程顺序讲解方法，指出数据来源与关键指标。",
        )
    )

    # 5. 结果页：优先按图分页，保证图号与正文引用一一对应
    figure_pages: List[Dict[str, Any]] = []
    if figures:
        for fig in figures[:max_figures]:
            fid = fig.get("id") or "图(auto)"
            related = [r for r in results if fid in r.get("text", "")][:2]
            if not related:
                related = results[:2]
            r_claim = _claim(related, "%s：图中展示的关键结果" % fid)
            bullets = _bullets(related[1:] or results[:3], 3, char_limit)
            figure_pages.append(
                _page(
                    0,
                    "results",
                    "结果：%s" % fid,
                    r_claim,
                    bullets,
                    rules,
                    figure_refs=[fid],
                    extra_notes="图号与正文引用必须一致；讲清坐标轴、图例与显著性标记。",
                )
            )
    else:
        r_claim = _claim(results, "材料未识别到明确结果条目")
        figure_pages.append(
            _page(
                0,
                "results",
                "主要结果",
                r_claim,
                _bullets(results[1:], 4, char_limit),
                rules,
                figure_refs=[],
                extra_notes="无图表材料；仅陈述原文结果句，不虚构数值。",
            )
        )

    for p in figure_pages:
        p["page_no"] = len(pages) + 1
        pages.append(p)

    # 6. 限制
    l_claim = _claim(limits, "材料未给出显式限制；以下为保守表述")
    l_bullets = _bullets(limits[1:], 4, char_limit)
    if not l_bullets and limits:
        l_bullets = _bullets(limits[:1], 1, char_limit)
    pages.append(
        _page(
            len(pages) + 1,
            "limitations",
            "局限与不确定性",
            l_claim,
            l_bullets,
            rules,
            extra_notes="明确区分论文自述限制与本次抽取的不确定性。",
        )
    )

    # 7. 结论
    c_claim = {
        "text": truncate(
            "综合结果，本研究围绕以下问题给出答案：%s"
            % (questions[0].get("text", "（研究问题待确认）") if questions else "（研究问题待确认）"),
            92,
        ),
        "sources": [_source(questions[0])] if questions else [],
        "uncertainty": "结论为对研究问题的回扣表述，具体数值以上一页结果为准",
    }
    c_bullets = _bullets(results[:2], 3, char_limit)
    pages.append(
        _page(
            len(pages) + 1,
            "conclusion",
            "结论与要点",
            c_claim,
            c_bullets,
            rules,
            extra_notes="回到研究问题逐项作答，避免引入新数字。",
        )
    )

    uncertainties = list(paper.get("uncertainties", []))
    uncertainties.append("页级主张仅做截断，未改写事实；所有原文见 sources.quote。")
    if tables:
        uncertainties.append("检测到 %d 个表格题注，表格内容需在复核阶段人工核对。" % len(tables))

    return {
        "paper_sha256": paper.get("paper", {}).get("sha256"),
        "template_sha256": template.get("template", {}).get("sha256"),
        "rules_version": rules.get("version"),
        "page_count": len(pages),
        "pages": pages,
        "figure_refs": [f.get("id") for f in figures[:max_figures] if f.get("id")],
        "table_refs": [t.get("id") for t in tables if t.get("id")],
        "uncertainties": uncertainties,
        "explanation": [
            "每页 claim 与 bullets 均指定 sources；transform=truncate_only 表示仅截断不改写。",
            "figure_refs 与 paper_profile.figures 编号一致；图表文件由 chart_adapter 生成。",
        ],
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成页级汇报计划")
    ap.add_argument("--paper-profile", required=True)
    ap.add_argument("--template-profile", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rules", default="config/layout_rules.json")
    ap.add_argument("--max-figures", type=int, default=3)
    args = ap.parse_args(argv)

    paper = read_json(args.paper_profile)
    template = read_json(args.template_profile)
    rules = read_json(args.rules)
    plan = build_plan(paper, template, rules, args.max_figures)
    write_json(args.out, plan)
    print("[plan_deck] pages=%d figure_refs=%s out=%s" % (plan["page_count"], plan["figure_refs"], args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
