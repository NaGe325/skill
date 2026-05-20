---
name: budget-analysis
description: |
  E-commerce 权益托管预算分析助手 — 诊断 GMV 达成 / 归因权益贡献 / 拆解漏斗效率 / 给出加码建议。
  连接 ODPS 取数 → 跑公式 → 输出 markdown 报告。

  【何时触发此 Skill】（即使用户没明说"预算分析"也要触发）：
  - 触发短语："分析预算"、"预算够不够"、"要不要加码"、"加多少预算"、"追 GAP"、
    "GMV 达成"、"达成率"、"为什么没达成"、"增量 ROI"、"权益 ROI"、"红包 ROI"、
    "消费券效果"、"品类券贡献"、"权益贡献"、"渗透率"、"曝光不够"、"领取率低"、
    "转化率低"、"哪个权益最有效"、"加码方向"、"出报告"、"做诊断"、"对照组"、
    "发券组"、"显著性"
  - 任何涉及权益托管、预算追加、GMV 归因、ROI 决策、运营追 GAP 的场景

  【不要触发的场景】：
  - 用户只是要写 SQL、查表、排查 SQL 报错 → 走 ohc-odps-sql-assistant
  - 仅做大盘数据查询、不涉及预算决策 → 走通用查询助手

  【致命兜底——必须用此 Skill】：
  增量 ROI 必须用「发 vs 不发」口径，不是算法内部桶间对比；
  发券组和对照组样本量不等时必须归一化到人均再投射，不能直接相减；
  权益层级（Base + 叠加）不能简单相加，必须乘叠加系数。
  普通 LLM 不知道这套业务口径，本 Skill 用 references/业务公式.md 兜底。

  【依赖】：
  本 Skill 复用 ohc-odps-sql-assistant 的「ODPS 通用约束」和「表说明文档」，
  不重复造轮子。详见 references/同事约束引用.md。
---

# Budget Analysis · 权益托管预算分析

> **设计哲学**（对齐 `ohc-odps-sql-assistant`）：拒绝平铺，走向分层与符号化。
> 每条信息 100% 可找回、可恢复。SKILL.md 只放高层导航，细节下钻到 references/。

---

## 核心架构：L0-L3 分层

```mermaid
graph TB
  subgraph 高层符号层 L2-L3
    A[SKILL.md · 流程画布与路由]
  end
  subgraph 中层结构层 L1
    B[业务公式.md · 公式 1-16]
    C[阈值与口径.md · 判定线]
    D[调控杠杆.md · 算法/工程动作]
    E[troubleshooting.md · 经验路由]
  end
  subgraph 底层原文层 L0
    F[同事 SKILL · 通用约束.md]
    G[同事 SKILL · table_docs/*.md]
    H[scripts/data_source/ · 取数工具]
    I[sql/odps/*.sql · SQL 模板]
  end
  A --> B --> F
  A --> C
  A --> D
  A --> E
  A --> H --> I
  A --> G
```

---

## 第 1 步：场景路由

```mermaid
graph TD
  U[用户问题] --> R{意图}
  R -->|"达成率/进度/差距"| L1[L1 目标达成层]
  R -->|"哪个权益更优/ROI/归因"| L2[L2 策略贡献层]
  R -->|"曝光/领取/转化/笔单价"| L3[L3 动作效率层]
  R -->|"要不要加码/加多少"| ALL[全链路诊断]
  R -->|"为什么没达成"| ALL
  L1 --> EX[执行 query_odps + analyzer + report]
  L2 --> EX
  L3 --> EX
  ALL --> EX
```

| 层级 | 关注 | 公式索引 | 推荐查询模板 |
|------|------|---------|------------|
| L1 目标达成 | 是否要加码 | 公式 1–5 | `L1_gmv_achievement` |
| L2 策略贡献 | 加码方向 / 工具 ROI | 公式 6–11 | `L2_strategy_attribution` + `L2_incremental_roi` |
| L3 动作效率 | 异常环节定位 | 公式 12–16 | `L3_funnel_breakdown` |

> 完整公式见 [references/业务公式.md](references/业务公式.md)。

---

## 第 2 步：致命陷阱（L1 关键事实，必须常驻上下文）

```mermaid
graph LR
  A[增量 ROI 计算] --> B{对照组样本量}
  B -->|n_treatment ≈ n_control| C[直接相减 OK]
  B -->|n_treatment ≠ n_control| D["必须归一化:<br/>mean1 - mean2 × n_treatment"]
  E[权益层级] --> F{Base 层 + 叠加层?}
  F -->|不能简单相加| G[乘叠加系数 0.85]
  H[品类券] --> I[平台不出资, 单独标识]
```

**致命错误**：

```python
# 错：样本不等时直接减 → ROI 严重失真
incremental_gmv = guided_gmv - control_gmv

# 对：归一化到人均再投射到 treatment 人群
incremental_gmv = (guided_gmv/n_treatment - control_gmv/n_control) × n_treatment
```

详见 [references/业务公式.md §L2](references/业务公式.md)。

**ODPS 增量表 / 全量表致命陷阱**：复用同事 SKILL 的兜底，不在此重复。
见 [references/同事约束引用.md](references/同事约束引用.md)。

