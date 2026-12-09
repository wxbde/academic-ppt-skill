---
name: academic-ppt-template-adapter
description: 将指定科研论文/研究材料套入指定 PPTX 模板，生成可编辑演示文件、逐页证据映射、讲稿备注、PDF/PNG 导出件与可复跑记录。用于学术汇报制作、论文转 PPT、模板套用、版式约束、图表适配与导出渲染一致性检查场景。输入为论文材料与模板文件，输出为结构化运行目录。
---

# 学术 PPT 模板与格式适配 Skill

## 用途与核心主张

把「论文 + 模板」转成**可被他人复核**的学术汇报册。本 Skill 聚焦一个明确问题：现有 Agent 常把论文整段塞进默认模板，导致母版/版式未真正继承、文本溢出靠压字号硬塞、图表拉伸变形、图号与正文错位、只修前几页、导出后字体或图片丢失。解决方式为：以占位符真实继承为骨架，以逐页证据映射为内容约束，以规则化字号/间距阶梯为版式约束，以导出件与版本日志为交付闭环。

判定做对的三件事：指定模板是否被真实套用（母版/版式/占位符继承关系可查）；页内内容与源论文和图表是否对得上；整册版式与导出结果能否被他人按记录复跑并逐页核对。

## 适用条件与不适用条件

适用：
- 输入包含一份科研材料（PDF / DOCX / TXT / MD）与一份 PPTX 模板；
- 需要覆盖封面、主线、问题、方法、结果、限制、结论等主要页型；
- 需要图号与正文引用一致、图表等比适配、备注讲稿、PDF/PNG 导出与偏差记录。

不适用：
- 无模板且明确要求「自由设计视觉风格」——本 Skill 的输出以继承模板为前提；
- 要求虚构数据或补写论文中没有的实验结果——本 Skill 只做截断与保守表述；
- 提交物本身要求二进制文件打包——本 Skill 的提交包只含文本；运行产物在运行时生成。

## Harbor / Playground 评测运行时（评测时优先遵守）

平台用官方 DeepSeek Harness 在固定案例上运行本 Skill。评测环境约定：

- 实际输入：`/input/case.json` 与 `task.md`。**必须读取实际文件及其指向的论文/模板材料**，不得依据题目标签或示例假设内容；PDF 解析拿到的是原始 PDF，没有预抽取答案层。
- 中间工作：`/app/work`。
- 最终产物：`/app/output/`，其中必须有 `result.json`。
- 本 Skill 评测时位于 `/skills/weekly-skill/`（脚本在 `/skills/weekly-skill/scripts/`）。

一键入口：

```bash
python /skills/weekly-skill/scripts/harbor_run.py \
  --case-json /input/case.json --out-dir /app/output
```

若自动探测失败（`case.json` 字段结构不同），脚本会写出 `/app/output/case_probe.json` 列出探测到的候选路径，且 `result.json.status=failed`。此时按 `case.json` 的实际字段手动指定：

```bash
python /skills/weekly-skill/scripts/harbor_run.py \
  --case-json /input/case.json --out-dir /app/output \
  --paper <case.json 中论文材料的实际路径> \
  --template <case.json 中模板的实际路径> \
  [--figures-dir <图目录>] [--case-id <case_id>]
```

`result.json` 必须包含：
- `case_id`（来自 `case.json`）；
- `output_contract` 中的**全部字段**（已自动展开到顶层）；
- `status`：`completed` / `completed_with_review` / `partial` / `failed`；
- `sources`：论文、模板、`case.json` 的路径与 SHA-256；
- `uncertainty`：不确定性与导出告警；
- `change_records`：偏差报告与版本日志索引。

可编辑 PPTX、PDF、逐页 PNG 与全部 JSON 证据会由 `harbor_run.py` 复制到 `/app/output/`。**提交包本身只含文本；不要把运行产物写回 Skill 目录。**

执行预算：64 模型请求、900 秒、每次响应 16384 tokens。优先一次调用 `harbor_run.py` 完成全流程；失败时按 `result.json` 提示修正参数后重跑，不重复生成整册。三个案例、每个条件三次重复；真实服务故障单独暂停，不得编造分数或科学数据。

## 环境与依赖准备

