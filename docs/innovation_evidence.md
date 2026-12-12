# 创新证据与边界（innovation_evidence）

逐项说明相对"基础 Agent / 通用 PPT 工具 / 手工排版"的新增能力与价值，给出可复现证据。
原则：只陈述真实实现并能现场验证的差异，不夸大为平台评分。

## 创新点 1：真实模板套用（母版/版式/占位符继承可查）
- **通用方案**：空白页+自由文本框冒充套模板，母版与版式继承关系没真实发生。
- **本 Skill**：`analyze_template.py` 真读母版/版式/占位符与主题；`build_pptx.py` 用版式新建页并优先写占位符；`inheritance_report.json` 每页记 slide→layout→master 与目标 part；`self_check.slide_layout_relation`/`placeholder_inheritance` 逐页兜底。
- **反证**：把某页改成空白页自由文本框，`slide_layout_relation`/`placeholder_inheritance` fail。

## 创新点 2：手工排版型模板的套版克隆（不退化白纸）
- **通用方案**：整包删模板示例页再新建，手工排版型模板（校徽/吉祥物/色块在页面上）退化成白纸。
- **本 Skill**：`stencil.py` 克隆模具页形状树、重绑 r:embed/r:id，只替换文字保留全部装饰；`inheritance_report.stencil` 标记套版页，`template_visual_preserved=false` 判交付失败。含图页同样套版（按 44%:56% 切文字列/图区）。
- **证据**：`inheritance_report.json.stencil_pages`、`self_check` 视觉保留相关项。

## 创新点 3：版式约束与字号阶梯（不硬塞、不压成小字）
- **通用方案**：文本框溢出靠把字号压到不可读，或长标题越界。
- **本 Skill**：`layout_rules.json` 字号阶梯 + 安全区 + 页脚边界；Pillow 实测字体逐档试，`text_fits.attempts` 记录；溢出按「缩小→压缩要点→删减→拆页→标记未解决」处理，正文不低于 min_font_pt；写文本前强制 word_wrap，run 标 `lang=zh-CN` 套用中文避头尾。
- **证据**：`self_check.font_size_floor`、`shapes_within_page`、`deviation_report.md` 的溢出/删减记录。

## 创新点 4：图表适配与引用对齐
- **通用方案**：图被拉伸变形，图号与正文引用错位，图页白底割裂。
- **本 Skill**：图按容器 contain 等比缩放并记录 scale/letterbox；图号取论文题注编号，正文引用由 figure_refs 生成；哈希在该页挂载的图片里核验（非只查包内 media）；图页补图注（图号+原题名+原文页码）；缺图生成明确占位图并写偏差。
- **反证**：拉伸图片或错配图号，`chart_embedded_*`/`figure_numbering`/`figure_cited_in_text` fail。

## 创新点 5：批量一致性与讲稿备注
- **通用方案**：只修封面和前三页，其余页脚/页码/标题位置不一致；备注缺失或复述页面。
- **本 Skill**：页脚、页码、标题位置、留白、字号层级由规则统一施加到整册每页；`consistency_check.py` 逐页检查页码/越界/字号/备注存在；备注为独立讲稿。
- **证据**：`self_check.page_number`/`notes_present`/`shapes_within_page` 逐页全过。

## 创新点 6：使用增益客观对照 + 稳定性自测（本版新增）
- **通用方案**：增益靠文字自述。
- **本 Skill**：`baseline_compare.py` 在同一论文上对照 naive 空白页+自由文本框 vs Skill 真模板继承，从实际文件算 12 维差异；`stability_test.py` 2 样本×2 次验证确定性。
- **证据**：`compare_report.json`（本地 12/12 改善）、`stability_report.json`（2/2 stable）。

## 边界与诚实声明
- 本 Skill 保证模板真继承、版式合规、图表对齐、证据可回溯，不代替审美判断与学术质量判断。
- 增益对照量化方法能力差异，不伪造平台分数；最终得分由平台固定案例对照白板判定。
- 平台固定案例本地不可得，本地以仓库样例验证能力与真检查有效性。
- 扫描版 PDF 不含 OCR，明确标记需先 OCR，不把残缺内容伪装成功。

详见 `SCORE_ALIGNMENT.md` 与 `examples/minimal_example/self_test_record.md`。
