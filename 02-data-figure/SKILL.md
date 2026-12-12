---
name: 02-data-figure
description: 从实际源表生成、核查和局部修订科研数据图。适用柱图、点线图、散点、热图、多面板和已有 SVG 的返修，按图元反查表格原值，交付可编辑 SVG、PNG、PDF 与证据记录。
---

# 从原数据到图元，再从图元回到原数据

## 先读材料并明确修改边界

1. 在评测环境读 `/input/case.json`、`task.md` 和所有被引用的原文件。列明 `case_id`、`output_contract` 原字段、目标文件名、图型、尺寸、语言、必须保留的图元与改动清单。用指定目录 `/app/work` 工作，在 `/app/output` 先存可用的阶段成果，核实后更新。在桌面使用用户给的路径。下文 `S` 是本 SKILL.md 所在目录，Harbor 默认 `/skills/weekly-skill`。
2. 核对实验对象、面板、条件、单位前缀、时间点、分母、重复层级、误差定义和 n 的来源。把源表、原图、正文和补充材料各自的版本、定位与冲突列出。以题目指定的实际数据为准。先看表头、缺测、重复键、极值及文件尾，再逐列核对。不可把排序编号当作时间或把样本值与组均值混画。只复现材料明确给出的统计量；未注明误差类型时保留点估计并注明缺口。不要新造显著性、零值、单位、额外样本或插值。
3. **先判断是否指定起始图**。要求修改既有图时，保存原文件及哈希，按下文“保留源件”操作。需要新图时优先用下方脚本。若数据只在 PDF 表或正文中，逐格复核原页，转录为带 `locator` 列的 UTF-8 表，保留页、表、行、列、最初文本、单位转换式与原件 SHA-256。低置信 OCR 另列，图中留缺口。数值无法可靠提取时交付可核实部分并说明限制。

## 可运行示例（仅为合成接口样例）

在单独的工作目录运行。正式任务改用实际材料，路径按执行目录解析。

```sh
S=/skills/weekly-skill
cat > film.csv <<'EOF'
sample,gain,se,ref,n
A,3.20,0.30,2,5
B,-1.10,0.20,0,4
C,2.60,0.10,1,5
EOF
cat > film.json <<'EOF'
{
  "file":"film.csv","kind":"bar","x":"sample","xlabel":"Film","ylabel":"Gain (dB)",
  "axis_source":"Synthetic lab note 1",
  "series":[
    {"label":"Observed","y":"gain","error":"se","error_type":"SE","n":"n","color":"#00796F"},
    {"label":"Reference","y":"ref"}
  ],
  "labels":true,"title":"Film gain relative to input"
}
EOF
python -B "$S/figure.py" film.json v1
echo '{"/series/0/color":"#21529F"}' > change.json
python -B "$S/figure.py" v1.recipe.json v2 --edit change.json --before v1.audit.json
```

示例输出为 `v2.svg`、`v2.pdf`、`v2.png`、`v2.recipe.json` 和 `v2.audit.json`。例如 SVG 的 `panel-1-series-1-row-3` 对应第三条记录 B 的 gain，原值 −1.10，SE 为 0.20。`elements` 可反查位置、原值和上下界，`cell_to_ids` 从源格定位显示它的图元。`revision` 比较元素记录与上版来源哈希。补丁按 JSON 指针对已有字段赋值，数组从零开始，使用新前缀留存版本。

## 画法与配置

- `file` 支持 UTF-8 CSV/TSV（可给 `sep`、`encoding`）、XLSX（必填 `sheet`，只读缓存值）、JSON 对象数组（`keys` 为依次进入的键或下标列表）。`header` 是从 1 开始的记录号，默认 1；CSV 引号内的换行仍算一条记录。JSON 数组记录从 0 开始。`origin` 可注明原位置，`locator` 指定每行的定位字段。`axis_source` 填轴标题、单位、缩放和样本条件的出处。
- `series` 的每项以 `y` 绑定一列，可用 `"where":{"group":"treated"}` 筛选长表。图例和数据标记共用系列定义。`n`、`error` 填列名，后者为非负对称偏差；绝对上下界用 `low` 与 `high`。同时给 `error_type` 如原文的 `95% CI`。用 `show_n:true` 明示各点样本量或在 `note` 写清统一 n 和误差定义。`labels:true` 显示数值，`format` 如 `.2f` 仅用于显示。保持有效位数和正负号。
- `bar` 用于可比较的离散量，保留零线，使用 `hatch` 配合色彩。`scatter` 保留重复 x，`line` 按数值 x 排序，类别轴可设 `categorical:true`、`order` 字符串列表。只连接有依据的连续序列，缺测列在 `missing`，线在空值处断开。若整条预期记录缺失，先核实采样网格再显式写入空记录。点线可设 `marker`、`ms`、`ls`。`xscale`、`yscale` 默认 linear，log 仅接受正值。`xlim`、`ylim` 不得剪掉误差端点。
- `heatmap` 用 x 类别作列，每个系列一行，需 `color_label` 含单位。连续量用顺序色图，有证据支持的中心值才用对称分歧色图。设置 `cmap` 与 `clim:[最小,最大]`。灰底缺测时在 `note` 解释，跨面板同量同色阶。多个 `panels` 对象逐个覆盖顶层配置，`cols` 控制列数，标题中写子图编号。不同图型可共用脚本，比较对象应保持同序同色和可比轴域。
- 画布用 `size_mm:[宽,高]`，`dpi` 默认 300，`font` 为已安装字体族，`fontsize` 单位 pt。调 `rotation`、`legend_gap`、`legend_cols`、`heading`、`note` 调整标注。默认白底 RGB，PNG 可能带全不透明 alpha。CMYK、指定 ICC、透明底和特殊期刊格式需按要求另行转换并回查，不能仅更改扩展名。需箱线图、特殊拟合、数千密集图元或复杂版面时，在工作目录复制脚本针对任务改写，保留原始索引与反查。无原始分位数或指定算法时不要拼凑箱体。

