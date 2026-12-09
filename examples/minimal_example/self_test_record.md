# 最小示例自测记录（文本记录，示例输出，非正式案例答案）

本记录对应 `paper_sample.txt` 与由 `scripts/make_demo_template.py` 现场生成的示例模板。
提交包只含文本文件；运行产生的 `.pptx` / `.pdf` / `.png` 已按提交规范删除，
仅保留可复核的 JSON/MD/LOG 文本记录于 `run_demo/`。

## 运行命令

```bash
python scripts/make_demo_template.py --out examples/minimal_example/demo_template.pptx
python scripts/run_pipeline.py \
  --paper examples/minimal_example/paper_sample.txt \
  --template examples/minimal_example/demo_template.pptx \
  --out-dir examples/minimal_example/run_demo --max-figures 1
```

## 结果摘要

| 项目 | 结果 |
|---|---|
| `version_log.json.status` | `completed` |
| 页数 | 7（封面、主线、问题、方法、结果、局限、结论） |
| 模板真实继承 | 7/7 页 `layout_inherited=true` |
| 一致性自检 | 66/66 项通过 |
| 导出 | `powerpoint_com`；PDF 7 页，PNG 7 页，状态 `ok` |
| 最终复核 | `verification.overall=pass` |
| 回退项 | 15 项（示例模板无页脚/页码占位符，按规则改用文本框并记录） |
| 图号 | `图1`，正文引用与清单一致 |
| 不可追溯数值 | 0 |

## 输入哈希（用于复跑比对）

- 示例论文：`180dfd84af94793132e0f585…`
- 示例模板：`a16cd706aaf67c9a9c34baf0…`
- 配置与脚本哈希见 `run_demo/version_log.json`。

## 各阶段耗时（秒）

| 阶段 | 耗时 |
|---|---|
| analyze_template | 2.34 |
| extract_paper | 0.92 |
| plan_deck | 0.99 |
| chart_adapter | 1.58 |
| build_pptx | 2.60 |
| consistency_check | 2.16 |
| export_render | 23.47 |
| verify | 2.19 |

## 文本记录索引

- `run_demo/template_profile.json`：模板母版/版式/占位符；
- `run_demo/paper_profile.json`：论文主线与定位；
- `run_demo/deck_plan.json`：页级主张与来源；
- `run_demo/chart_manifest.json`：图号、缩放与哈希；
- `run_demo/inheritance_report.json`：逐页继承关系与回退；
- `run_demo/self_check.json`：逐页检查明细；
- `run_demo/export_report.json`：导出命令、页数、哈希与告警；
- `run_demo/evidence_map.json`：逐页证据映射；
- `run_demo/deviation_report.md`：逐页偏差报告；
- `run_demo/verification.json`、`run_demo/version_log.json`、`run_demo/run.log`：最终状态与版本记录。

## 补充：PDF 输入端到端自测

另用合成单页 PDF（含中英混合章节标题与 `Figure 1` 题注）以 `pypdf` 后端复跑完整流水线：

- `version_log.status = completed`；
- 章节识别：abstract / introduction / methods / results / limitations / conclusion；
- 图号 `图1` 与正文引用一致；
- 一致性自检 66/66 通过；导出 PDF 7 页、PNG 7 页；
- `verification.overall = pass`，不可追溯数值 0。

说明：上述自测使用合成示例与现场生成模板，证明接口与流程可运行；平台固定案例的质量与增益以平台对照结果为准。
