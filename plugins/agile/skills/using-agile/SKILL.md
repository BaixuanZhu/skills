---
name: using-agile
slug: using-agile
displayName: 敏捷管理入口
description: |
  当用户要从零规划一个项目、或改动已有规划时触发：说"开始项目""新项目""规划""路线图""MVP""优先级""拆解""里程碑""Backlog""Sprint""迭代""用户故事""待办""长期待办""待办复核""架构决策""ADR""C4""需求变了""要改故事""依赖检查""风险""风险登记""发版""版本规划""记录决策""跨仓库交付""多仓分发""前后端交接""提交回执""回执汇总""漂移巡检""UI术语"，或项目里已有 agile-docs/ 目录。判据是产出会不会落进 agile-docs/——纯代码故障、配置或文档小修、测试断言修复、单组件默认属性 bug、写代码、查日志、纯提问不走本套件（默认直走 Trellis 或 Harness Plan Mode）。不适用于：纯运维部署、需要与 Jira/Trello 深度集成。
agent_created: true
version: 7.0.0
---

# 敏捷管理入口 (Using Agile)

## 0. 本轮要不要走这套流程

装了插件不等于每个任务都走敏捷。**职责边界**：`agile` 只管 **What / Why / Boundary**（产品与项目中枢）；**How**（读代码、根因追踪、实现计划、清 TODO、单仓 lint / test / build / Flyway）委派给 **Trellis 或 Harness Plan Mode**——不适配任何执行工具的私有目录或格式。

**判据：这轮产出会不会落进 `agile-docs/`。** 会 → 走流程；不会 → 直接做。

| 本轮在做什么 | 走不走 | 入口 |
|---|---|---|
| 从零定方向：愿景、MVP 边界、架构、技术选型、里程碑、UI 术语 | 走 | 有 `agile-docs/` → §3 检测路由；没有 → 先过下方初始化门槛 |
| 改规划：加/改/删 backlog 条目、排 Sprint、关 Sprint | 走 | §6 |
| 多仓分发、回执汇总、只读漂移巡检、契约交接 | 走 | `references/workflow.md §三（轻量多仓分发与只读漂移巡检）` |
| 纯代码故障、配置或文档小修、测试断言修复、单组件默认属性 bug（Bug 分流闸门） | **默认不走** | 直走 Trellis / Harness Plan Mode；**例外**：用户明确要跨仓排期或纳入 `releases.json` 追踪时才入 `agile-backlog`（`B-NNN`） |
| 写代码、查日志、跑测试、解释一段代码 | 不走 | 直接做；仅需回写 backlog 状态时才回来 |

**执行仓库已收到四块任务卡时**：按卡内边界执行，提交独立回执至任务卡指定的 `{中枢根目录}/sprints/receipts/{序号}/{unit}.receipt.json`（**禁止写进当前执行代码仓**；无权直写中枢目录时，在回复末尾输出完整 JSON 代码块由人落盘）；不在执行仓重复建 `agile-docs/`。

**无 `agile-docs/` 且不是执行仓时，初始化是推荐制——不默认建**（命中规划词 ≠ 要建套件）：

| 用户这一轮 | 动作 |
|---|---|
| 明示建立（"初始化敏捷流程""建 backlog""以后用这个套件管"） | 直接进 §4 |
| 体量到了但没明示——满足其一：单轮 ≥3 个需求/功能点；明确多轮迭代/里程碑；存量项目要长期规划 | 推荐一次："这个体量建议建敏捷规划来管，要初始化吗？"同意才进 §4；被拒或没回应就按普通请求直接答 |
| 小体量：单需求、一次性拆解、小改动 | 直接答，不建文档、不提套件 |

推荐分支在用户拍板前**不问画像、不建任何文件**——最小项目信息采集只在进了 §4 后启动。

插件装好时有机械兜底（见 §8）；注入已给出阶段时直接进它点到的技能，不必回来重做状态检测。prompt 含 `no-agile` 当轮静默。

## 1. 定位

