---
name: agile-strategic
slug: agile-strategic
displayName: 敏捷战略层（愿景+架构+ADR）
description: |
  当用户说"写愿景""产品目标""电梯演讲""定位""使命""红线""价值观""画架构图""C4""技术选型""ADR""架构决策""容器图""技术约束"或 using-agile 路由到此，且项目已有 agile-docs/ 时触发。
agent_created: true
version: 7.0.0
dependencies:
  - skill: using-agile
    reason: 提供初始化骨架
---

# 敏捷战略层 (Agile Strategic)

## 0. 前置条件

| 条件 | 缺失时路由 |
|------|-----------|
| `agile-docs/` 目录存在 | → using-agile 初始化 |
| `agile-docs/DOD.md` 存在 | → using-agile 补 DoD 模板 |

前置条件缺失才回退；齐备时直接从 §2 / §3 开始，不必先经 `using-agile` 做状态检测。

## 1. 定位

本技能是战略层一体化技能，**每个产出阶段前先过决策问询**，分三阶段产出：

| 阶段 | 产出 | 前置问询 | 模板 |
|------|------|----------|------|
| 阶段 0 | （无文件） | 决策问询（§2.0） | `using-agile/references/probing-protocol.md` |
| 阶段 A | `agile-docs/VISION.md` | 阶段 0 完成 | `references/vision-template.md` |
| 阶段 B | `agile-docs/ARCHITECTURE.md` + `agile-docs/ADR.md`（派生 `ADR-ACTIVE.md`） | 选型裁决（§3.1） | `references/c4-adr.md` |

**阶段必须分别完成**：决策点问完 → 才产出；阶段 A 写完 `VISION.md` 必须停下询问，**禁止跨阶段顺手写架构**。

**决策用选择题问**（问询纪律见 `using-agile/references/probing-protocol.md`）：只把真决策（定位/原则/红线/指标/选型）喂给用户，事实先读对话传入的项目画像与已有文档。

**全局设计只在产品中枢维护**：已有需求文档（PRD / 轻量功能说明）保留并作为需求输入，不用 Backlog 或执行记录替代；C4 与 ADR 仍面向整个产品，各仓执行任务按需读取全局设计，不各自改写。面向用户的 UI 项目可选维护 `agile-docs/UI_GLOSSARY.md`（模板见 `using-agile/references/ui-glossary-template.md`），统一术语与页面文案，不把单页展示裁决塞进 ADR。

## 2. 阶段 A：写 VISION.md

### 2.0 决策问询（写前必跑）

> ⚠️ **启动问询前先过 §6 写前战略门禁**：若检测到多份矛盾输入或与现有 VISION / 已有需求文档 / ADR 冲突，立即停下生成 `STRATEGY_CONFLICT.md`（模板见 `using-agile/references/strategy-conflict-template.md`），不进入问询。若该文件已存在（如 using-agile 已生成）→ **跳过不重复生成，仅引用**。

问询纪律按 `using-agile/references/probing-protocol.md`。本技能事实源：先读**对话中传入的项目画像**（来自 `using-agile` 初始化）或已有 `agile-docs/VISION.md`「项目画像」+ 已有需求文档（路径见画像登记）+ 已存在的 ADR/Backlog，再按 §2.1 决策点清单逐项问。已有需求文档已界定的范围/规则不重问，只问缺口；待写内容与已有需求文档矛盾走 §6 写前战略门禁。

**变更快速响应**：若是「需求变了」触发的更新而非首次产出，先按 `using-agile/references/change-matrix.md §二` 分级——L1 措辞就地改、L2 只重问受影响维度、L3 才走完整问询。**禁止每次更新都整层重问。**

### 2.1 决策点清单（每项 = 选择题 + 推荐方向）

逐项问询，每项 = 决策点 + 候选选项方向 + 追问触发 + 兜底（用户明确跳过 → 标 `{待确认}` 并进文末汇总）：

| # | 决策点 | 候选选项方向（结合实际填，给推荐 + 理由） | 追问触发 | 兜底（用户不决时） |
|---|--------|------------------------------------------|----------|--------------------|
| 1 | 电梯演讲三要素 | 根据项目画像拟 2 版定位供选；推荐与画像最契合的一版 | 目标用户是"所有人"或不做项为空 → 追问"第一批付费/重度用户是谁？最容易跑偏去做的一件事？" | 用推荐版，标 agent 推荐 |
| 2 | 核心用户画像 | 从电梯演讲推导 2 版画像草稿供选 | 画像无场景支撑 → 追问"他在什么情境下打开产品？现在用什么替代方案？" | 用推导草稿，标 agent 推断 |
| 3 | 定位声明 | 选项：A 终稿（不可逆，变更视为 L3，走完整问询 + 变更传播评估）/ B 探索中 | 用户说终稿但与前面答案矛盾 → 指出矛盾请裁决 | 默认「探索中」 |
| 4 | 使命与愿景 | 从电梯演讲提炼 2 句供选/确认 | 空泛（"让世界更好"）→ 追问"删掉产品用户失去什么？" | 用提炼句，标 agent 推断 |
| 5 | 核心原则 | 给 3 组常见对立原则供勾选（如"交付速度优先于完美架构"） | 原则无 trade-off → 追问"为了它你愿牺牲什么？" | 按勾选落盘，标用户给出 |
| 6 | 战略红线 | 从"不做什么"扩写表格草稿供确认 | 红线与电梯演讲"不做什么"矛盾 → 指出请裁决 | 用草稿，标 agent 推断 |
| 7 | 只做清单 | 按核心价值关联度排序，建议砍到 3 项供选 | 清单 >3 项或含无关项 → 逐项问"这件不做首版会怎样？" | 按推荐砍到 3 项 |
| 8 | 成功指标 | 给同类产品参考区间供选（如注册 ≥500/周活 ≥150） | 数值无依据 → 追问"500 基于什么？获客渠道撑得起吗？" | 用参考区间，标 agent 推荐 |