**评测环境第一步必须先安装依赖**：`python -m pip install -r /skills/weekly-skill/requirements.txt`（至少 `python -m pip install python-pptx Pillow`）。缺少依赖时脚本会明确报错，此时先安装再运行，不要跳过。

1. 检查 Python 3.10+，执行 `python -m pip install python-pptx Pillow`。
2. 导出器二选一：安装 LibreOffice（`soffice`），或在 Windows 上确认 PowerPoint COM 可用。两者皆无时显式传入 `--skip-export`，并在报告中标注导出一致性未验证。
3. PDF 文本抽取后端任一：pypdf（`python -m pip install pypdf`，体积最小）、PyMuPDF、pdfplumber，或 poppler 的 `pdftotext`。
4. 不需要联网；不依赖任何作者个人路径。
5. 可先执行 `python scripts/check_env.py` 做依赖体检，输出 `minimum_ok` / `pdf_text_backend` / `exporter` 三项状态。

## 输入输出契约

输入：
- `--paper`：论文/研究材料路径；
- `--template`：指定 PPTX 模板路径；
- `--out-dir`：运行目录（不得指向个人目录，建议放在当前项目下）；
- 可选 `--figures-dir`：按图号命名的图片目录（如 `图1.png`、`fig2.png`）；
- 可选 `--rules`、`--font-config`、`--max-figures`、`--skip-export`。

输出（位于 `--out-dir`）：
- `deck.pptx`：可编辑演示文件；
- `deck.pdf`、`render/slide-*.png`：导出件（未跳过导出时）；
- `evidence_map.json`：逐页主张、来源定位、图号、备注与不可追溯数值；
- `inheritance_report.json`：每页 slide→layout→master 关系与占位符清单；
- `chart_manifest.json`：图号、来源、缩放比、留白、哈希；
- `self_check.json`：批量一致性自检逐页结果；
- `deviation_report.md`：人可读的偏差、回退、不确定性汇总；
- `version_log.json`、`run.log`：输入/配置/脚本哈希、各步耗时与状态。

## 标准调用流程

以下命令假定当前工作目录为 Skill 根目录；若平台在别处加载本 Skill，请把 `scripts/` 与 `config/` 换成绝对路径（脚本内部已用自身所在目录解析公共模块与总入口）。

**优先使用总入口一次完成全部步骤**：

```bash
python scripts/run_pipeline.py \
  --paper "<论文材料路径>" \
  --template "<模板.pptx路径>" \
  --out-dir "<项目内运行目录>" \
  --figures-dir "<可选图片目录>" \
  --max-figures 3
```

若需单独复核某一步，按顺序调用（参数详见各脚本 `--help`）：

```bash
python scripts/analyze_template.py --template <tpl> --out <dir>/template_profile.json
python scripts/extract_paper.py --paper <paper> --out <dir>/paper_profile.json
python scripts/plan_deck.py --paper-profile <dir>/paper_profile.json --template-profile <dir>/template_profile.json --out <dir>/deck_plan.json
python scripts/chart_adapter.py --paper-profile <dir>/paper_profile.json --template-profile <dir>/template_profile.json --deck-plan <dir>/deck_plan.json --out-dir <dir>
python scripts/build_pptx.py --template <tpl> --deck-plan <dir>/deck_plan.json --chart-manifest <dir>/chart_manifest.json --out <dir>/deck.pptx --run-dir <dir> --template-profile <dir>/template_profile.json
python scripts/consistency_check.py --pptx <dir>/deck.pptx --deck-plan <dir>/deck_plan.json --chart-manifest <dir>/chart_manifest.json --inheritance <dir>/inheritance_report.json --out <dir>/self_check.json
python scripts/export_render.py --pptx <dir>/deck.pptx --out-dir <dir>
python scripts/verify.py --deck-plan <dir>/deck_plan.json --pptx <dir>/deck.pptx --self-check <dir>/self_check.json --export-report <dir>/export_report.json --inheritance <dir>/inheritance_report.json --out-dir <dir>
```

调用前先确认输入文件存在；调用后必须读取 `version_log.json` 的 `status` 与 `deviation_report.md` 的总体状态，不得只凭「生成了 pptx」判定成功。

## 关键方法与不可退让的规则

