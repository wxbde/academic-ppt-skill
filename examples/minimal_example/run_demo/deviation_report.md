# 逐页偏差与复核记录

- 总体状态：**pass**
- PPTX：`C:\Users\21718\.workbuddy\skills\academic-ppt-adapter\examples\minimal_example\run_demo\deck.pptx`
- 自检：76/76 项通过
- 导出：ok，导出器 powerpoint_com

## 逐页来源与偏差

| 页 | 类型 | 主张 | 来源定位 | 图号 | 不可追溯数值 |
|---|---|---|---|---|---|
| 1 | cover | 基于固定科研材料的证据可追溯汇报 | 无 | - | - |
| 2 | outline | 汇报沿研究问题 → 方法 → 结果 → 限制四个环节展开 | p1/b1、p1/b3、p1/b4 | - | - |
| 3 | question | 本文研究有限样本条件下表格结构识别的稳定性问题。我们提出一种轻量对齐方法，并在公开数据集上验 | p1/b1、p1/b2 | - | - |
| 4 | methods | 本文提出一种轻量对齐方法。该方法使用行列位置嵌入作为初始表示，并通过局部上下文模块修正合并单 | p1/b3 | - | - |
| 5 | results | [图1] 在公开数据集上，本文方法的结构准确率达到 91.4%，比基线方法提升 8.3%。单 | p1/b4 | 图1 | - |
| 6 | limitations | 本文方法的局限在于对跨页表格的处理仍不充分，且在极小样本条件下提升有限。未来工作将探索更通用 | p1/b6、p1/b6 | - | - |
| 7 | conclusion | 综合结果，本研究围绕以下问题给出答案：本文研究有限样本条件下表格结构识别的稳定性问题。我们提 | p1/b1、p1/b4 | - | - |

## 自检失败项

- 无

## 生成阶段回退与替代

- p1 `stencil_unavailable`：模板中没有可识别的 cover 模具页，回退到版式新建
- p1 `body_placeholder_missing`：使用规则定位文本框替代正文占位符
- p2 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p2 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p2 `page_number_placeholder_missing`：按规则位置添加页码文本框
- p3 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p3 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p3 `page_number_placeholder_missing`：按规则位置添加页码文本框
- p4 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p4 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p4 `page_number_placeholder_missing`：按规则位置添加页码文本框
- p5 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p5 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p5 `page_number_placeholder_missing`：按规则位置添加页码文本框
- p6 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p6 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p6 `page_number_placeholder_missing`：按规则位置添加页码文本框
- p7 `stencil_unavailable`：模板中没有可识别的 content 模具页，回退到版式新建
- p7 `footer_placeholder_missing`：按规则位置添加页脚文本框
- p7 `page_number_placeholder_missing`：按规则位置添加页码文本框

## 抽取与汇报不确定性

- 页级主张仅做截断，未改写事实；所有原文见 sources.quote。

## 导出告警

- 无

## 复跑提示

1. 按 README 的安装步骤准备 python-pptx / Pillow 与导出器。
2. 使用 `run_pipeline.py` 以相同输入与配置重跑，比对 version_log.json 中的输入哈希。
3. 打开 deck.pptx 检查母版/版式继承；打开 render/*.png 与 PDF 逐页比对。
