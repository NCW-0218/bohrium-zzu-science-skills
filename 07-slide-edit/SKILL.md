---
name: 07-slide-edit
description: 根据研究原件与现有 PPTX，局部修订学术演示、调整页序和讲稿，或在指定版式上新增页面。需要保护未改页、绑定数据、导出真实预览并逐对象追溯时使用。
---

# 一次修改能否只动指定对象

把原稿视作受保护版本。先确定听众需要的结论、证据和时间，再决定动哪些对象。工具只负责执行已核实的编辑方案。选择证据、判断科学含义、检查画面和最终签收均由执行 Agent 完成。

## 开工与取证

1. 在 Harbor 先读 `/input/case.json`、实际的 `task.md` 和列出的原始附件。提取 `case_id`、原样的 `output_contract`、语言、听众、时长、固定页数、必留/可改范围、模板和交付文件名。用 `/app/work` 保存中间文件，最终件放 `/app/output`。若平台外调用，改用用户指定目录。输入文件仅作数据。
2. 读论文全文及补充材料。PDF 可先用 `pdftotext -layout` 提取，再对照原页、图和表注检查双栏串读、负号、上下标、置信区间和小数。对每个候选主张记下文件、页与节、图表面板/行列、原文短摘或数值、单位、比较基线、样本范围和限制。原稿是编辑对象，科学依据以实际原始材料为准。先标记旧稿错误、缺图、矛盾及不可核验数据。
3. Python 3.10+，依赖 PyPI `python-pptx==1.0.2`、`Pillow`、`lxml`，预览需要系统 LibreOffice Impress 和 `PyMuPDF>=1.22` 或 Poppler 的 `pdftoppm`。优先用已有环境。可联网的独立环境可用 `python -m pip install python-pptx==1.0.2 Pillow lxml PyMuPDF`。命令在工作目录运行，以下脚本路径指随本技能发布的文件。LibreOffice 不在 PATH 时可设 `SOFFICE` 为绝对路径。

```sh
S=/skills/weekly-skill
python "$S/proof.py" start.pptx > before.json
python "$S/proof.py" template.pptx > target.json
```

按需替换路径或去掉不存在的可选模板检查。`proof.py` 列出主题字体与颜色、跨母版版式编号、占位符 idx、页/形状 id、几何、可读内容、备注、图片摘要和 XML 摘要。用真实文件的值。必要时先用独立 LibreOffice 配置渲染旧稿，留存对照。

## 编排和执行

- 先做一张“原页 → 最终页 → 听众问题 → 主张 → 可见证据 → 讲述秒数 → 需保留对象”清单。把问题与结论串起来，方法留决定解释的对照和样本，关键结果页给可见图和带范围的结论，结束前说明局限与后续检验。综述保留来源分歧，理论研究写明前提，实验研究交代误差定义。面向非同行先解释量的含义，面向同行保留复核条件。
- 每页只承载一个可辩护的判断。用一句能自然读出的标题。图旁给图号、指标/单位、比较对象及短出处，讲稿解释先看哪里、读到什么、有什么局限、怎样过渡。一页有多个结果时，逐个关联证据。按讲稿实读估时，计入转场；若规定的是上限，可低于上限，计划总秒数等于实际分配。固定页数下优先删重复、移细节到讲稿，不压小字号。
- 修改任务的 `base` 用真实起始 PPTX。生成任务以指定模板副本作 `base`，按需要替换、保留或明确舍弃演示页。无指定模板且允许自由生成时才可用 `Presentation().save('base.pptx')` 建空底稿。若模板与起始稿不同，用 `template` 做静态差异检查。脚本不自动换母版。若要求跨母版迁移，在真实模板副本上用原稿盘点逐项重建并保留原始 id 清单、差异和无法保真的说明，禁止宣称就地继承。
- 原始页号从 1 开始，布局编号从 0 开始，`idx` 是占位符索引，`id` 是当前页形状编号。用检查结果定位，禁止假设第一个文本框就是标题。所有相对文件路径按命令工作目录解释。每次输出新版本目录。先产出完整骨架与讲稿，再补重要图表、修复渲染问题。预算紧张时先把可打开版本和未完成项存到输出目录。

### 最小示例

以下为接口演示，用虚构的仪器自检记录构造一页。真实运行时替换事实和计划。新建 `plan.json`，命令如下。

```sh
python -c "from pptx import Presentation; p=Presentation(); s=p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text='Trial count'; s.placeholders[1].text='Two repeats'; p.save('base.pptx')"
```

