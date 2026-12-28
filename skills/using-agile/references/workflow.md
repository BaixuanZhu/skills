# 跨技能信号路由与多仓协作（using-agile 参考）

执行中冒出的信号走哪个入口、落哪个文件、谁有写权，以及多仓轻量分发与只读漂移巡检规则。统计、派生视图、漂移检查、关轮与对账跑 `agile.py`（`stats` / `trend` / `report` / `check` / `adr-active` / `drift` / `close`）。

## 一、信号 → 入口 → 落点

| 信号 | 入口 | 落点 |
|------|------|------|
| 需求探索的隐患信号、架构预判瓶颈、条目反复顺延、用户主动提出 | `agile-backlog` 风险管理入口 | `risks.json`（`R-NNN`，`risk-rules.md`） |
| 执行中发现缺陷（先过 Bug 分流闸门：纯代码故障 / 配置或文档小修 / 测试断言修复 / 单组件默认属性 bug 直走 Trellis / Harness） | 跨仓排期或需 `releases.json` 追踪 → `agile-backlog` 转 `B-NNN` | `backlog.json`（`B-NNN`，`backlog-rules.md`） |
| 需产品层裁决（`feedback.decision` / L3 变更裁决） | `agile-backlog` 决策记录入口 | `decisions.json`（`D-NNN`，`decision-rules.md`） |
| 组版本 / 发布登记 | `agile-backlog` 发布管理入口 | `releases.json`（`release-rules.md`） |
| `contract_changed`（回执声明对外契约变更） | `agile-sprint` 通知下游核对（不自动作废无关回执） | 活跃 Sprint 分发简表 / 下轮衔接条目 |
| `feedback.reason` | 不转条目 | `agile-sprint` 关闭环节展示 |

## 二、写权归属

| 文件 | 写（唯一） | 读 |
|------|-----------|----|
| `VISION.md` / `ARCHITECTURE.md` / `ADR.md` | `agile-strategic` | 全套件 |
| `ADR-ACTIVE.md` | `agile.py adr-active` 只读派生，禁止手改 | 全套件 / 人 |
| `UI_GLOSSARY.md`（可选） | `agile-strategic` / 用户 | `agile-backlog` / `agile-sprint` / UI 执行单元 |
| `backlog.json` | `agile-backlog` | `agile-sprint` 取条、`agile.py` |
| `risks.json` / `releases.json` / `decisions.json` | `agile-backlog` 对应入口 | `agile-sprint`、`agile.py` |
| `repos.json`（可选） | `agile-sprint` / 用户（`last_sha` 仅由 `agile.py drift --mark` 或 `agile.py close` 有条件推进） | `agile.py drift` / `close`、`agile-sprint` |
| `sprints/*.md`、`*.done.json` | `agile-sprint` / 单仓执行者；多仓整轮 `.done.json` 由 `agile.py close` 生成 | 闭环链路 |
| `sprints/receipts/{序号}/{unit}.receipt.json` | 各仓执行单元（无权直写时回复末尾输出 JSON 由人落盘） | `agile-sprint` 核对、`agile.py close` |

## 三、轻量多仓分发与只读漂移巡检

`agile` 只管 **What / Why / Boundary**；读代码、根因追踪、实现计划、清 TODO 与单仓 lint / test / build / Flyway 委派给 **Trellis 或 Harness Plan Mode**，不适配任何执行工具的私有目录格式。

### 1. 单仓 vs 多仓模式

- **单仓模式（$N = 1$）**：无 `agile-docs/repos.json` 或仅登记 1 个仓库（登记 1 仓仍可用 `drift`）。交付 1 份四块任务卡（省略回执路径），执行完直接写 `sprints/sprint-{序号:03d}-{日期}.done.json`，不建 `sprints/receipts/`。
- **多仓模式（N ≥ 2）**：一个产品只有一个中枢根目录，登记各仓于 `agile-docs/repos.json`（`schema: 2`，字段见 `sprint-schema.yaml`，不存校验命令）。执行仓库不重复建 `agile-docs/`。同仓两阶段串行交付时，单元名用 `{repo}-1`、`{repo}-2` 区分回执文件。