---

## 第 3 步：执行流程

```
Budget Analysis Progress:
- [ ] Step 1: 收集输入（biz_date / target_gmv / consumed_budget）
- [ ] Step 2: 取数（通过 data_source 跑 L1/L2/L3 模板）
- [ ] Step 3: 计算（scripts/budget_analyzer.py）
- [ ] Step 4: 渲染报告（scripts/generate_report.py）
- [ ] Step 5: 给出加码建议 + 落地参数
```

### Step 1 · 必需输入

| 参数 | 含义 | 来源 |
|------|------|------|
| `biz_date` | 截止日期 yyyymmdd | T-1 |
| `cycle_start` / `cycle_end` | 周期起止 | 当月 1 号 / 末日 |
| `target_gmv` | 目标 GMV（元） | 用户输入 |
| `consumed_budget` | 累计预算消耗（元） | 用户输入 |

**未提供必填项时必须问，不要瞎跑。**

### Step 2 · 取数（通用 data_source 工具）

```mermaid
graph LR
  A[业务调用方] --> B[get_data_source name=odps]
  B --> C{凭证检查}
  C -->|有 ODPS env| D[ODPS Adapter]
  C -->|无凭证| E[DRY-RUN 渲染 SQL]
  C -->|测试场景| F[CSV Mock]
  D --> G[执行 → list dict]
  E --> H[打印 SQL]
  F --> G
```

调用方式：

```python
from scripts.data_source import get_data_source
ds = get_data_source("odps")          # 工厂方法
rows = ds.run_template(
    "L1_gmv_achievement",
    biz_date="20240115",
    cycle_start="20240101",
)
```

或 CLI：

```bash
python scripts/data_source/odps.py \
    --template L1_gmv_achievement \
    --param biz_date=20240115 --param cycle_start=20240101 \
    --output /tmp/L1.json
```

凭证走环境变量（`ODPS_ACCESS_ID/KEY/PROJECT/ENDPOINT`），细节见
[references/同事约束引用.md](references/同事约束引用.md)。

### Step 3 · 计算

```bash
python scripts/budget_analyzer.py \
    --l1 /tmp/L1.json --l2 /tmp/L2.json --l3 /tmp/L3.json \
    --target-gmv 100000000 --consumed-budget 3000000 \
    --biz-date 20240115 --cycle-start 20240101 --cycle-end 20240131 \
    --output /tmp/analysis.json
```

阈值在 `scripts/budget_analyzer.py::THRESHOLDS` 集中配置。

### Step 4 · 渲染报告

```bash
python scripts/generate_report.py --analysis /tmp/analysis.json --output ./reports/budget_${biz_date}.md
```

### Step 5 · 给运营落地建议

输出顺序固定：**结论 → 数据 → 动作 → 风险**。

| 输出区块 | 内容 |
|----------|------|
| 结论 | 是否加码、加多少、加在哪 |
| 数据 | L1/L2/L3 关键指标表 |
| 动作 | 折扣/张数/门槛具体参数 + 生效时效 |
| 风险 | Z 值显著性 / 预算约束 / 对照组样本是否够 |

调控参数与生效时效详见 [references/调控杠杆.md](references/调控杠杆.md)。

---

## 第 4 步：经验检索与记录

**任务前**：读 [references/troubleshooting.md](references/troubleshooting.md) 底部索引表，按优先级匹配：

1. **精确匹配** → 直接套用方案
2. **类型匹配** → 同类问题（如都是显著性相关、都是叠加系数相关）
3. **模式匹配** → 相似业务场景

匹配命中后在输出标注 `📌 经验匹配: [P级-node_id]`。

**任务后**：新坑按路由规则沉淀：

| 优先级 | 触发条件 | 落点 |
|--------|----------|------|
| P0 致命 | 决策方向反了 / 数字错一个量级 | troubleshooting.md L2 索引 |
| P1 常见 | 重复出现 2 次以上的口径误用 | troubleshooting.md L1 原子库 |
| P2 业务规则 | 发现未文档化的业务约束 | references/阈值与口径.md |
| P3 工具技巧 | 脚本/SQL 优化经验 | scripts/ 内联注释 |

---

## 第 5 步：边界与限制

| 不能做 | 必须问 |
|--------|--------|
| 直接调整线上预算/参数（只给建议） | 用户没给 `target_gmv` / `consumed_budget` |
| 跨周期预测未来数据 | 用户问"加多少"但没说目标 GMV |
| 没对照组数据时计算增量 ROI（回退到引导 GMV 口径） | 想分人群分析但没指定人群 |

---

## 辅助资源

- 公式与口径 → [references/业务公式.md](references/业务公式.md)
- 判定阈值 → [references/阈值与口径.md](references/阈值与口径.md)
- 调控参数 → [references/调控杠杆.md](references/调控杠杆.md)
- 同事约束 → [references/同事约束引用.md](references/同事约束引用.md)
- 经验路由 → [references/troubleshooting.md](references/troubleshooting.md)
- 取数工具 → [scripts/data_source/](scripts/data_source/)
- SQL 模板 → [sql/odps/](sql/odps/)
