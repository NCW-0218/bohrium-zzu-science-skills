---
name: 06-paper-to-talk
description: 把完整论文和指定模板转成可讲解、能按页核对图表与原句的学术演示。用于论文分享、答辩、文献汇报，支持原图定位、可编辑表格、讲者备注与渲染核验。
---

# 从论文建立页级证据链

将听众散场时应能复述的一句话作为主线。把结论拆成待验证的问题、比较设计、结果、边界，回到全文逐条找材料。按听众和规定时长决定取舍。若有冲突，以任务原件为准。

## 操作

1. 设好 K（下文）。对每份原文运行 `python "$K/paper.py" index paper.pdf /app/work/reading`。逐页查看 p*.txt、对应图片和 map.json 的章节、表图提及及边界线索。跨页表要看续页表头和脚注，双栏要核阅读顺序。命中 Fig. 的句子可能只是引用，图必须定位到**实际图版页**。图片区域提示不包含全部矢量图。遇旋转页、扫描页、公式或符号混淆，对照页图，必要时先裁成独立图再嵌入。对补充材料单独建索引。
2. 建证据表，把每个数字连同分母、比较组、量纲、时间窗口、置信区间及图注条件一起记录。区分本研究、引用的先前结果、作者解释和你的推断。摘要与正文不一致则列出两处，检查修订和图注；仍不明的降格表述。相关性不能改成干预效果，未见显著差异不能改写成等效。缺图时只说材料直接支持的观察。
3. 在 /app/work 写 plan.json，仿照 sample.json，逐条替换案例、原始来源、模板与内容。count 含所有规定页，required_roles 列问题、设计、结果与边界等本次需要的角色，pages[].roles 可合并。图页先给一句结论，在备注中安排“看哪个轴和对照、差异多大、还不能说明什么、下页为何必要”。为每页另加 seconds，合计不超过可讲时间，留出提问时间。标题页可标文章短名、作者与出处，勿虚构署名。
4. `python "$K/paper.py" audit /app/work/plan.json /app/work/check`。traceability.json 给出未找到的摘录、页码冲突、图版缺来源、遗漏角色。摘录只做空白与 Unicode 归一核对，不能代替语义复核。把读图结论、单位与符号同原文逐项核验，记录不确定性。
5. `python "$K/paper.py" build /app/work/plan.json /app/output`。审阅下列文件，按要求补完 result.json。

## 最小调用示例

本目录 sample.md 为虚构课堂材料。运行 `python "$K/paper.py" build "$K/sample.json" demo`。示例输出为两页 talk.pptx，第 2 页含可编辑的读数表，另有 evidence.json、traceability.json、talk.pdf 和逐页 PNG。示例故意不用专用模板，会提示复核默认主题。正式运行替换所有示例路径和数值。

## 文件、版式与运行环境

- 在竞赛环境先通读 `/input/case.json`、实际的 `task.md`、所列原始材料和模板。提取原 case_id、必交文件名、硬约束和 output_contract（保持字段、类型、语言与枚举）。本目录 K 为 `/skills/weekly-skill`，独立使用时 K 为 SKILL.md 所在目录。中间文件写 /app/work，成品写 /app/output，每版在新子目录测试，最终只留选定一版。首轮先保存真实进度，再完善预览和核验。
- Python 3.10+。优先使用环境已有包。需要安装时可用 `python -m pip install python-pptx==1.0.2 PyMuPDF Pillow`。LibreOffice Impress 的 soffice 或 libreoffice 用于导出，缺少 PyMuPDF 时可用 Poppler 的 pdftotext、pdftoppm 手工补做抽取和预览。用 fc-match 和 PDF 字体清单确认实际字形。缺字体优先用模板兼容字体，如可用的 Noto Sans CJK SC，记录替代。不要在线上传材料。图像型 PDF 须逐页看图，必要时用已装 OCR 并对照核正。
- `python "$K/deck.py" inspect template.pptx` 列出画布、母版下所有布局的连续零基序号、占位符与装饰区。实际使用指定的 template 路径与 layout 序号。支持标准 PPTX 模板，沿用页尺寸、母版、标题样式与背景，重建示例页，正文采用可编辑对象。绝不把必须原位编辑的起始稿作为可清空的模板。若要求保留原页，在副本上逐页改 runs、表格、图片与备注，比较其余形状和布局关系，调用 deck.export 导出。POTX 先在副本转换，核对母版。专有动画、宏、嵌入对象和多栏复杂版式需额外逐件复核。
- 所有相对路径从计划 JSON 所在目录解析。页上 claim 是一句可检验主张，points 是支撑短语，notes 是实际说法，limit 写适用范围。sources 数组每项含 file、从 1 起的物理 page、短定位 ref 与原文短摘 quote。ref 含论文短名及章节/图号/表号，区分印刷页码。每个断言和每个图元可另加 source_ids 或 bindings 字段，原样保存在 evidence.json。无独立页码的文本按第 1 页加段落定位。
- 表格用 table 二维数组（含表头和单位）与 caption。图片用 `"figure":{"file":"paper.pdf","page":3,"clip":[55,100,540,345],"caption":"…"}`，裁框是 PDF 左上原点的点坐标，替换为实测值，也可用本地 PNG/JPEG。保持纵横比，不截去轴、单位、负号、比例尺或分面标签。精确给出图号及哪些来自原图、重绘或示意。原图作为可替换图，文字和表格保持原生；要求可编辑图表时按源数据另建原生图表，禁止肉眼推值。
- 每页可覆盖 layout、body 与 citation_box。后两者为画布比例 [左,上,宽,高]，避开标题、校徽、固定页脚。全局 font 与 ink（六位 RGB）可覆盖正文字体和色彩。模板要求正文占位符、固定字号、特殊布局或双图对齐时据实修改工作副本脚本，勿以默认设置覆盖。过密先删重复表述或转入备注。

## 交付检查

1. 重新打开 talk.pptx，核对页数顺序、可编辑文字和表格、讲者备注、母版布局、图片及引文。对照 evidence.json 中的原文件摘要、定位、数值提醒、字体和 review，逐页看真实 PDF 或 page-*.png，检查遮挡、裁切、替换字形、页脚、标题折行和缩略图可读性。自动检查仅能提示部分问题。更改计划后重建并抽查相邻页。
2. 在 /app/output 按合同命名文件，写入最终 result.json。逐项填全原 output_contract 及 case_id，附源文件和预览相对路径、页级证据、修改记录、版本和未决事项。依据真实核验结果给出状态。区分材料缺失、科学上无法判定和工具执行失败，禁止把 review 或 partial 自动升级为通过。失败时留下可恢复的源文件、日志和具体受影响页。不得把样例输入、工作目录缓存或过期预览混进最终交付。