1. **真实继承**：通过 `Presentation(template).slides.add_slide(layout)` 建页，优先写入占位符。`inheritance_report.json` 中每页必须记录 slideLayout 关系与目标 part；`self_check.json` 的 `slide_layout_relation` 与 `placeholder_inheritance` 不得失败。禁止用空白页+自由文本框冒充模板套用。
2. **证据优先**：每页 claim 与 bullet 都来自 `paper_profile` 的原文句子，只做截断（`transform=truncate_only`），保留 `locator.page` / `locator.block` / `quote`。不得补写论文没有的数字。不可追溯数值会由 `verify.py` 标红。
3. **字号阶梯**：正文与标题字号从 `config/layout_rules.json` 的字号阶梯中取最大可行值，正文不低于 `min_font_pt`（默认 16），标题不低于 `title_min_font_pt`（默认 22）。测量用 Pillow 实测字体文件，逐档结果写入 `text_fits.attempts`。溢出时按「阶梯内缩小 → 删减次要条目 → 拆页 → 标记未解决」处理，**绝不把字号压到不可读**。
4. **图表适配**：图号统一取论文题注编号，正文引用由 `deck_plan.figure_refs` 生成。图片按容器 `contain` 等比缩放，记录 scale 与 letterbox；哈希必须与 PPTX 媒体中的哈希一致。缺图时生成明确标注的占位图并写入偏差，绝不静默丢图或拉伸变形。
5. **批量一致性**：页脚、页码、标题位置、留白与字号层级由规则统一施加到**整册每一页**；`consistency_check.py` 逐页检查页码文本、形状越界、字号下限与备注非空。
6. **字体颜色**：默认继承模板主题字体与主题色，仅在规则显式要求时设置字号与东亚字体；`config/font_pairs.json` 提供中英搭配与测量字体回退，字体文件缺失时记录为测量降级，不得据此改动正文。
7. **导出渲染**：优先 LibreOffice，回退 PowerPoint COM；记录导出器、命令、PDF 页数、PNG 数与告警。PDF 页数必须等于 PPTX 页数；不一致时状态置为 `page_count_mismatch` 并进入偏差报告。字体替换报告取不到时明确写「导出器未报告」，不得声称一致。

## 异常处理

- 模板缺版式：回退到 `slide_layouts[0]`，写入 `fallbacks.type=layout_missing`；
- 占位符缺失：按安全区规则添加文本框，写入 `*_placeholder_missing`；
- 标题/正文仍溢出：保留最小字号原样，写入 `title_overflow` / `body_overflow`，不硬塞；
- 字体文件缺失：测量退化为字符数估算，写入 `measurement_font_missing`；
- 图表源文件失效：生成标注占位图，写入 `chart_placeholder_generated`；
- 导出失败或导出器缺失：保留 PPTX，写入 `export_report.warnings`，状态标注 skipped/failed；
- 任一步骤异常：`run_pipeline.py` 保留已完成产物，`version_log.status=failed` 并记录失败步骤。

## 自查清单（交付前必须逐项确认）

- 评测环境下 `/app/output/result.json` 存在，含 `case_id`、`output_contract` 全部字段、`sources`、`uncertainty`、`change_records`，且 `status` 与流水线状态一致；
- `version_log.json` 存在且 `status` 为 `completed` 或 `completed_with_review`；
- `deck.pptx` 可打开、可编辑，页数等于 `deck_plan.page_count`；
- `inheritance_report.json` 中所有页 `layout_inherited=true`；
- `self_check.json` 无 `slide_layout_relation` / `placeholder_inheritance` / `chart_embedded_*` 失败；
- `evidence_map.json` 每页至少有一条带页码与块号的来源；
- `deviation_report.md` 已列出所有回退、不确定性与导出告警；
- 若未跳过导出，`deck.pdf` 页数等于 PPTX 页数，`render/` 中有逐页 PNG。

## 资源索引

- `scripts/`：全部可执行脚本（本地总入口 `run_pipeline.py`，评测运行时总入口 `harbor_run.py`）；
- `config/layout_rules.json`：字号阶梯、安全区、页脚页码、页型映射；
- `config/font_pairs.json`：中英文字体对与测量字体文件；
- `references/methods.md`：方法细节、检查项定义与判定阈值；
- `references/template_preparation.md`：模板准备规范与版式命名约定；
- `examples/minimal_example/`：最小可运行示例（示例输出，非正式案例答案）；
- `docs/usage.md`：完整调用说明、限制与故障处理。
