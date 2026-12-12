# 科研绘图与学术演示

[玻尔 AI 产品周赛 · 郑州大学分站第二期](https://play.bohrium.com/station/zzu/p2) 的九个独立 Agent Skills。每个目录都可以单独取用，包含操作说明、实际脚本和示例。图表保留来源映射，演示保留可编辑对象和排练所需的讲者备注。

| 作品 | 用途 | 入口 |
| --- | --- | --- |
| [01 科研示意图](01-relation-atlas/) | 在分层 SVG 中区分包含、并列、依赖与时序 | [调用示例](01-relation-atlas/SKILL.md) |
| [02 科研数据图表](02-data-figure/) | 由源表绘图，按图元逆向核对原数值与单位 | [调用示例](02-data-figure/SKILL.md) |
| [03 生物机制与通路图](03-pathway-map/) | 从已有文献区分关系、方向、区室与证据强度 | [调用示例](03-pathway-map/SKILL.md) |
| [04 实验装置与技术路线](04-apparatus-route/) | 检查端口方向，分离材料流与步骤顺序 | [调用示例](04-apparatus-route/SKILL.md) |
| [05 图形摘要](05-graphical-abstract/) | 将研究问题、方法、证据和边界放在同一画面 | [调用示例](05-graphical-abstract/SKILL.md) |
| [06 论文转学术 PPT](06-paper-to-talk/) | 对照论文原页、图版与引文，在指定母版上重组汇报 | [调用示例](06-paper-to-talk/SKILL.md) |
| [07 学术 PPT 生成与编辑](07-slide-edit/) | 局部修改既有演示并复核未改对象 | [调用示例](07-slide-edit/SKILL.md) |
| [08 学术汇报内容组织](08-evidence-brief/) | 依听众选择主张和前提，分配时间并准备答问 | [调用示例](08-evidence-brief/SKILL.md) |
| [09 PPT 模板与格式适配](09-master-fit/) | 在目标母版与版式间迁移内容，核验几何和渲染结果 | [调用示例](09-master-fit/SKILL.md) |

## 本地试用

下载项目，将所需的完整子目录交给支持 SKILL.md 的 Agent。每个子目录的 SKILL.md 说明对应的 Python 依赖、输入格式、调用方法与异常处理，SUBMISSION.md 记录设计取舍和本地检查。脚本可直接在命令行调用。以第 06 题的合成材料为例，先准备 Python 3.10+ 及 LibreOffice Impress，然后运行

```sh
cd 06-paper-to-talk
python -m pip install python-pptx==1.0.2 PyMuPDF Pillow
python paper.py build sample.json demo
```

打开 demo/talk.pptx 和导出的 PDF，对照 evidence.json 检查原生表格、备注及来源。示例数据均用于演示接口，正式使用时请改用有权处理的原始材料。脚本的几何检查、数值检查与文字命中只提供复核线索，科学判断仍需逐条回到来源。
