---
name: 05-graphical-abstract
description: 依据原论文、数据表和图稿创建或修订单页 Graphical Abstract。将研究问题、方法、核心证据和有条件结论排成可编辑矢量摘要，追踪实体、关系、数值、证据出处、修改范围及真实导出件。
---

# 把一条研究发现压缩为一页可查证的图

## 读原件，选择主线

- 在评测环境先读 `/input/case.json`、`task.md` 和它们引用的全部原始资料，核对实际论文、图注、数据表、补充材料与起始图。记录 `case_id`、`output_contract`、指定尺寸、文字语言、受众、必备内容、禁止变动的对象及最终文件名。以内容和原件为依据，错误的文件标签不能充当证据。用 `/app/work` 工作，及早保存可核实的阶段成果到 `/app/output`。日常使用按用户路径执行。`S` 是本 SKILL.md 所在目录。
- 从最有支撑的结果倒推构图。先写一句“在何对象与条件中，采用何方法，相对什么参照，观察到什么，适用边界在哪”。用问题作标题，方法画成 2–4 个可辨认对象或真实空间分区，主体突出一项关键比较或机制关系，结论保留条件及限制。删去不影响解释的步骤，任务明确要求保留的实体、对照和证据例外。次级数字和术语解释可进图注或附表。
- 为问题、对象、关系、图例、关键数字和结论各记来源文件、页/图/表/行、原文短引或图上位置、证据角色、直接观察或作者推断。辨别同名对象、缩写、方向、空间内外、物种、尺度、剂量与时间窗。核实误差定义、比较基准、分母、单位和符号。正文与图注冲突时列出两处证据，暂不画确定关系。相关关系使用无向连线，机制推测使用明确标注的虚线。未报告数值时画定性结果，不能给示意形状赋予定量含义。
- 明确要求编辑已有文件时优先执行下文“基于原件修订”，保留修改前后交付物。生成新图时按下面的接口创建真实输入配置，运行后查看渲染并迭代。正式任务不得交样例。

## 最小调用示例（完全合成）

在空工作目录中运行，按执行目录解析数据路径。

```sh
S=/skills/weekly-skill
cat > note.txt <<'EOF'
One synthetic run compared gain across three films using the same sensor.
The measured gain was highest for film A.
EOF
cat > film.csv <<'EOF'
sample,gain,se,ref,n
A,3.20,0.30,2,5
B,-1.10,0.20,0,4
C,2.60,0.10,1,5
EOF
cat > brief.json <<'EOF'
{
 "question":{"text":"How does measured gain differ across films?","ref":"m"},
 "sources":{
   "m":{"file":"note.txt","locator":"line 1","quote":"three films using the same sensor"},
   "d":{"file":"film.csv","locator":"records 2–4, gain in dB, se field = SE"}
 },
 "method":{
   "nodes":[
     {"id":"films","at":[0.15,0.58],"text":"Films\nA, B, C","ref":"m","shape":"oval","size":[0.28,0.4]},
     {"id":"device","at":[0.5,0.58],"text":"One\nsensor","ref":"m","size":[0.24,0.32]},
     {"id":"gain","at":[0.855,0.58],"text":"Gain\n(dB)","ref":"d","fill":"#D9ECEB","size":[0.23,0.32]}
   ],
   "edges":[
     {"id":"measure","from":"films","to":"device","kind":"step","ref":"m"},
     {"id":"read","from":"device","to":"gain","kind":"step","ref":"d"}
   ],
   "captions":[{"id":"scope","at":[0.50,0.165],"text":"Identical sensor in one run","ref":"m"}]
 },
 "result":{"axis":"Gain (dB)","ref":"d","values":[
   {"id":"A","label":"A","row":2,"column":"gain","label_column":"sample","ref":"d"},
   {"id":"B","label":"B","row":3,"column":"gain","label_column":"sample","ref":"d"},
   {"id":"C","label":"C","row":4,"column":"gain","label_column":"sample","ref":"d"}
 ]},
 "conclusion":{"text":"Film A showed the highest gain in this run.","refs":["m","d"]}
}
EOF
python -B "$S/abstract.py" brief.json visual
echo '{"/method/nodes/2/fill":"#F5E8DA"}' > rev.json
python -B "$S/abstract.py" visual.recipe.json visual2 --before visual.audit.json --edit rev.json
```

示例输出为 `visual2.svg`、`visual2.pdf`、`visual2.png`、`visual2.recipe.json` 和 `visual2.audit.json`。例如 `result-B` 记录表中第三条记录 −1.10 dB。第二版只改方法面板末节点底色。补丁用 JSON 指针替换已有字段，数组从零开始。用不同前缀，保留历史版本。

## 用实际材料配置视觉语法

