---
name: agile-backlog
slug: agile-backlog
displayName: 敏捷产品待办
description: |
  当用户说"写待办""拆任务""Backlog""Product Backlog""使能项""优先级排序""排迭代""长期待办""待办复核""梳理积压""风险登记""发版""记录决策"或 using-agile 路由到此，且战略层（VISION + ARCHITECTURE/ADR）已确认时触发。
agent_created: true
version: 7.2.0
dependencies:
  - skill: using-agile
    reason: 提供初始化骨架与路由
  - skill: agile-strategic
    reason: VISION 核心原则与 ADR 决策是 Backlog 校验与 T-NNN 关联的来源
---

# 产品待办 (Agile Backlog)

## 0. 前置条件（缺失则路由回退）

| 条件 | 缺失时路由 |
|------|-----------|
| `agile-docs/` 目录存在 | → using-agile 初始化 |
| `agile-docs/VISION.md` 存在 | → agile-strategic 阶段 A |
| `agile-docs/ARCHITECTURE.md` + `ADR.md` 存在 | → agile-strategic 阶段 B（用户明确跳层时可缺，T-NNN 由门禁 ① 拦截） |

前置条件缺失才回退；齐备时直接从 §2 开始，不必先经 `using-agile` 做状态检测。

## 1. 定位

本技能是执行层中枢，产出 `agile-docs/backlog.json`——**唯一的 Backlog 文件**，字段定义见 `references/backlog-rules.md §二`。人读概况 = 问 agent 或跑 `agile.py stats`。

它是全项目的**业务待办池**（保留整体已有需求文档 / C4 / ADR 为范围与决策依据）：`T-NNN`（技术）、`F-NNN`（功能）、`C-NNN`（改进）、`B-NNN`（产品级缺陷）四类平级入池。纯代码故障 / 配置或文档小修 / 测试断言修复 / 单组件默认属性 bug 过 Bug 分流闸门（`references/backlog-rules.md §一`），默认直走 Trellis / Harness Plan Mode，不进 `agile`。跨仓条目用 `repos[]` 标记涉及仓库，不因仓库边界拆需求或重复估规模；多仓 `.done.json` 由 `agile.py close` 生成，与单执行者走同一阶段 4 同步路径。

**Backlog 编制分阶段，每阶段写完即停**：

| 阶段 | 产出 | 前置 |
|------|------|------|
| 阶段 0 | （无文件）决策问询 | 读 `VISION.md`（含项目画像）/ 已有需求文档 / `ADR-ACTIVE.md`（无则读 `ADR.md`） |
| 阶段 1 | 条目 + 规模建议（`S`/`M`/`L`）写入 `backlog.json`（多阶段分组落 `phases[]`） | 阶段 0 完成 |
| 阶段 2 | 任务详情展开 + 验收标准（`detail` 四条推荐格式，见 `references/backlog-rules.md §四`） | 阶段 1 确认 |
| 阶段 3 | 下游影响评估（仅更新已有 Backlog 时） | 阶段 2 确认 |
| 阶段 4 | 接受 `.done.json` 同步（含多仓 `agile.py close` 产物）+ 归档 | `.done.json` 存在（Sprint 未关闭时先经 agile-sprint 关闭） |

「长期待办复核」「风险管理」「发布管理」「决策记录」都是**独立入口**，hook 提示或用户提起时直接走 §3 对应小节，不重访创建流程。

**决策用选择题问**（`using-agile/references/probing-protocol.md`）：只把真决策（范围/优先级/规模/验收）喂给用户，事实先读 VISION / 已有需求文档 / ADR。变更先分级（`using-agile/references/change-matrix.md §二`），禁止整层重访。跨技能数据流见 `using-agile/references/workflow.md`。

## 2. 写前对齐（先问询，再产出）

### 2a. agent 自检 checklist