本技能是敏捷套件的**默认入口**，承担三件事：
- **初始化**：无 `agile-docs/` 且用户明示或拍板同意（§0）时，建空骨架 + `DOD.md` 模板 + `interfaces/sprint-schema.yaml`。
- **检测路由**：有 `agile-docs/` 时，先做 `.done.json` 回填检测（存在即默认闭环），再扫描三层状态 → 输出状态表 → 逐层询问「更新 or 继续」→ 路由到对应业务技能。
- **变更协调**：用户说「需求变了」时，引用 `references/change-matrix.md` 分级评估影响面 → 路由到对应业务技能就地更新。

**本技能绝不自己 Write 任何业务文档**（`VISION.md` / `ARCHITECTURE.md` / `ADR.md` / `UI_GLOSSARY.md` / `backlog.json` / `repos.json` / Sprint）。所有业务文档由对应业务技能在用户确认后产出。

### 设计哲学

面向**个人与小团队 + agent**。一个产品只有一个中枢，多仓是执行位置而非两套产品规划；全局 `VISION.md`、C4 与薄硬不变量、ADR 保留为共同设计，已有需求文档（PRD / 轻量功能说明）保持原位按路径引用。

- ✗ 多角色访谈 / 会议仪式 / 长篇用户故事（INVEST / Given-When-Then）/ 整数故事点精修会
- ✓ 优先级驱动（MoSCoW）、`S`/`M`/`L` 粗粒度体量、短周期增量 Sprint、变更分级就地更新、选择题问询 + 自检清单

## 2. 三层模型与业务技能路由

| 层 | 产出物 | 负责技能 |
|----|--------|----------|
| **战略与约束层** | `VISION.md`（含项目画像）、`ARCHITECTURE.md`（C4 + 可选薄硬不变量表）、`ADR.md`（+ 只读派生 `ADR-ACTIVE.md`）、可选 `UI_GLOSSARY.md`（见 `references/ui-glossary-template.md`） | `agile-strategic`（两阶段一体化） |
| **执行层** | `DOD.md`、`backlog.json`（唯一待办池）、可选 `repos.json` / `risks.json` / `releases.json` / `decisions.json`（缺省 = 未启用）、Sprint（规划 / 多仓四块任务卡与回执汇总 / 关闭） | `agile-backlog` / `agile-sprint` |
| **跨层（变更协调）** | 变更传播矩阵评估 + 路由 | `using-agile`（`references/change-matrix.md`） |

跨技能信号流、写权表与多仓协作协议见 `references/workflow.md`。三个台账小文件（`risks` / `releases` / `decisions`）各管一个聚合，**禁止并进 `backlog.json`**。

`VISION.md` / `backlog.json` / `decisions.json` / `DOD.md` 严格保持高层（禁写代码处方）；`ARCHITECTURE.md` 与 `ADR.md` 允许保留跨仓、高代价、隐性不变量的**薄约束**（非完整 DDL 或实现教程）。

## 3. 激活流程（有 `agile-docs/` 时）

1. **`.done.json` 回填检测（必做，第 1 步）**：扫描 `sprints/*.done.json`。存在即默认执行闭环，不问「是否先关 Sprint」：
   - 先跑 `agile.py check <中枢根>`；失败先修正，不推进关闭。多仓模式的 `.done.json` 由 `agile.py close` 生成，单仓回执 `*.receipt.json` 不能替代它。
   - check 报旧 `.done.yaml` 需转写时，按 `references/sprint-schema.yaml` 的 `done_file.legacy_migration` 一次性转写后再继续。
   - 对应 Sprint 非「已关闭」→ 路由 `agile-sprint` 环节 B/C 做 DoD 关闭（含 feedback 读取）；已关闭 → 跳过关闭直进同步。
   - 路由 `agile-backlog` 阶段 4 同步 `backlog.json`（`issue` 先过 Bug 分流闸门再转候选、`decision` 停下裁决）。
   - 闭环完成 → `.done.json` 改后缀 `.done.processed.json` 留痕，连同 Sprint `.md`、`sprints/receipts/{序号}/` 与 `sprints/handoffs/`（如有）一并移入 `sprints/archive/`（回执落 `sprints/archive/receipts/{序号}/`，交接文档落 `sprints/archive/handoffs/`）；`sprints/` 只留未闭环文件。
   - 机械步骤自动执行，仅裁决点停下确认；多个 `.done.json` 逐个处理；完成后回第 2 步。