- `sources` 键为自定义短码。如 `{"file":"paper.pdf","locator":"p. 4, Fig. 2b","quote":"…"}`。`locator` 要写到能重新找到证据。可附 `role`、`uncertainty`、`interpretation`。`quote` 可选，文本匹配只验证引文出现，不证明推论或图形关系。PDF 会调用 `pdftotext` 并记录命中页，扫描图需实际查看原页。未命中或命中位置不同必须查清。`ref` 指向一个来源，跨来源文字可给 `refs` 列表。数据点须有单个原始出处。
- `method` 及定性 `result` 共用布局语法。每面板坐标均从左下角 (0,0) 到右上角 (1,1)。`nodes` 的 `at` 为中心、`size` 为宽高，`shape` 可选 round、rect、oval、diamond。`fill` 和 `edge` 指定底色与轮廓。`regions` 在底层标出组织、尺度或区室，使用相同坐标并给出 `size`。同类同色，重要区别再加形状和文字。`captions` 可写条件、尺度说明和图例。主体与图例不得相互遮挡，图像缺少真实标定时标注示意，禁止伪造比例尺。
- `edges` 的 `from` 和 `to` 填同面板节点 id。`step` 仅表示流程，`activation` 为激活箭头，`inhibition` 为抑制平头，`transport` 为转运，`exchange` 为双向，`binding` 为无向实线，`association` 为无向虚线，`hypothesis` 为带箭头虚线。若只是无方向的推测，使用无向虚线和明确文字。用 `bend` 控制弯曲。用 `text` 配合 `at` 定义边旁标签，多个线型用 `captions` 做显式图例。对每条箭头按起点、动作、终点复述，回查原文。
- 定量 `result.values` 直接从 CSV 的 `row`、`column` 读取。表头算第 1 条记录，`label_column` 可自动核对分组。制表符在来源加 `"sep":"\t"`。从正文或图注转录时用 `value` 代替列和记录号，给出精确出处并复核原值。`low` 和 `high` 是绝对端点，配合 `result.error_type` 标明含义。`axis` 必须写清测量量和单位。`range` 需覆盖零线、观测值和两端，`format` 仅控制显示位数。`color` 可单独控制每组，突出色要有依据。默认第一项突出，若各组等权请显式设相同色。数值过多、单位不一致或截断轴会误导时改用有证据支持的其他编码，复杂图型在工作区复制脚本扩展并保留映射。
- 设 `lang:"zh"` 切换中文栏目，`headings` 可改三处栏名。`size_mm` 默认 [180,94]，宽高比低于 1.28 自动改为上下排。`fontsize` 单位 pt，`font` 为字体族，`dpi` 默认 300。长标签手动用 `\n` 断行。`result.box` 可调小图在整页的 [左,底,宽,高] 比例。特殊长宽比应按实际渲染调布局与边距，不能拉伸成稿。

## 基于原件修订

- 若原图为 SVG，先检查对象树、文本节点、引用、画布和锁定元素。复制原件，在真实 id 上执行目标修改，避免重画无关对象。示例命令 `python -B "$S/amend.py" visual.svg changes.json revised --dpi 300`，其中 `changes.json` 为 `[{"id":"method-gain","field":"fill","from":"#d9eceb","to":"#f5e8da"}]`。`field` 支持 text、fill、stroke、font-size、坐标和路径等。每项按精确旧值替换，默认命中一次，多处须明示 `expect`。无 id 时在工作副本的核实节点上补 id 并保存路径对照。
- `amend.py` 仅处理独立静态矢量图，输出 SVG、PDF、PNG 和 `.edit.json`。保留 id 不能证明科学含义没变，需对照源件核对未改区域、内容和版式。混合媒体或专用格式应回原生对象、数据或生成代码修改。无法无损修改时保留原件和差异清单，重建图需明确标明。
- 有 recipe 的版本可直接用 `--edit` 和 `--before` 比较内容。`revision` 按记录比较变动、保留、增加或移除的 id，`edits` 记旧值与新值。若改动科学主张，必须同步更新出处、图例与图注，重新检查因果强度。

## 交付自查

1. 检查 `.audit.json` 的 `elements`、`source_to_ids`、`evidence` 和 `issues`。从图中最重要的比较、方向和每个数字反查资料，再从任务必备项目正查图元。未展示的次要内容记录取舍理由。检查条件、对象、比较基准、误差和单位能否独立看懂。把需要人工确认的歧义单列。
2. 实际查看单页 PDF、PNG 及可编辑 SVG，检查缩小后阅读顺序、字体、数值标注、换行、对比、箭头触点、边界、留白和图例与实体一致。包围框只筛查可能的文字碰撞。查 `svg` 可选文字、`pdf` 字体嵌入、`png` 像素/模式/DPI。默认白底 RGB 系列，若须 CMYK、ICC 或其他导出需另行转换并核实。修正后重新导出，保留可用版本。缺材料、无法判断和软件失败分类记录。
3. 按合同命名交付 SVG、PNG、PDF、版本配置、可复跑脚本、来源与修改记录。将原 `case_id` 和 `output_contract` 全部字段以原结构、类型写入 `/app/output/result.json`，填写实际文件、证据、状态、不确定性、变更和检查结果。受限字段另附报告。记录实际命令、工作目录和依赖。不得把自动检查当作人工验收或效果评测。

版本 1.0。`abstract.py`、`proof.py`、`amend.py` 为同目录原创资源。Python 3.10+，可安装时运行 `python -m pip install "matplotlib>=3.7" "Pillow>=9"`。按需安装 PyMuPDF 或用 Poppler 的 pdffonts 查字体。外部 SVG 优先 Inkscape 1.x，其次 CairoSVG 2.x 和系统 Cairo，MuPDF 仅用于预览，可能改变图案、字体和标记。中文使用系统可用字体如 Noto Sans CJK SC，`fc-list :lang=zh` 核对。评测时优先用预装工具，依赖不足应记录可完成部分与补救步骤。