- 用 `VISION.md` 的核心原则 / 战略红线校验条目归属（不服务愿景不入池）
- 缺陷类候选先过 **Bug 分流闸门**（`references/backlog-rules.md §一`）
- 用 `ADR-ACTIVE.md`（无则读 `ADR.md`）推导 `T-NNN`，关联对应 ADR 编号并写入 `refs[]`
- 确认优先级排序逻辑（`references/backlog-rules.md §三`）
- **统计不手算**：条目数 / 规模分布 / 状态分布由 `agile.py stats` 全量重算（`references/backlog-rules.md §七.3`）；无脚本时覆盖式全量重算，禁在旧数字上加减
- **受控写盘**：增改 `backlog.json` / `decisions.json` 先把操作写入临时 JSON 文件，再跑 `agile.py backlog-patch --input <ops.json> --root <中枢根>`（`upsert`/`patch`/`remove` 及 `target: "backlog"|"decisions"`）；脚本先校验后落盘：本次修改（或新建）的 `refs` 不得指向 superseded 决策、`detail` 不含代码标识符且提及 ID 回显 `refs[]`；**仅改 `status` 等字段而未动 `detail`/`refs` 时不追溯该条目历史旧账**（未改旧问题与跨文件提示放入返回的 `warnings` / `check_problems`，不阻断关轮状态同步）。`✗` 用 Bash 命令行/Python 脚本直接改写这两个文件（会被插件 PreToolUse 钩子拦截，且绕过错字引号/转义检查）
- 存量遗留旧格式（`PRODUCT-BACKLOG.md` / v4.x 双文件）见 `references/backlog-rules.md §七.4`

### 2b. 决策问询（写前必跑，`using-agile/references/probing-protocol.md`）

0. **需求探索**（新增需求必跑；更新按 `change-matrix.md` 分级，L2 只重问受影响项）：先读 `VISION.md`（含项目画像）/ 已有需求文档 / `ADR-ACTIVE.md` 补事实，逐项能查则查、查不到用选择题问，缺项标 `{待确认}` 不脑补：

   | # | 探索项 | 查 / 问 |
   |---|--------|---------|
   | 1 | 背景与目标：解决什么问题 | VISION 原则/画像可解释 → 查；否则问 |
   | 2 | 用户与使用场景：谁用、何时触发 | 现有条目可推断 → 查；否则问 |
   | 3 | 验收行为：交付后用户可观察行为 | 必问——给 2-3 版候选写法供选 |
   | 4 | 边界与不做：显式排除范围 | 从目标反推候选 → 确认；不明确 → 问 |
   | 5 | 优先级信号：Must 依据 | 给 Must/Should 建议 + 依据 → 确认 |
   | 6 | 关联约束：依赖其他条目/ADR/外部系统 | grep 现有 Backlog + ADR → 列候选确认 |
   | 7 | 风险信号：最可能出什么岔子 | 仅涉及外部系统/新技术/数据迁移时问一句；有担忧 → 经确认登记 `R-NNN`（`references/risk-rules.md`） |

1. **文档优先**：读 `agile-docs/VISION.md`（含「项目画像」、原则/红线）、`ADR-ACTIVE.md`（无则读 `ADR.md`）、`ARCHITECTURE.md`（容器边界）、已有需求文档（路径见 `VISION.md` 项目画像）；已确认内容不重问，与已有需求文档矛盾走写前战略门禁。
2. **一次一问 + 给推荐**：三个决策点逐个问：

| # | 决策点 | 候选选项方向（给推荐 + 理由） | 追问触发 | 兜底 |
|---|--------|-------------------------------|----------|------|
| 1 | **MVP 范围** | 对每个 Must 给「保留 / 降为 Should / 降为 Could」 | 答不出"不做首版会怎样" → 推荐降级；Must >60% 质疑 | 用户"你看着办" → 按推荐降级，标 agent 推荐 |
| 2 | **规模（S/M/L）** | 给 `S` / `M` / `L` 建议 + 一句理由，供「接受 / 调整」 | 判为 `L` 或跨仓/外部依赖复杂 → 建议拆分 | 用户"你看着办" → 按建议值 + 标 agent 推荐 |
| 3 | **验收** | 非显然条目给 2-3 版用户可观察行为写法供选 | 答不出 → 继续追问，不脑补 | 明确跳过 → 验收栏标 `{待确认}` |

3. **共识后落盘**：三决策点确认后才写入 `backlog.json`。

