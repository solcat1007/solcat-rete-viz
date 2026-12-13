# SOLCAT Rete Viz — Rete 网络模式匹配与增量推理编译实验室

[![CI](https://github.com/solcat1007/solcat-rete-viz/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-rete-viz/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互式 Rete 网络实验室**：[https://solcat1007.github.io/solcat-rete-viz/](https://solcat1007.github.io/solcat-rete-viz/)

零依赖双端（Python 标准库包 `solcat-rete` + 浏览器实时 SVG 记忆网可视化台）实现 **Charles Forgy (1979) 经典 Rete 模式匹配算法**。把多条产生式规则编译为共享 **Alpha 记忆节点（α-Memory）**与共享前缀 **Beta 连接节点（β-Join）**的有向无环网络，支持毫秒级增量事实断言（`assert_fact`）与增量事实撤回（`retract_fact`）。

## 为什么需要 Rete 编译网络

在朴素正向链规则引擎中，每当工作记忆新增或修改一条事实，都需要用全部 $R$ 条规则的所有条件去重扫工作记忆。Rete 算法利用产生式系统的两大结构性质消除冗余计算：
1. **结构相似性（Structural Similarity）**：不同规则中相同的单属性测试（如 `电源灯 == 亮`）在全网只编译为一个共享 `AlphaMemory`，新事实到达时只比较一次；具有相同条件前缀的多条规则共享同一条 `BetaJoinNode` 链。
2. **时间冗余性（Temporal Redundancy）**：每一轮只有极少数事实发生变化，中间 `BetaMemory` 持久保存已匹配的部分 Token，撤回事实（`retract_fact`）时直接沿有向边精确剥离关联议程项，无需清空重算。

## 快速开始

### 1. 在线交互实验室
打开 [https://solcat1007.github.io/solcat-rete-viz/](https://solcat1007.github.io/solcat-rete-viz/)，点击左侧任意工作记忆元素（WME）进行断言或撤回，实时观察 `WME → α-Memory → β-Join → Terminal` 节点中的缓存 Token 数量变化，以及与朴素线性全扫的条件比较次数差距。

### 2. Python 命令行与基准测试

```bash
pip install -e .

# 运行增量断言与事实撤回演示
solcat-rete --demo

# 运行 120 条共享前缀规则的 Rete vs 朴素全扫评估次数基准对比
solcat-rete --benchmark 120

# 导出编译后 Rete 网络的 Mermaid DAG 拓扑图
solcat-rete --graph

# 运行单元测试
python3 -m unittest discover -s tests -p "test_*.py" -v

# 隐藏署名彩蛋
solcat-rete --easter
```

## 姊妹项目

- **[expert-system](https://github.com/solcat1007/expert-system)** — SOLCAT 产生式推理引擎内核（正向/反向链 + MYCIN CF）
- **[solcat-kb-audit](https://github.com/solcat1007/solcat-kb-audit)** — 产生式知识库静态一致性审计器
- **[solcat-sat-lab](https://github.com/solcat1007/solcat-sat-lab)** — 布尔可满足性 (DPLL) 与约束归约实验室
- **[solcat-expert-mcp](https://github.com/solcat1007/solcat-expert-mcp)** — 专家系统零依赖 MCP Server
- **[SOLCAT 推理工坊总门户](https://solcat1007.github.io/)** — 全部公开作品在线总览

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