### 2. 四块自包含 Markdown 任务卡

单仓交付 1 份四块任务卡（无分发简表、省略回执路径）；多仓 Sprint 在规划文件内直接附分发简表（`| 仓库 | 涵盖条目 | 前置依赖 / 交接契约 | 回执路径 |`）与按执行单元组织的**四块自包含任务卡**（不依赖外部工具私有目录）：

1. **目标**：本单元交付边界与对应 `items`。
2. **验收**：用户或调用方可验证的可观察行为现象（含禁未授权新增中间阶段；UI 项遵守 `UI_GLOSSARY.md`）。
3. **不做**：排除范围，以及保留给执行单元的内部实现裁量权。
4. **契约与红线**（投喂执行仓时均填 **`{中枢根目录}` 绝对路径**，注明非当前代码仓）：关联 `VISION.md` / `ARCHITECTURE.md` / `ADR-ACTIVE.md`、已有需求文档（PRD / 轻量功能说明）或交接契约路径与硬约束；另附：
   - **回执路径**：`{中枢根目录}/sprints/receipts/{序号}/{unit}.receipt.json`（禁止写进执行代码仓；无权直写中枢目录时，在回复末尾输出完整 JSON 代码块，由人落盘）。
   - **升级回问条款**：遇契约冲突、边界变动或拟新增未授权中间阶段时，必须停下回问中枢，不私自扩范围。

### 3. 回执汇总、漂移巡检与关轮归档

字段真源见 `sprint-schema.yaml`（`repos_file` / `receipt_file` / `drift_check`）。常用命令：

```sh
python <插件根>/scripts/agile.py adr-active [中枢根] [--stdout]
python <插件根>/scripts/agile.py drift [中枢根] [--fetch] [--base <ref>] [--mark <repo> <sha>]
python <插件根>/scripts/agile.py close [Sprint主名] [中枢根] [--move ID]... [--no-advance-sha]
python <插件根>/scripts/agile.py check [中枢根]
```

- **回执语义**：6 必填（`sprint` / `repo` / `items` / `result` / `summary` / `changed_files`）+ 3 可选（`checks` / `contract_changed` / `feedback`）。执行者自报 `completed` 不等于验收，验收仍须人工或授权验收者核对 `checks` 与 `changed_files`；`contract_changed` **仅通知下游仓库核对**，绝不自动作废无关单元回执。顶层 `result` 作用于 `items` 内全部 ID：同仓部分完成部分顺延时，单卡回执 `completed` 只列已完成 ID 并由 `close --move` 顺延其余项（或拆 `{repo}-1`/`{repo}-2` 各交回执），不要用单份 `partial` 只列未完成项。
- **只读漂移巡检**：`agile.py drift` 只读访问 `repos.json` 已登记本地仓库，默认纯本地 `git log --no-merges --stat <last_sha>..<target>`（不带 `--fetch` 不联网）。Agent 按三档分诊：
  - 🟢 内部实现变更（测试 / 重构 / 未越边界修复）→ 仅需 `--mark` 推进基线；
  - 🟡 契约或范围微调 → 提示人工核对受影响文档与下游仓库；
  - 🔴 越界 / 架构变更 / 未登记契约变动 → 停下对齐 `VISION.md` / `ARCHITECTURE.md` / `ADR.md`。
  - 巡检**绝不静默修改任何文档**。
- **关轮与归档**：仅用户要求关轮时执行 `agile.py close` 生成标准 `.done.json`（未完成条目须显式传 `--move ID`）。**有条件推进 `last_sha`**：仅当某仓所有本轮单元均为 `completed` 且无 `contract_changed` 时才推进该仓 `last_sha`。随后走 `agile.py check` → `agile-sprint` 关闭 → `agile-backlog` 同步并改后缀 `.done.processed.json` → 将 Sprint `.md` + `.done.processed.json` + `sprints/receipts/{序号}/` + `sprints/handoffs/`（如有）一并移入 `sprints/archive/`（回执落 `sprints/archive/receipts/{序号}/`，交接文档落 `sprints/archive/handoffs/`）。