**变更快速响应**：已产出后遇「需求变了」，先按 `using-agile/references/change-matrix.md §二` 分级——L1 措辞就地改、L2 只重问受影响条目、L3 走完整问询；L1/L2 禁整层重访。

## 3. 产出（分阶段，每阶段写完即停）

### 阶段 1：条目 + 规模建议

`backlog.json` 的 `phases[]` 是唯一结构，**不另立「待办池 / 优先级排序表」**。`detail` 先留空（字段定义见 `references/backlog-rules.md §二`）：

```json
{
  "schema": 1,
  "phases": [
    {
      "id": 1,
      "title": "止血",
      "items": [
        {
          "id": "T-001",
          "title": "{标题}",
          "type": "技术",
          "repos": ["api-server"],
          "size": "M",
          "priority": "Must",
          "status": "todo",
          "refs": ["ADR-001", "ADR-005"],
          "basis": "用户确认 / 依赖优先",
          "confirmed": true,
          "created_at": "2026-11-02"
        }
      ]
    }
  ]
}
```

- `repos`：可选 `string[]`；若 `agile-docs/repos.json` 存在，元素须匹配已登记仓库 ID。
- `size`：必填 `S` / `M` / `L`（`S` 单仓局部改动可走快速通道跳过重交接文档，仍须留 `.done.json` 或回执；`L` 建议拆分）。
- `refs`：可选 `string[]`（匹配 `T-/F-/C-/B-/ADR-/D-` + 3~4 位数字）；`detail` 散文中提及的任何 ID **必须同步回显到 `refs[]`**（`agile.py check` 仅校验 `refs[]`）。
- `basis`：规模来源（`agent 推荐` / `用户确认`）+ 优先级依据（`references/backlog-rules.md §三`）。
- `confirmed`：`true` 已确认 / `false` 待确认；Sprint 取用前必须显式转 `true`（否则 `agile-sprint` 跳过并告警）。
- `created_at`：新条目写真实立项日期（`YYYY-MM-DD`），更新旧条目不倒填；`last_reviewed_at` 仅在长期待办复核后写。
- 统计交 `agile.py stats` 全量重算。写完停，结构化审阅后再进阶段 2。

### 阶段 2：任务详情展开 + 验收标准

按 `references/backlog-rules.md §四` 写入 `detail` 数组（推荐 4 条 bullet：`目标：` / `验收：` / `不做：` / `协作：`（仅跨仓））：

```json
{
  "id": "F-NNN",
  "refs": ["ADR-007"],
  "detail": [
    "目标：{要解决的问题}",
    "验收：{用户可观察行为}（来源：{用户给出 / 待确认}）",
    "不做：{明确排除范围}",
    "协作：{跨仓协作契约，仅跨仓时写；涉及 ID 须同步进 refs[]}"
  ]
}
```

- **禁止写入**：代码标识符、类/组件/文件名、SQL/DDL、代码级根因处方（How 留给 Trellis / Harness Plan Mode）。
- 验收写不出可观察行为 → 回 §2b 决策点 3 追问；明确跳过标 `{待确认}`。
- 写完停，结构化审阅后再进阶段 3。

### 阶段 3：下游影响评估（仅更新已有 Backlog 时）

首次产出跳过；更新已有 Backlog 时作为结构化审阅清单的一项（`using-agile/references/change-matrix.md §四`）：

- 本次变更是否涉及「活跃 Sprint 已引用条目」的规模（`S`/`M`/`L`）/ 优先级 / 状态（如转 `blocked` / `deferred` / `withdrawn`）/ 删除？
  - 是 → 评估本 Sprint 范围是否需换入/换出，给调整建议由用户裁决是否触发 `agile-sprint` 重规划。
  - 否 → 审阅清单记「下游无影响」。
- 增删条目 → 检查活跃 Sprint 任务清单是否受影响。

### 阶段 4：接受 `.done.json` 同步

当 `using-agile` 检测到 `sprints/*.done.json`（含单执行者回传，以及多仓由 `agile.py close` 汇总生成的 `.done.json`——**走同一同步路径**）并路由到此：

