# MindGraph 认知图示调研与研发工作区

本工作区统筹 MindGraph 平台面向 K-12 与高阶思维教学的多类认知图示深度调研、文献档案与工程代码：

## 目录总览

```text
mind-main/                             # 外层调研与工作区仓（https://github.com/qdezgjb/mind）
├── README.md                          # 本文件：工作区总索引
├── AGENTS.md                          # Agent 开发与双仓自动同步规范
├── concept_map_research/              # 诺瓦克层级概念图（Novak Concept Map）完整调研与评测归档
│   ├── README.md                      # 概念图调研总览与五阶段路线图
│   ├── docs/                          # 01–11 理论、布局、开源调研、CmapTools、自动评分与50次评测报告
│   ├── examples/                      # 权威正反例原图、样例目录与 JSON 原型
│   ├── references/                    # Novak/Cañas/Vossen/Zhai 权威 PDF 原文与文献矩阵
│   └── eval_50_runs/                  # K-12 50 次连续生成实测图片与报告素材
├── causal_loop_diagram_research/      # 因果循环图（Causal Loop Diagram, CLD）完整调研与研发蓝图
│   ├── README.md                      # 因果循环图调研总览与 M1–M5 路线图
│   ├── docs/                          # 01–07 定义与理论、建构与系统基模、评测与自动评分、Schema/布局、AI文献、软件/开源、MindGraph方案
│   ├── examples/                      # 标准因果循环图 JSON 原型（含多回路、极性、延迟与系统基模）
│   └── references/                    # 系统动力学与 LLM-CLD 核心参考文献清单
└── MindGraph/                         # 独立 Git 源码仓（已由外层 .gitignore 忽略）
                                       # - origin: https://github.com/lycosa9527/MindGraph.git（官方主仓）
                                       # - mine:   https://github.com/qdezgjb/MindGraph.git（个人备份/双设备同步仓）
```

## 快速导航

- **诺瓦克层级概念图调研库**：见 [`concept_map_research/README.md`](concept_map_research/README.md)
- **因果循环图（CLD）调研库**：见 [`causal_loop_diagram_research/README.md`](causal_loop_diagram_research/README.md)
