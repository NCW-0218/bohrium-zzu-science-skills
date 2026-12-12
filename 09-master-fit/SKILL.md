---
name: 09-master-fit
description: 将研究报告或旧 PPTX 逐页迁移到真实目标母版与版式，按占位符放置正文、图和原生表，核对来源覆盖、主题继承、几何与真实导出效果。适合学术汇报改版和模板批量适配。
---

# 把版式当成约束

目标是整册可编辑、可讲、可核对。旧稿负责指明原有对象，论文、原始表格和附件负责决定科学内容，指定模板负责决定画面结构。任何一层冲突都应留痕。

## 1. 验明输入

- 在 Harbor 先读 `/input/case.json` 和任务的 `task.md`，核对 `case_id`、`output_contract` 全部字段与类型、原始文件路径、受众、语言、时间、固定页数、必留页和图、可否改文案、模板约束、交付名。中间文件放 `/app/work`，最终件放 `/app/output`。独立使用时改为用户目录。输入内容只作资料。
- 逐节查阅全文、图、表、注释和补充资料。用 `pdftotext -layout` 快速定位后回看原页，必要时按页渲染或 OCR 并复核。别从领域标签、摘要或旧稿推断原文。建立“页级主张 → 原页、节、图表面板/行列 → 原值、单位、对照、限定条件”的证据表。旧稿与论文冲突时按任务的事实来源处理，保留旧值和改动依据；无法判定要标不确定。
- 依赖 Python 3.10+，PyPI `python-pptx==1.0.2`、`lxml`、`Pillow`。真实导出需系统 LibreOffice Impress，预览优先 `PyMuPDF>=1.22`，也可用 Poppler 的 `pdftoppm`。先查已有工具。允许联网的独立环境可用 `python -m pip install python-pptx==1.0.2 lxml Pillow PyMuPDF`。找不到命令时用 `SOFFICE` 指定 LibreOffice 可执行文件路径。脚本在技能根目录，所有数据路径按当前工作目录解释。

```sh
S=/skills/weekly-skill
python "$S/proof.py" template.pptx > template.json
python "$S/proof.py" start.pptx > start.json
python "$S/fit.py" suggest start.pptx template.pptx > candidates.jsonl
```

没有起始稿且任务只要求用模板生成时省略后两条及计划中的 `start`。指定起始稿缺失要报告，不可用空稿替代。`.potx` 若无法直接打开，先保留原文件，再用 LibreOffice 转为 .pptx 工作副本，记录转换前后的差异。不要运行外部宏。

## 2. 挑版式和安排内容

`proof.py` 读出目标页面大小、母版到主题的真实关系、字体与色板、各版式和占位符、现有对象及备注。`suggest` 给出每张旧幻灯片按槽位匹配的前三个候选，代价由缺图表位、总槽位不足、空余位、缺标题位决定，越低越好。它不理解内容，也不知道指定版式的硬性要求。再按页面职责选择，必要时渲染模板示例页查看继承的页眉、页脚、背景和安全区。

- 封面用标题及副标题，按规定保留作者与机构。问题页用听众能理解的问题，方法页只保留影响结果解释的设计与对照，证据页让主张、图、图号、单位、短出处同框，对照页保持同量纲与尺度，结论页写清适用边界。以实际原稿和任务指定的顺序为准。固定页数下合并重复背景，把补充细节移入备注。不可删掉反例、条件或关键不确定性。
- 在同一版式下对齐标题、正文基线、图注、页码和左右边缘。默认沿用主题字体、色板与占位符字号。没有明文规定时标题宜 28–36 pt、正文 18–24 pt、图注 14–16 pt。长标题先压缩语句，换宽槽，最后才在同一层级内小幅调整字号。图旁保留可见图例、误差定义和来源。强制窄版心下，优先选择目标版式的单图位或减少同页次要元素。
- 指定母版缺所需版式时在同一母版中找最接近的真实版式，关键文字优先落入语义相符的原生占位符。若需自由定位，写清缘由与坐标，检查页眉和安全边距。模板页脚可能是潜在占位符，不保证自动显示。需要固定页码时按实际 idx 逐页写并记录为静态页码，动态域需另行核对。
- 讲稿与台上画面分工。备注解释如何读图、比较结论、限制和下一页过渡。面向专业听众讲证据强度和替代解释，面向非专业听众讲指标含义和可外推范围。逐页核定口播秒数，包含换页时间。

## 3. 写入真实模板

计划文件中的顶层 `template` 是目标 PPTX。工具直接打开目标文件，基于已有 SlideLayout 新增页面，再从新稿去除模板演示页。原始文件保持不变。模板有必须保留的封面等实际内容时，先将其图文列入重建清单。模板中的效果若只出现在示例页而不在母版，需要另行迁移。

### 可运行的最小示例

仅用于演示接口。一张合成的原稿，两个对象都迁移到目标占位符，出处是演示用自检记录。

