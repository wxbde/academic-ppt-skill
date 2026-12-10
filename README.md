# academic-ppt-adapter

把「一篇论文 + 一份 PPTX 模板」转成**可被他人逐页复核**的学术汇报册：可编辑的 `.pptx`、PDF/PNG 导出件、逐页证据映射、讲稿备注，以及能照着重跑的版本日志。

本仓库是一份 WorkBuddy Skill，入口文件为 **[`SKILL.md`](SKILL.md)**；安装、参数与产物说明见 [`docs/usage.md`](docs/usage.md)；方法与规则细节见 [`references/methods.md`](references/methods.md)；版本变更见 [`docs/CHANGELOG.md`](docs/CHANGELOG.md)。

---

## 解决什么问题

常见做法是把论文整段塞进默认模板，结果是：母版/版式没真正继承、模板里的校徽和色块全部丢失；文本溢出靠压字号硬塞；图表被拉伸变形；图号与正文对不上；只修了前几页；导出后字体或图片没了。

本 Skill 把这几件事变成可检查的约束：

- **模板真实套用**：区分「骨架型」与「手工排版型」模板。后者的设计画在具体页面上（母版是空壳、版式内 0 张图），因此采用**克隆模板自带页的形状树、只替换文字**的套版方式，并把模板自带的图片关系一并重绑；`inheritance_report.json` 的 `stencil.template_visual_preserved` 若为 `false`，即判定交付失败，不允许以「生成成功」上报。
- **证据可追溯**：每页 claim 与 bullet 都是源论文的原句，只做截断不改写，逐条记录 `locator.page` / `locator.block` 与原文 `quote`；凭空出现的数字会被 `verify.py` 标红。
- **版式按容器测量**：写文本前强制 `word_wrap=True`，字号在阶梯内取最大可行值，可用于排版的高度以页脚上边界为上限；放不下时先压缩、再删条，并把删条记进 `body_items_dropped`。
- **图表 contain 缩放**：等比缩放、居中留白，哈希校验要求图片真实挂在**该页**上（只查包内 media 会误判：占位符插图失败时媒体已进包、页面上却没有图）。图页另加图注（图号、原题名、原文页码）。
- **句子必须整**：针对真实中文期刊 PDF 的跨块断句、上标丢失（`I²` → `I2`）、句首残片（`则/而/软件中`）与句尾引子（`…Meta 分析结果显示`），抽取阶段做高置信拼接与修补；只拼「汉字接汉字」「`I/χ/R` 接 `2<`」两种情形，检索式一律不拼，避免误把表格粘成句子。

## 交付物

一次运行产出一个目录：

| 文件 | 内容 |
|---|---|
| `deck.pptx` | 可继续编辑的成品演示 |
| `deck.pdf` / `render/*.png` | 导出件与逐页位图，用于肉眼核对 |
| `deck_plan.json` | 页级主张、要点、图号引用、讲稿、来源 |
| `evidence_map.json` | 每页文字 → 原文页码/块号/原句 |
| `paper_profile.json` / `template_profile.json` | 论文结构化抽取结果 / 模板几何与字体画像 |
| `inheritance_report.json` | 每页继承自哪个版式、是否套版、模板视觉是否保留 |
| `self_check.json` | 逐项自检结果（失败项带页号与原因） |
| `verification.json` | 数值与图号的可追溯性校验 |
| `deviation_report.md` | 逐页偏差记录：改了什么、为什么 |
| `version_log.json` | 输入哈希、参数、版本号、运行状态 |

## 快速开始

```bash
python -m pip install python-pptx Pillow pymupdf
# 导出还需装 LibreOffice（soffice 在 PATH）或使用 Windows PowerPoint COM

python scripts/run_pipeline.py \
  --paper    "/path/to/paper.pdf" \
  --template "/path/to/template.pptx" \
  --out-dir  "./run/case-01" \
  --figures-dir "./figures/case-01" \
  --max-figures 3
```

不需要联网、不需要 API Key，所有路径由命令行参数传入。想先用最小样本验证环境：`examples/minimal_example/` 里有一篇示例论文、一份生成脚本和跑好的产物，`docs/usage.md` 有完整步骤。

## 目录结构

```
SKILL.md                    Skill 入口：适用边界、硬规则、自查清单
scripts/
  run_pipeline.py           一键流水线（抽取 → 分析模板 → 规划 → 构建 → 自检 → 导出）
  harbor_run.py             评测运行时入口（读 case.json，写 result.json）
  extract_paper.py          论文结构化抽取：分节、句子修补、图注配对
  analyze_template.py       模板画像：版式、占位符、字体、装饰
  plan_deck.py              页级规划：页型、主张、要点、图号引用
  stencil.py                套版：克隆模板页、重绑图片关系、替换文字
  build_pptx.py             构建：字号阶梯、溢出收缩、图注、备注
  consistency_check.py      自检：继承、套版、文本一致、图号、字号
  verify.py                 数值与图号可追溯性校验
  export_render.py          PDF / PNG 导出
  chart_adapter.py          图表适配
  layout_engine.py          文本测量与换行估算
references/                 方法文档与模板准备指南
config/                     版式与字号规则（可改）
examples/minimal_example/   最小可跑样例与产物
docs/                       使用说明与变更记录
```

## 边界

- 扫描版 PDF（无文字层）不做 OCR；以 `completed_with_review` 状态照常交付全部产物，并在 `review_reasons` 中明确标注「文本层为空、需先 OCR、内容可能残缺」。这样既不让整例因输入质量而零交付，也不把空壳冒充成品——调用方读到状态与原因后自行决定是否需要先补 OCR。
- 中文避头尾依赖渲染器的 `lang="zh-CN"` 规则；不同渲染器断行位置可能有差异，已在方法文档中说明。
- 不做「无中生有」的内容生成：所有页面文字必须能在论文里找到出处。

## 版本

当前 **v1.2.0**。变更见 [`docs/CHANGELOG.md`](docs/CHANGELOG.md)。