1. 读取 `.done.json`，同步 `backlog.json`：
   - `completed` → `status: "completed"`（**严禁将 `detail` 清空为 `[]`**，至少保留一条最终总结或交接行，遵循「可注记、不可改写」）
   - `moved_next` → `status: "todo"`（待开发）
   - `priority` 均保持原值，禁止为"保回顶部"调高；两组条目均在 `planned_sprints` 追加本 Sprint 序号
2. **处理 feedback**（执行中 `issue` / `decision` 可随时回本技能，已处理不重复建条目）：
   - `reason` → 已由 `agile-sprint` 在关闭环节展示，此处无需处理
   - `issue` → **按实际性质分类**（`B-`/`C-`/`F-`/`T-`）；缺陷类先过 Bug 分流闸门（`references/backlog-rules.md §一`），优先序按正常 MoSCoW / 依赖排定，经用户确认后新增进 `backlog.json`（标注来源）
   - `decision` → 停下请用户裁决，写入 `decisions.json`（字段见 `references/decision-rules.md`）；`outcome` 为 `做` / `替代` 且需交付时再建条目
3. 将 `.done.json` 重命名为 `.done.processed.json`（**必须排在第 1 步同步之后**，避免假闭环）。原地改名如 `mv sprints/<主名>.done.json sprints/<主名>.done.processed.json` 钩子会直接放行；`.done.processed.json` 不被识别为 Sprint manifest，留在 `sprints/` 不会触发 `check` 报错或制造“幽灵活跃 Sprint”。也可跳过本步原地改名，在第 4 步归档时一步执行 `mv sprints/<主名>.done.json sprints/archive/<主名>.done.processed.json`。
4. **归档**：先确认 manifest 状态已 `closed`（未关先由 `agile-sprint` 跑 `sprint-set-status`），再把 `.done.processed.json`、对应 Sprint **同名 `.json` manifest（如有，必须与 `.md` 一起移走）** 与 Sprint `.md` 用 `mv` 移入 `sprints/archive/`（移入 `archive/` 的 `mv` 钩子放行）；**若存在 `sprints/receipts/{序号:03d}/`，一并移入 `sprints/archive/receipts/{序号:03d}/`；若存在 `sprints/handoffs/` 对应交接文档，一并移入 `sprints/archive/handoffs/`**（目录不存在则创建）。`sprints/` 只留未闭环文件。
5. 完成后停下，报告同步结果 + 反馈处理结果。

### 长期待办复核（独立入口）

1. 跑 `agile.py review` 获取完整清单；仅扫描 `status == "todo"` 且非活跃 Sprint、`created_at` 距今 ≥30 天条目（`blocked` / `deferred` 不触发提醒），口径见 `references/backlog-rules.md §五`。
2. 展示 ID / 标题 / 优先级 / 立项年龄 / 最近复核 / 从未纳入或曾纳入 Sprint，说明「年龄只是复核信号」。
3. 用户按 ID 处置（可一批多项）：
   - **保留** → 写当天 `last_reviewed_at`，年龄仍从 `created_at` 算
   - **调整优先级 / 范围** → 按 `change-matrix.md` 分级更新并写 `last_reviewed_at`
   - **拆分** → 按边界异常 ⑤ 拆分，原条目走撤回留痕（注明替代 ID），新条目继承原 `created_at` 并写 `last_reviewed_at`
   - **撤回** → 用户确认后走撤回流程（时间 / 原因 / 决策来源）
   - **只是知道了 / 本次不处理** → 不写 `last_reviewed_at`
4. 创建时间未知的存量条目单列；能从 Git 历史确认才回填，否则留空。
5. 写完即停，不顺势开 Sprint。

### 风险管理（独立入口）

用户说"风险""风险登记"，或识别入口命中时进入，字段与生命周期见 `references/risk-rules.md`：

1. 用选择题确认"要不要登记为风险"；**用户确认才写 `risks.json`，不静默建**。
2. 处置：已发生 → 按 `risk-rules.md §三` 转条目（`T-/F-/C-/B-`）+ `hit_ref`；已解除 / 已接受 → 只改 `status`。
3. 不打分、不自动升级、不按年龄处置；Sprint 规划过一遍活跃风险是唯一例行复核。
4. 写完即停，报告登记/处置结果。