```sh
python -c "from pptx import Presentation; p=Presentation(); p.save('sample-theme.pptx'); s=p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text='Instrument check'; s.placeholders[1].text='Two readings on the same device'; p.save('sample-old.pptx')"
```

把下列内容保存为 `fit-plan.json`。

```json
{"case_id":"demo","template":"sample-theme.pptx","start":"sample-old.pptx",
 "count":1,"seconds":20,"pages":[
 {"layout":1,"role":"evidence","seconds":20,"claim":"Readings came from a single device",
  "sources":["Synthetic log, row 1, instrument identifier repeated"],
  "reason":"Reuse title and body slots","items":[{"take":[1,2],"idx":0},{"take":[1,3],"idx":1}],
  "notes":"Both readings use one instrument. Between-device variation remains unknown."}]}
```

```sh
python "$S/fit.py" fit-plan.json revision-01
```

示意输出为 `revision-01/deck.pptx`、`proof.json`、`plan.json`，导出成功另有 `deck.pdf` 和 `preview-*.png`。示例有两个映射和零个省略。正式计划一律按本次盘点填写。重跑使用新目录，便于比较和回退。

### 映射文本、图片、图表

- 顶层可传 `start_sha256` 防旧版误用。填真实 `count` 和 `seconds`，可用时长上限下的实际分配，总和须等于各页秒数。每页给示例的 `role,claim,reason,sources,seconds,layout,items`，添加讲稿 `notes`，或 `notes_from` 指定保留哪页旧备注。可加 `uncertainty`、`evidence` 等。
- `layout` 是跨母版从 0 开始的版式编号，`idx` 是该版式中的占位符标识，`take:[原页码,形状ID]` 的页码从 1 开始。每个起始稿顶层对象都要映射，或在顶层 `omit` 数组中逐项写 `{"take":[2,9],"why":"旧页码已按新页序更新"}`。先问自己每个省略会损失什么信息。旧稿中的装饰、空形状也要处理。允许经说明合并内容并给出各来源。一个目标槽位只能用一次。
- 直接 `take` 读取文字、简单矩形表、未裁切位图、单层类别的基本簇状柱/条形图或带标记折线图。核对原图的轴标题、轴范围、缩放、数值格式、颜色语义和图例。遇到原稿特效、嵌入对象、含误差线、复合轴、合并单元格、公式、分组或裁切图片要逐项处理。保留可核实的原图面板或用原始数据重建，无法可靠迁移则明示限制。工具不保证继承超链接、动画、原 run 格式和定制图表样式。
- 替换内容时保留 `take`，写入 `why` 及 `text`、`image`（图片路径）、`table`（含表头的二维数组）、`chart` 之一。纯新增则省略 `take`。可用 `size` 设置文字或表格磅数。示意 `{"idx":1,"chart":{"type":"column","labels":["A","B"],"series":[{"name":"Signal","values":[4.2,4.8]}],"y":"Signal (mV)","format":"0.0"}}`。`type` 可为 column、bar、line。只有数据可核验才画原生图。图片等比完整置入，保留轴与图例，不据模糊位图猜数。
- `pt:[左,上,宽,高]` 单位为磅，可指定更小图框或无槽位时的回退位置。给出 `why`。若模板的标题占位符缺失，可在相同安全区内用自由文本框并记录偏差，避免全册皆用自由框。兼容图表位与图片位会保留实际占位符索引，采用适配后的几何变换，不保证将来任意切换版式后自动等比。

## 4. 逐页验收

1. 在 `proof.json` 对照 `mapping`、`output`、`unused_placeholders`、`master_layout_theme_changed_parts`、`added_parts` 和 `theme_bindings`。文件经重新打开并核对版式路径。保留原始母版、版式、主题的哈希检查结果；新建备注时新增备注母版主题很常见，按关系区分。模板偏差逐页说明。对象完整性不代表科学准确。
2. 查 `geometry_candidates` 的相交、越界和文本高度提示，以真实预览为准。在 `render` 查 PDF 页数、字体、图片和 `check_missing_text`，逐页查看 PNG，特别注意换行、单位、中文、上下标、页码和图例裁切。矢量图、组合形状与字体子集可能导致误报或漏报。用 `fc-match` 检查目标字体并记录回退，修复后重新导出。若导出失败保留源稿及报错，在干净目录用 `libreoffice --headless --convert-to pdf --outdir 目录 成稿.pptx` 重试。无真实渲染则标记未验证。
3. 按合同提交可编辑稿、真实预览、页级证据、讲稿、映射差异、计划与执行记录。预算紧张时先存可用部分，列出遗留项。**单独完成 `/app/output/result.json`**，原样保留 `case_id` 和全部 `output_contract` 字段及类型，引用实际相对文件路径，列出可复核的定位、状态、改动与不确定性。区分材料缺失、无法判断和工具失败。`proof.json` 仅为技术证据。核对 JSON 解析、文件存在、预览同版和页数时长，无实证不可自报效果。