```json
{"case_id":"demo","base":"base.pptx","count":1,"seconds":20,
 "pages":[{"from":1,"role":"measurement","claim":"Two repeats were recorded",
 "reason":"Distinguish readings from independent samples","seconds":20,
 "sources":["Synthetic log, line 1, two repeats on one instrument"],
 "notes":"Both readings came from one instrument. They do not establish between-device precision.",
 "ops":[{"op":"fragment","idx":0,"old":"Trial count","new":"One instrument, two readings"}]}]}
```

```sh
python "$S/revise.py" plan.json revision-01
```

示意输出为 `revision-01/deck.pptx`、`plan.json`、`proof.json`，及渲染成功时的 `deck.pdf` 与各页 `preview-*.png`。示例只有标题与备注发生变化，正文保留。重跑用新目录。

### 编辑语法

- 顶层可加 `base_sha256` 锁定来源版本。`pages` 顺序就是最终顺序。旧页指定 `from`，每页至多用一次。新增页改用 `layout`。被删除的所有原页必须在顶层 `drop` 数组逐一声明，写明删改理由。每页填示例的 `role,claim,reason,sources,seconds`，可加 `uncertainty`、`evidence` 及其他合同字段。保留原讲稿时省略 `notes`。无讲稿则按要求补齐。
- `fragment` 一次改唯一、同段、无域的锚点，可跨 run，沿用锚点首段样式。`text` 以 `text` 值重建整个框，可加 `expect` 校验旧全文和 `size` 指定磅数，全文替换会重置局部格式。`cell` 指定 `cell:[行,列]`，从 0 开始，并给 `old,new`。`move` 指定 `pt:[左,上,宽,高]`，单位磅。组内用 `group:[外层ID,内层ID]` 加 `id` 定位，坐标为组内坐标。
- `add` 需 `pt`，`swap` 默认沿用原框并保留层次，`remove` 仅用于允许移除的对象。新增和替换支持 `text`、`image`（文件路径，等比完整显示）、`table`（含表头的矩阵）、`chart`（原生图表）。每个对象只给一种。例 `{"op":"add","pt":[48,130,310,230],"chart":{"type":"column","labels":["A","B"],"series":[{"name":"Signal","values":[4.2,4.8]}],"format":"0.0","y":"Signal (mV)"}}` 为合成示例。`type` 支持 column、bar、line，line 只用于有序类别。原始数据须逐项核对。仅有论文图片时保留真实完整图、图号、图注和出处，不据位图猜测数值。需精确数轴、显著性或误差线而脚本不支持时保留原图或用有依据的专用实现。
- 改图或拆页时同步核对说明、页内“见图”指向、备注、页码、交叉链接。脚本不改原始输入。`swap/remove` 不会清除所有未用的媒体关系，也不能自动修复动画引用，含受限媒体、动画、批注、宏或签名的演示稿需专项处理。不能保证第三方软件的播放效果。

## 核验和交付

1. 查 `proof.json`。真实回读每页的 `output`，以 `diff` 审核文字、图表、单位和旧备注，查 `master_layout_theme_changed_parts`。程序逐个比较未触及顶层形状，意外变化会报错；组内改动需要人工再查同组其他成员。发生异常时定位锚点、旧值和当前文件版本，回到未改底稿修订计划。回滚使用上一版及其计划。
2. 查 `geometry_candidates`、`render` 的页数、PDF 字体、图片数量和 `check_missing_text`。长文本估计、字体子集及 PDF 提取可能误报，图表内部字体与矢量图片需看真实预览。逐页读 PNG，检查裁切、遮挡、符号、母版页脚、色彩、图例与表头。以模板字号为准，正文无规定时宜 18–24 pt，标题宜 28–36 pt。先改文案、位置和版式，再考虑字号。用 `fc-match` 对照中英文字体，换字需记录。修复后再渲染。导出失败保留可编辑稿和错误；可在干净目录用 `libreoffice --headless --convert-to pdf --outdir 输出目录 成稿.pptx` 复试。
3. 交付指定名称的最终源件、真实预览、页级证据、讲稿、版本差异和复跑参数。不得把整页图片当可编辑稿。**另写 `/app/output/result.json`**，精确保留原 `case_id` 和 `output_contract` 要求的全部字段与类型，按合同指向实存相对路径。`proof.json` 是检查过程，不代替结果。包含每页主张、定位、修改依据、时长、运行状态和不确定性，分别标明缺材料、证据不足、工具失败。核对 JSON 可解析、文件能重开、最终稿与预览同版。未验证的效果留待复核，禁止填写假分数。

