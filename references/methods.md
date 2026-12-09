# 方法与判定阈值

本文件是 SKILL.md 的展开说明，供 Agent 在需要精确判定或排查问题时读取。

## 1. 模板真实继承的判定

`build_pptx.py` 使用 `Presentation(template).slides.add_slide(layout)` 建页。每页在 `inheritance_report.json` 中记录：

- `layout_part`：slide 的 slideLayout 关系目标 part 名；
- `master_part`：该 layout 的 slideMaster part 名；
- `placeholder_idx_in_slide_xml`：slide XML 中 `p:ph` 的 idx 列表；
- `layout_inherited`：存在 slideLayout 关系且占位符数 > 0。

`consistency_check.py` 重新打开成品 PPTX，独立验证：

- 每页 slideLayout 关系存在且 target part 与构建记录相同；
- slide XML 中 `p:ph` 数量与构建记录相同；
- 因此「套用模板」不是自述，而是可由他人复跑的 XML 关系事实。

若模板只有 1 个母版，`prs.slide_layouts` 与 `master.slide_layouts` 的索引一致；若多母版，以 `template_profile.layouts[].global_index` 为准，避免索引错位。

## 2. 论文主线的抽取边界

`extract_paper.py` 逐页逐块读取文本，按章节标题正则归类。每条主线条目保留：

- `text`：原文句子（按中英文句末标点切分）；
- `locator.page`、`locator.block`：PDF 页号与块号（DOCX/TXT 统一为第 1 页，块号为段落序号）；
- `quote`：原文片段（最长 160 字）；
- `confidence`：启发式命中数 ≥2 为 high，否则 medium/low；
- `section`：所属章节类型。

`plan_deck.py` 只做 `truncate_only` 变换：把原文句子截断到指定字数并在前面加「主张：」或「•」。因此任何页内事实都可回溯到 `quote`。`verify.py` 会抽取页内所有数值，若某数值不在该页来源 quote 中且不是图号，则记入 `untraceable_numbers`，总体状态降为 `needs_review`。

## 3. 字号与间距阶梯

规则来源：`config/layout_rules.json`。

- 字号阶梯：30/28/26/24/22/20/18/16 pt；
- 正文下限 16 pt，标题下限 22 pt；
- 行距 1.18，段间距 10 pt；
- 测量 DPI 144；文本行数用 Pillow `getlength` 按像素宽度贪心换行（中文按单字断行，拉丁按词断行）；
- 逐档记录 `attempts: [{size_pt, height_in, fits, line_counts}]`。

溢出处理顺序（`overflow_policy.order`）：

1. `shrink_within_ladder`：在下限以上选最大可行字号；
2. `condense_bullets`：减少次要要点（由规划阶段 `max_bullets` 控制）；
3. `split_to_next_page`：拆页（本版本通过 `plan_deck.py` 的图分页与 `max_bullets` 实现，不在生成阶段隐式拆）；
4. `mark_unresolved`：写入偏差报告，不压缩到不可读。

字体测量文件缺失时，`layout_engine.py` 退化为 CJK 1em / ASCII 0.55em 的估算，并在 `FontResolver.missing_files` 中记录；该降级只影响溢出预测，不改变 PPTX 中的字体设置。

## 4. 图表适配与编号

- 图号优先取论文题注中的 `图N` / `Figure N`，保存在 `paper_profile.figures[].id`；
- `deck_plan.figure_refs` 与 `chart_manifest.charts[].id` 必须完全相等，否则 `figure_numbering` 检查失败；
- 源文件查找顺序：`--figures-dir` 按图号匹配 → PDF 按题注页码抽取位图 → 标注占位图；
- 容器尺寸优先取 figure 版式的 picture/chart 占位符尺寸，否则按安全区比例推导；
- `fit_image_contain` 以 `contain` 模式等比缩放并居中留白，记录 `scale` 与 `letterbox_px`，`aspect_ratio_preserved=true`；
- `consistency_check.py` 计算适配 PNG 的 SHA-256，并在 PPTX 包内 `ppt/media/` 中查找相同哈希，确认图片未丢失且未被重新编码。

## 5. 批量一致性检查项

`consistency_check.py` 对**每一页**执行 11 类检查，任何一项失败都会进入 `deviation_report.md`：

1. `slide_count`
2. `slide_layout_relation`
3. `layout_matches_record`
4. `placeholder_inheritance`
5. `title_present`
6. `claim_present`
7. `chart_embedded_<id>`
8. `shapes_within_page`
9. `font_size_floor`
10. `notes_present`
11. `page_number`

自检返回码 0 表示全通过，2 表示存在失败项但流程可继续（供 `run_pipeline.py` 区分「执行失败」与「检查未通过」）。

## 6. 导出渲染一致性

- 导出器探测顺序：LibreOffice → PowerPoint COM → skipped；
- PDF 页数获取顺序：PyMuPDF → pypdf → PDF 字节正则 `/Type /Page`；
- PNG 获取：LibreOffice 路径用 PyMuPDF 或 pdftoppm 从 PDF 渲染；PowerPoint COM 路径直接用 `Slide.Export`；
- PDF 页数必须等于 PPTX 页数，否则状态 `page_count_mismatch`；
- 字体替换：导出器未提供结构化报告时，明确写「导出器未提供字体替换报告；需人工比对 render/*.png 与 pptx 渲染」，不得声称已验证。

## 7. 不确定性与主观判断的呈现

涉及主观判断（如研究问题、限制、结论回扣）时：

- 在 `plan_deck.json` 的 `claim.uncertainty` 与 `plan.uncertainties` 中写明；
- 在 `evidence_map.json` 中保留接受范围说明：仅截断不改写，原文见 `quote`；
- 在 `deviation_report.md` 中列出，供人工复核。

涉及数值、结构或操作结果时：

- 保留 `version_log.json` 的输入/配置/脚本哈希与各步状态；
- 保留 `chart_manifest.json` 的缩放比与图片哈希；
- 保留 `self_check.json` 的逐页检查明细；
- 保留 `export_report.json` 的导出命令、页数与哈希。

## 8. 参考金标准的构成

本 Skill 不预置正式案例答案。金标准由平台固定案例与运行记录共同构成：

- 输入哈希（论文、模板、配置、脚本）；
- 页级金标准 = `deck_plan.json` 的 claim/bullets/figure_refs + `evidence_map.json` 的 locator；
- 结构金标准 = `inheritance_report.json` 的 layout/master/placeholder 关系；
- 渲染金标准 = `export_report.json` 的页数/哈希 + `render/*.png`。

因此任何人可用相同输入复跑并逐项 diff，而不是依赖文字自述。