## 保留源件

- 有原绘图程序与数据时先复现再改局部配置。脚本重建只能标为重建；明确要求改原 SVG 时，逐项检查原 XML 中的 id、坐标系、组、裁剪和图例。对已有命名节点，可用 `python -B "$S/amend.py" v1.svg edit.json revised --dpi 300`。示例 `edit.json` 为 `[{"id":"panel-1-series-1-legend","field":"text","from":"Observed (SE)","to":"Measured (SE)"}]`。文本要与子级 text 或 tspan 完全相同；也能改 `fill`、`stroke`、`font-size` 和几何属性。每项默认精确匹配一次，多处须明示 `expect`。仅适用静态、自包含的矢量源。修改前后保存 SVG、真实导出件和 `.edit.json`。无 id 时在副本上给已核实的对象加 id，记录与原路径的对应。
- 样式改动同时检查图例和系列。若数值改变，按原坐标映射更新所有相关位置、误差线和标签并逐一验数。外部 SVG 的补丁报告仅验证结构和匹配数。脚本不会自动证明科学正确性。遇到混合图、外部资源、嵌入数据表或其他原生格式，使用可保留图层和来源的对应编辑器，无法无损修改则附原件、改动范围和限制。诚实标出机器修改、人工确认和待核实部分。

## 交付前的核验

1. 打开 `.audit.json` 看 `issues`、`warnings`、`missing`、`possible_collisions` 和 `svg_probe`。后者重新解析导出的点位置、柱顶、格心和误差端点，按轴变换回算 SVG 坐标并查配色。偏差大于 0.02 pt 或缺失 id 要排查。它能发现导出偏差，无法发现选错原表。对极值、负数、首尾点和每个面板独立查原表，核对图例颜色、形状、单位、分组、n、轴域与图注。核实原始行数和绘制数、筛选数、缺测数可对账。
2. 实际查看 PNG、PDF 和 SVG，检查边界、遮挡、字体、字形、图案、缩印对比、色彩模式、分辨率和期刊尺寸。检查 PDF 页数、嵌入字体与 SVG 可选文字，必要时用 `pdffonts` 等复核。碰撞报告基于包围框，有假阳性也可能漏掉图文遮挡。调整后重跑。证明已查看的内容，不能声称人工验收。
3. 将源件、可编辑 SVG、PNG、PDF、配置、可重跑脚本、修改记录和映射按任务要求交付。记录执行目录、材料路径、依赖、文件哈希及命令。受限材料只保留定位和版本。写 `/app/output/result.json`，逐字段遵从原 `output_contract` 及其类型，包含原 `case_id`、实际结果文件、证据、运行状态、不确定性、改动及检查结果。额外字段受限时另附报告。区分缺材料、证据不足、软件失败，未完成项给出补救方式。禁止提交示例结果。

版本 1.0。`figure.py`、`proof.py`、`amend.py` 是同目录原创资源。在可安装环境用 `python -m pip install "matplotlib>=3.7" "Pillow>=9"`，Python 3.10+。按需安装 `openpyxl`、`PyMuPDF`，或使用系统 Poppler 查 PDF。外部 SVG 优先 Inkscape 1.x，其次 CairoSVG 2.x（依赖系统 Cairo），MuPDF 仅供检查，可能改变字体、填充图案和标记。中文可从系统字体包安装 Noto Sans CJK SC，`fc-list :lang=zh` 核查。评测时优先用预装工具，缺依赖时保留能生成的材料和明确诊断。