### 发布管理（独立入口）

用户说"发版""版本规划"，或 Sprint 关闭环节提示并入 release 时进入，字段与检查单见 `references/release-rules.md`：

1. 组版本：确认 `id` + 构成条目（`T-/F-/C-/B-`，须存在于 `backlog.json`）。
2. `checks` 三项逐项确认（`rollback` / `migration` / `notice`）。
3. 发布/取消由**用户裁决**后改 `status` + `released_at`；已发布的 `items` 不改写。
4. 写完即停，报告组版本/发布结果。

### 决策记录（独立入口）

用户说"记录决策"，或 `feedback.decision` / L3 变更裁决完成时进入，口径与 ADR 边界见 `references/decision-rules.md`：写入 `decisions.json`（含 `outcome` 5 枚举、`status`、`superseded_by`、`refs[]`）；「明确忽略」= `outcome: "不做"`。只记结果不记讨论过程；替代旧决策时新建条目并把旧条目置 `status: "superseded"`、`superseded_by: "D-NNN"`（不改写旧决策文本）。

## 4. 写完即停（结构化审阅）

每个产出阶段按 `using-agile/references/probing-protocol.md §四` 结构化审阅（重点列：排序依据 / 优先级判断 / 规模建议 `S`/`M`/`L` 及理由 × 来源；阶段 3 追加「下游影响评估」）。未确认即停。

## 5. 硬约束

- ✅ 产出 `agile-docs/backlog.json`（唯一 Backlog 文件）；❌ 不顺手写 `VISION.md` / `ARCHITECTURE.md` / `ADR.md` / Sprint。
- ✅ `T-/F-/C-/B-NNN` 四类平级；纯代码故障 / 配置或文档小修 / 测试断言修复 / 单组件默认属性 bug 过 Bug 分流闸门（`references/backlog-rules.md §一`）。
- ✅ 规模用 `S`/`M`/`L`，状态统一用英文 5 态（`todo`/`blocked`/`deferred`/`completed`/`withdrawn`，对应 待开发/阻塞中/已后置/已完成/已撤回；中文旧值仅读取兼容，写入走 `backlog-patch` 自动落英文）；`blocked`/`deferred` 不进可规划 `todo` 池且不触发长期待办提醒。
- ✅ `repos[]` 为仓库 ID 数组（匹配 `repos.json`）；`refs[]` 为合法 ID 数组，`detail` 提及的 ID 须回显到 `refs[]`。
- ✅ `detail` 禁写代码标识符、类/组件/文件名、SQL/DDL、代码级根因处方；已完成条目**禁清空 `detail` 为 `[]`**（至少留一条最终总结或交接行）。
- ✅ 涉及架构决策的 `T-NNN` 须关联真实 ADR（门禁 ①，`using-agile/references/gate-protocol.md §二 ①`）。
- ✅ `phases[]` 是唯一结构；关键决策带来源标注；`confirmed: false` 条目 Sprint 取用前须显式确认。
- ✅ 统计交 `agile.py stats` 全量重算，禁手改或在旧数字上加减。
- ✅ `risks.json` / `releases.json` / `decisions.json` 归本技能写（见 `references/` 下对应规则）；缺省 = 未启用，不建空文件。

## 6. 门禁

- **Bug 分流闸门**：纯代码故障 / 配置或文档小修 / 测试断言修复 / 单组件默认属性 bug → 提示直走 Trellis / Harness Plan Mode，除非用户明确要求跨仓排期或纳入 `releases.json` 追踪。
- **`T-NNN` 无 ADR**：停下回 `agile-strategic` 阶段 B 补章节后再填 `refs[]`；占位关联不算数（`using-agile/references/gate-protocol.md §二 ①`）。
- **条目过大（`L` 级）**：用拆分法拆为多个可交付条目再定规模（边界异常 ⑤）。
- **`detail` 越界**：含代码标识符/类名/文件名/SQL/DDL/代码级根因处方 → 剥离实现处方，只留目标/验收/不做/协作。
- 冲突 / 歧义即停（`using-agile/references/gate-protocol.md`）。