2. 检测 `agile-docs/` 与 `sprints/` 文件存在性（完整清单见 `references/status-routing.md`）：
   - `VISION.md` + `ARCHITECTURE.md` + `ADR.md`（若缺 `ADR-ACTIVE.md` 提示跑 `agile.py adr-active`）；可选 `UI_GLOSSARY.md`
   - `backlog.json`（不存在但旧 `PRODUCT-BACKLOG.*` 存在 → 转写，见 `agile-backlog/references/backlog-rules.md §七.4`）
   - `DOD.md`、可选 `repos.json`（多仓可用 `agile.py drift` 做只读漂移巡检）
   - `sprints/receipts/{序号}/*.receipt.json`（多仓执行单元回执，仅汇总展示，不触发关轮）
   - `sprints/` 下未关闭的 `.md`（>1 个活跃 Sprint 时警告并请用户选择其一）
   - 长期待办复核汇总（完整清单跑 `agile.py review`）
3. 输出三层状态表（`references/status-routing.md`）。
4. **逐层询问**「更新 or 继续下一步」，按用户选择路由，**不自己写业务文档**。

## 4. 初始化流程（无 `agile-docs/`，且已在 §0 明示或拍板同意）

1. **确定中枢位置后采集最小项目画像**（两轮，节奏见 `references/probing-protocol.md §三`）：多仓复用已有中枢，未设则由用户指定；不在执行仓重复初始化。
   - 第一轮：项目名称 / 一句话定位 / 项目类型（Web 应用、API 服务、CLI 工具…）
   - 第二轮：团队人数与技能栈 / 全新项目还是存量代码 / 已有需求文档（PRD / 轻量功能说明）（有则记路径，无则记「无」）
   - **采集结果仅在对话中传递给 `agile-strategic` 阶段 A 写入 `VISION.md`，绝不写入 `DOD.md`。** 用户跳过项标 `{待确认}`。
2. 建 `agile-docs/`（含 `interfaces/`）+ 项目根 `sprints/` 空目录。**不建任何业务文档或可选文件占位**（`VISION.md` / `ARCHITECTURE.md` / `ADR.md` / `ADR-ACTIVE.md` / `UI_GLOSSARY.md` / `backlog.json` / `repos.json` 均不预建）。
3. 生成 `agile-docs/DOD.md` 模板（`references/init-template.md §二`）+ `agile-docs/interfaces/sprint-schema.yaml`（`references/sprint-schema.yaml`）。
4. **停**，问：「骨架已就绪。是否调用 `agile-strategic` 产出 `VISION.md`（若面向用户界面，可同步启用 `UI_GLOSSARY.md`，参考 `references/ui-glossary-template.md`）？」
5. ✗ 不写业务文档、不生成 `meta.json`。

## 5. 写前战略门禁（最高优先级）

路由到任何业务技能产出前，若检测到多份输入矛盾、关键规则未界定、或待写内容与现有 `VISION.md` / 已有需求文档 / `ADR.md` 冲突，**立即停下**，按 `references/strategy-conflict-template.md` 生成 `STRATEGY_CONFLICT.md` 请用户裁决。

**缺失即问**：目标层必答话题存在未覆盖项同样触发门禁，动作是**停下问询**（`references/probing-protocol.md §一/§二`）。`STRATEGY_CONFLICT.md` 由先检测到冲突的技能生成，后续技能仅引用不重复生成。完整门禁（含 ADR 准入、Bug 分流、禁代码处方、升级回问与 UI 协议词禁泄漏）见 `references/gate-protocol.md`。

## 6. 变更协调

当用户说「需求变了」「要改故事」「依赖检查」时：