逐项确认（或明确跳过）后，才进入产出。

### 2.2 产出

**只写入 `agile-docs/VISION.md` 一个文档**，使用 `references/vision-template.md` 模板：
- 顶部带机读基线行 `> 基线日期：YYYY-MM-DD`（每次方向/红线/原则变更时同步更新）
- 内置 `## 项目画像` 表（项目名称 / 一句话定位 / 项目类型 / 团队人数与技能栈 / 代码基础 / 已有 PRD/需求文档）
- 严禁写入实现机制（框架/类/SQL/表结构）
- 关键决策（定位/核心原则/战略红线/成功指标）落盘时标注来源：`（来源：用户给出 / agent 推断 / agent 推荐待确认）`

### 2.3 阶段 A 写完即停（硬约束，结构化审阅）

写完即停：按 `using-agile/references/probing-protocol.md §四` 结构化审阅（重点列：定位 / 核心原则 / 战略红线 / 成功指标 × 来源）。面向用户的 UI 项目可同步提示可选建 `agile-docs/UI_GLOSSARY.md`（见 `using-agile/references/ui-glossary-template.md`）。**停下等用户明确"继续阶段 B"才进入 §3**——禁止跨阶段。

**跳层兜底**：若用户要求跳过阶段 B 直接去 Backlog，提示"战略层架构未完成会让 T-NNN 缺少 ADR 关联，届时由 agile-backlog 按门禁 ① 拦截"。尊重用户选择。

## 3. 阶段 B：写 ARCHITECTURE.md + ADR.md

### 3.1 选型裁决流程（写前必跑，四步）

姿态同 §2.1（`using-agile/references/probing-protocol.md §一`）：以架构师身份主持选型讨论，用选择题问。

**步骤 1 — 约束采集**（缺什么问什么）：
- 先读 `agile-docs/VISION.md`「项目画像」（项目类型/团队技能栈/代码基础）+ 已有需求文档（若存在）中的范围与非功能约束，已有的不重复问；
- 补问缺失项：运维能力（谁运维、能否维护中间件）/ 数据规模预估 / 预算（云服务还是自建）/ 已有基础设施。

**步骤 2 — 系统边界与容器划分（agent 拟草图，用户确认/调整）**：
- 据 VISION 核心用户 + 已有需求文档 + 步骤 1 约束，先拟 Level 1 系统上下文与 Level 2 容器划分草图，用选择题供用户确认或调整；
- 只把真歧义喂给用户（如"待建系统是否含独立管理后台？"），已能从 VISION / 已有需求文档 / 选型推导的事实不重问。

**步骤 3 — 必答话题清单**（缺失探测）：逐项检查，用户未提及的主动问"本项目需要吗？"，**不许静默默认，也不许推断为不需要**：

| 话题 | 未提及时的提问示例 |
|------|--------------------|
| 数据存储 | "主数据存哪？关系型还是文档型？" |
| 缓存 | "有高频读场景吗？需要独立缓存层还是进程内缓存够用？" |
| 认证授权 | "谁登录？需要角色权限吗？自建还是接第三方？" |
| 部署形态 | "单体还是微服务？部到哪（云/自建/容器）？" |
| 消息与异步 | "有需要解耦/削峰的场景吗？" |
| 可观测性 | "日志/监控/告警用什么方案？" |
| 搜索 | "有全文检索需求吗？数据库 LIKE 够不够？" |

用户明确答"不需要"或跳过 → 记录结论（不需要也是决策）；分轮提问遵守节流约束。

**步骤 4 — 逐项对比与裁决**（每项需要选型的话题逐一走完，才许写 ADR）：
1. 给 **2-3 个候选 + 权衡对比表**（留在对话中，**不进 ADR**，产物去向见 `references/c4-adr.md §四`）；
2. 给出**基于步骤 1 约束的明确推荐**及理由；
3. 用户选择与约束矛盾时**必须质疑**，用户坚持则尊重并在 ADR 背景中如实记录；
4. 用户说"你看着办" → 按推荐执行，ADR 状态标 `Proposed` 并注"agent 推荐，待用户确认"；
5. 用户裁决后，先过 `references/c4-adr.md §三` 准入闸门（「跨仓/跨模块一致性 + 改错代价」），达标才写入 ADR；不稳定探索讨论中禁止起草 `Accepted` ADR。

