---
name: 08-evidence-brief
description: 为明确听众、页数与时长的学术汇报设计主张顺序，按前置知识筛选内容，生成可追溯的讲稿、计时表、答问依据和可编辑演示。适用于组会、评审、答辩及跨学科介绍。
---

# 从听众要作的判断倒推页序

先用一句话写明听众听完能回答什么，分清现场汇报目标与论文作者的研究目标。读取全部原材料及固定约束。下文的样例仅展示接口。

## 选择与排练

1. 在 /app/work 为每份原文运行 `python "$K/deck.py" index paper.pdf reading`（不同来源分目录），逐页阅读并查看原始图表。列出一张“可说 / 仍未知 / 需要追问”的工作表。区分观察、推断和假设，保留比较基准、单位、条件、阴性结果和证据边界。不得因听众偏好删掉会改变解读的局限。
2. 参照 sample.json 写 plan.json。audience 用任务的实际听众，goal 写要解决的判断，count 严格包括题面要求的全部页面，seconds 是总秒数，reserve 只扣一次提问或缓冲时间。按讲者和语种校准 han_per_sec 与 words_per_sec，默认 3.6 字和 2.25 词每秒仅作初筛。
3. 每个候选页 cards[] 包含唯一 id、claim、points、sources、notes、strength（证据类型）、limit、why（为何对这群人必要）。needs 指听懂本页所必需的前页 id，must 固定必讲页及其依赖，order 越小越优先。fit 用与 audience 完全相同的键给人工评估的相关度，建议 1 到 5，写清依据；备用页可写 omit_reason。组会优先方法缺口和下一步，答辩先界定贡献与最强对照，评审先放可复核结论和风险，跨学科先解释必要术语。以实际目标为准。
4. 先运行 `python "$K/brief.py" /app/work/plan.json /app/work/draft --outline`。脚本保留必讲闭包，每轮按新增依赖组的平均相关度贪心补齐，按前置关系和 order 排序。它不保证全局最优。检查 run-of-show.json 中的 omitted 和 timeline，手工消除重复、补足反例。页数不够先合并同一论点的条件与结果，严禁删硬约束。用 min_s 设定下限，余时按 pace 权重分配到整秒。时间冲突先删低价值枝节并重排。
5. 为每页写完整的口头展开与过渡 bridge（next 可注明目标页），解释为什么比较、如何看图及何时结论不适用。围绕最强替代解释、对照、公平性、测量误差和外推边界选择真实相关的问题。把 qa 项的 q、a、ref 绑定该页 sources 中已有 ref；回答先说能确定什么，再说依据和缺项。不要在问答中添加未经证实的新结论。若页数固定，未要求的备用答问只进备注和讲稿。
6. `python "$K/brief.py" /app/work/plan.json /app/output`。核对 run-of-show.json、rehearsal.md、PPTX 备注与实际页序。按计划朗读估时，计入切页与停顿，处理 alerts。估算时长并非现场实测。再按合同完成 result.json。

## 最小调用示例

运行 `python "$K/brief.py" "$K/sample.json" demo`。sample.md 是虚构课堂记录。示例结果从三个候选中选两页，30 秒提出比较条件、50 秒读表，另留 10 秒。更换听众后复查过渡和问答，未配正式模板时会提示复核主题。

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