1. 引用 `references/change-matrix.md` 先分级（L1 措辞 / L2 同层 / L3 跨层），再用表格呈现影响面请用户确认范围。
2. 用户确认后路由到对应业务技能就地更新（本入口不改业务正文）：
   - 改 `VISION.md` / `ARCHITECTURE.md` / `ADR.md` / `UI_GLOSSARY.md`（参见 `references/ui-glossary-template.md`）→ `agile-strategic`（改 ADR 必走替代并重跑 `agile.py adr-active`）
   - 改 Backlog 条目 / 加新任务（含 Sprint 中提出）→ `agile-backlog`
   - 改风险 / 发布 / 决策记录 → `agile-backlog` 对应独立入口
   - 改 Sprint 规划 / 多仓 `repos.json` / 分发任务卡 / 回执核对 / `agile.py drift` / `agile.py close` → `agile-sprint`
   - 改 `DOD.md` 模板 → 本入口
   - 同步 `.done.json` 到 Backlog → `agile-backlog`
3. 跨层变更按依赖顺序逐层路由（不并行触发多技能）；L2 走增量问询、L3 走完整问询；变更后做下游影响评估，不重写无关文档。

## 7. 硬约束

- ✗ 绝不自己 Write 业务文档（`VISION.md` / `ARCHITECTURE.md` / `ADR.md` / `UI_GLOSSARY.md` / `backlog.json` / `repos.json` / Sprint）。
- ✗ 绝不替纯代码故障越过 Bug 分流闸门强行入 `agile`（默认直走 Trellis / Harness Plan Mode）。
- ✓ 全局设计与范围决策保持渐进式审阅；已授权多仓分发、回执收取与只读漂移巡检连续执行，验收与冲突裁决须明确授权（执行者自报 `completed` 不算验收）。
- ✓ 路由到业务技能时提示遵循 `references/probing-protocol.md`、`references/gate-protocol.md` 与 `references/workflow.md`。

## 8. 配套 hook 与 `agile.py` 命令（插件安装时生效）

插件含三个 hook（Claude Code / ZCode 自动加载）；用 `npx skills` 仅装技能文件时无机械兜底，规则本身不变。

| 入口 | 触发 | 作用 |
|---|---|---|
| `hook-session` | 会话开始 | 注入状态快照（含长期待办有界汇总）+ 本阶段提示 |
| `hook-prompt` | 每轮用户发言 | 同上（防 compact 丢失）；有待复核条目时同项目同日最多展开一次；无 `agile-docs/` 命中规划词提示一次；含 `no-agile` 当轮静默 |
| `hook-post-write` | 写 `backlog.json` / `*.done.json` / `repos.json` / `*.receipt.json` 后 | 校验结构与字段完整性：`backlog.json` 结构错即时 `decision: block`；回填、仓库表与回执仅提示不阻断（允许分次落盘） |

「本阶段提示」真源是 `references/turn-brief.md`（七阶段：`conflict` / `backfill` / `active` / `sprint` / `init` / `architecture` / `backlog`，另加低频 `review` 辅助块）。改提示词只改该 md；缺失阶段块会显式报错不静默降级。

常用 CLI 子命令（`scripts/agile.py`，Python 3.9+ 标准库 only）：
- `adr-active [中枢根] [--stdout]`：从 `ADR.md` 生成只读派生视图 `ADR-ACTIVE.md`
- `drift [中枢根] [--fetch] [--base <ref>] [--mark <repo> <sha>]`：对 `repos.json` 已登记本地仓执行只读 git 漂移巡检
- `close [Sprint主名] [中枢根] [--move ID]... [--no-advance-sha]`：汇总多仓回执生成标准 `.done.json`（仅当某仓全单元 `completed` 且无 `contract_changed` 时推进 `last_sha`）
- `check [中枢根]` / `stats [中枢根]` / `review [中枢根]` / `brief [中枢根]`：全量出口校验、统计、长期待办清单与阶段诊断

Codex 的 PostToolUse 不拦写文件，关轮前须手动跑 `agile.py check`。无 Python 时 hook 静默退出，`UserPromptSubmit` 永不阻断输入。