**架构预判瓶颈** → 仅在 `ARCHITECTURE.md` 末尾标注；后续由 `agile-backlog` 判定转 `R-NNN`（风险）还是 `T-NNN`（**本层不创建条目**）。

### 3.2 产出（两个源文件 + 一个派生视图）

#### 文件 1：`ARCHITECTURE.md`
- 路径：`agile-docs/ARCHITECTURE.md`
- 顶部带机读基线行 `> 基线日期：YYYY-MM-DD`
- 默认视图控制为 Level 1 + Level 2（1–2 屏）：容器职责、数据归属、跨端主流程、边界红线
- 允许附一张薄表：`## 跨端硬契约与安全不变量`（单仓 agent 漏看会打破全局边界的隐性约束）
- 排除：完整逐表 DDL、仓内类/方法实现步骤、易腐坏的「实施前现状差距 / 临时拆除清单」
- 模板见 `references/c4-adr.md §一`；直接覆盖更新，Git diff 即历史

#### 文件 2：`ADR.md` + 派生 `ADR-ACTIVE.md`
- 路径：`agile-docs/ADR.md`
- 结构：顶部 `## 索引` 表 + 每个 ADR 一章节（强制 4 行结构），严格保持 `references/c4-adr.md §二` 的精确标题与字段格式（`agile.py adr-active` 零正则解析依赖）
- 准入闸门与禁止内容见 `references/c4-adr.md §三`
- 更新策略：章节式不可篡改（§6 门禁 ②）
- 决策来源标注：`决策` 行末尾写 `依据：{用户拍板 / agent 推荐待确认} + {关键理由}`
- **派生视图**：每次新增或替代 ADR 后，立即跑 `python <插件根>/scripts/agile.py adr-active [中枢根]` 生成 `agile-docs/ADR-ACTIVE.md`（单向派生只读视图，仅含 `Accepted` 条目，禁止手改；执行任务默认喂 `ADR-ACTIVE.md` 而非全量 `ADR.md`）

### 3.3 阶段 B 写完即停（结构化审阅）

写完即停：按 `using-agile/references/probing-protocol.md §四` 结构化审阅（重点列：每条 ADR 决策 + 架构假设 × 来源，并确认已运行 `agile.py adr-active`；去向问执行层 `agile-backlog` 还是更新本层）。

## 4. 变更快速响应

已产出后遇「需求变了」，先分级再动手（`using-agile/references/change-matrix.md §二`）：

| 级别 | 本层动作 |
|------|----------|
| L1 措辞级（改 VISION 措辞/描述） | 就地改，不重访；结构化审阅一句带过 |
| L2 同层级（改某条核心原则/红线/指标或局部架构边界） | 只对受影响维度做增量问询（`using-agile/references/change-matrix.md §三`），同步更新 `VISION.md` / `ARCHITECTURE.md` 对应 `> 基线日期`，评估下游 Backlog 排序或契约影响 |
| L3 跨层/战略级（改定位/使命/战略红线；改架构选型 → ADR 替代） | 走完整问询（§2.0/§3.1），更新 `VISION.md` / `ARCHITECTURE.md` 对应 `> 基线日期`；ADR 替代后重跑 `agile.py adr-active`，评估关联 `T-NNN` |

## 5. 硬约束

- ✅ 阶段 A 只产 `VISION.md`；阶段 B 只产 `ARCHITECTURE.md` + `ADR.md`（并跑 `agile.py adr-active` 派生 `ADR-ACTIVE.md`）；❌ **不顺手写** `backlog.json` / Sprint（各阶段写完即停）
- ✅ 决策问询是产出前环节，决策点未确认不落盘；关键决策落盘带来源标注
- ✅ 每项技术选型须经候选对比 + 用户裁决，再过 `references/c4-adr.md §三` 准入闸门；不稳定探索讨论中禁止起草 `Accepted` ADR
- ✅ `ARCHITECTURE.md` 可演进覆盖且不含逐表 DDL/类级步骤；`ADR.md` 章节式不可篡改、强制 4 行结构并保持精确标题格式
- ✅ `ADR-ACTIVE.md` 是 `agile.py adr-active` 单向派生只读视图，禁止手改；执行任务默认喂 `ADR-ACTIVE.md`
- ✅ 变更先分级，L1/L2 禁止整层重访

## 6. 门禁

- **门禁 ②（ADR 不可篡改）**：已接受章节决策内容不动，变更只在 `ADR.md` 底部新建替代章节，完成后重跑 `agile.py adr-active`；详见 `references/c4-adr.md §二` 与 `using-agile/references/gate-protocol.md §二 ②`。
- **门禁 ④（ADR 准入与内容瘦身）**：未达准入闸门、超出 4 行结构或含禁止内容 → 立即停下，按 `references/c4-adr.md §三` 与 `using-agile/references/gate-protocol.md §二 ④` 引导到正确归属。
- **写前战略门禁**：冲突 / 歧义即停（`using-agile/references/gate-protocol.md`）；`STRATEGY_CONFLICT.md` 模板见 `using-agile/references/strategy-conflict-template.md`，已存在则跳过不重复生成，仅引用。
