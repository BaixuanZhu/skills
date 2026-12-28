---
name: agile-sprint
slug: agile-sprint
displayName: Sprint规划
description: |
  当用户说"开 Sprint""规划迭代""分发任务卡""回执验收""关闭 Sprint"或 using-agile 路由到此，且 backlog.json 已有「待开发」条目时触发。
agent_created: true
version: 7.2.1
dependencies:
  - skill: using-agile
    reason: 提供 DOD.md 模板、门禁协议与接口契约
  - skill: agile-backlog
    reason: backlog.json 是 Sprint 取条目的来源
---

# Sprint 规划 (Agile Sprint)

## 0. 前置条件（缺失则路由回退）

| 条件 | 缺失时路由 |
|------|-----------|
| `agile-docs/backlog.json` 存在且 ≥1 条 `status == "待开发"` | → agile-backlog |
| `agile-docs/DOD.md` 存在 | → using-agile 补 DoD 模板 |

以上仅针对新规划；齐备时直接从 §2 开始。已有 Sprint 的回执、验收与关闭按当前计划处理，不因「待开发」已空而拦截。所有写入须遵守 `using-agile/references/gate-protocol.md §一（写前战略门禁）`。

**条目来源硬约束**：`✗` 把口头/临时任务清单直接塞进 Sprint → `✓` 任务清单必须从 `agile-docs/backlog.json` 按 `priority` 排序取用（经 `agile-backlog` 产出）；坚持不回退时按 `using-agile/references/gate-protocol.md §四（渐进式节奏）` 停下提示风险并请用户显式确认。

## 1. 定位

本技能负责 **Sprint 规划、四块任务卡分发、回执审阅与关闭**。全项目共享一个产品中枢（VISION / 已有需求文档 / C4 / ADR / Backlog / Sprint），按仓库数自然分流：单仓（$N = 1$）走整轮 `.done.json`，多仓（$N \ge 2$）加分发简表与超精简回执；不按仓库拆需求、不重复计数。

执行方在各自仓库内自行拆本地子任务与维护进度，不写回共享 Sprint。**Sprint 闭环即止**——不自动改战略层；愿景/架构/ADR 变更按 `using-agile/references/change-matrix.md` 评估并交用户裁决；回执 `feedback` 中的 `issue`/`decision` 随时路由 `agile-backlog`，不必等关闭。

参考文件：`references/sprint-rules.md`（定容与分流规则）、`references/sprint-template.md`（Sprint 文件/任务卡/回执约定）、`references/handoff-template.md`（跨仓活契约模板）。

## 2. 写前对齐（先问询，再产出；选择题）

姿态遵循 `using-agile/references/probing-protocol.md`（一次一问，含糊必追问，决策点给候选 + 推荐 + 自定义）。

1. **取条过滤**：从 `agile-docs/backlog.json` 按 `priority` 取 `status == "待开发"` 且 `confirmed == true` 的条目（ID 兼容 `T-`/`F-`/`B-`/`C-` 等前缀）。**跳过 `阻塞中`、`已后置` 与 `confirmed: false` 条目**并告警——`✗` 私自把未确认条目默认成 `true` → `✓` 先回 `agile-backlog` 请用户确认。
2. **仓库漂移预检（仅 `agile-docs/repos.json` 存在时）**：规划前先跑 `agile.py drift [中枢根]`（默认只读本地 `git log --no-merges --stat`，需拉远端加 `--fetch`），捕捉队友/直推提交或文档陈旧。按三档分流，**绝不静默修改任何文档**：
   - 🟢 无显著漂移 → 继续规划
   - 🟡 局部实现或文档轻微滞后 → 列出差异，由用户确认是否顺手更新或直接继续
   - 🔴 跨仓契约、架构边界或未入账功能变动 → **停下**请用户裁决（先同步契约/ADR 或补 `backlog.json` 条目）
3. **Sprint 序号与起始日期**：同时扫描 `sprints/` **与 `sprints/archive/`** 下已有 `sprint-NNN-*.md`，取两处最大序号 +1（两处全空才从 `001` 起，防归档后撞号）；确认起始日期（`YYYYMMDD`）。
4. **Sprint 目标与定容**：反问"这 {N} 条能否支撑一个可陈述的 Sprint 目标？用一句话说是什么？"——说不出则换入/换出条目，不开"杂项堆"。定容看 **条目数 + `S`/`M`/`L` 组合参考 + 一句话目标**（规则见 `references/sprint-rules.md §一（Sprint 定容）`；`L` 级高风险/跨仓条目建议先回 `agile-backlog` 拆分再纳入）。
5. **ADR 关联与 `ADR-ACTIVE.md` 新鲜度**：`T-NNN` 涉及架构决策必须关联 ADR 章节编号，缺失按 `using-agile/references/gate-protocol.md §二 ①（技术任务 ADR 门禁）` 拦截。若 `agile-docs/ADR.md` 存在，默认向任务卡喂 **`ADR-ACTIVE.md`**（不喂整份 `ADR.md`）；若 `ADR-ACTIVE.md` 缺失或过期，先跑 `agile.py adr-active` 重建。
6. **可选 `UI_GLOSSARY.md`**：若 `agile-docs/UI_GLOSSARY.md` 存在，涉及 UI/前端仓库的任务卡须将其纳入④ 契约与红线。
7. **活跃风险**：只读 `agile-docs/risks.json`（存在时）中的「活跃」条目列给用户，建议是否转应对条目纳入；**不写 `risks.json`**（写权归 `agile-backlog/references/risk-rules.md`）。
8. **仓库数与交接契约**：确认单仓（$N = 1$：无 `repos.json` 或仅 1 仓）或多仓（$N \ge 2$）；多仓确认涉及仓库、同仓两阶段串行拆分（`{repo}-1`、`{repo}-2`）与跨仓契约点（活契约模板见 `references/handoff-template.md`；已有版本化契约直接引用，不另造副本）。
9. **DoD 核对**：读 `agile-docs/DOD.md`，确认仅含纯产品/发布级门禁（项目画像现驻 `VISION.md`）；缺失则回 `using-agile` 补模板。

## 3. 产出（按环节，在决策点停）

### 环节 A：规划与分发

在 `sprints/` 下由 `sprint-render` 生成 `sprint-{序号:03d}-{日期}.json`（manifest，机器真源）与同名 `.md`（纯计划与任务卡视图，不含状态字段）。**受控落盘入口（必须）**：先把干净的结构化 JSON 写入临时输入文件（`spec.json`），再跑 `agile.py sprint-render --input <spec.json> --root <中枢根>` 一次生成 manifest JSON、Sprint `.md` 视图与各卡 prompt（`sprints/handoffs/prompts/` 下，与 manifest `blocks` 逐字一致）——`✗` 手写或经 Bash/Python 脚本直接改写 `sprint-*.json` / `sprint-*.md`（会被 PreToolUse 钩子拦截，且手改 `.md` 不影响机器判断） → `✓` 状态（`status`）、任务清单（`items`）与多仓承接（`assignments`）全部来自 JSON，任务清单由脚本从 `backlog.json` 自动拼装。状态规范值统一用英文 `planned`/`closed`（兼容读入旧值 `规划完成`/`已关闭`）。

- **单仓（$N = 1$，无 `repos.json` 或仅 1 仓）**：
  - 不建回执目录。
  - 交付 1 份自包含 **四块 Markdown 任务卡**（目标 / 验收 / 不做 / 契约与红线，省略回执路径；`S` 级单仓任务可跳过重交接文档）。
  - 执行完回填 `sprints/sprint-{序号:03d}-{日期}.done.json`，进入环节 B。
- **多仓（$N \ge 2$）**：
  1. 在 Sprint 文件内填紧凑**分发简表**：`| 仓库 | 涵盖条目 | 前置依赖 / 交接契约 | 回执路径 |`（回执路径 `sprints/receipts/{序号}/{unit}.receipt.json`；同仓两阶段串行用 `{repo}-1`、`{repo}-2`）。
  2. 为每仓/每单元产出 **四块自包含 Markdown 任务卡**（兼容 Trellis 与任意 Harness Plan Mode；`✗` 写入工具专有路径、类路径、SQL/DDL 或改码步骤 → `✓` 仅写 ① 目标 ② 验收 ③ 不做 ④ 契约与红线［全部中枢路径须写 **`{中枢根目录}` 绝对路径**并注明"非当前代码仓"：含 `ADR-ACTIVE.md`、架构边界、存在时的 `UI_GLOSSARY.md`、交接契约与回执路径；无权直写中枢目录时在回复末尾输出 JSON 代码块由人落盘］+ **升级回问条款**：发现须改跨仓契约、宏观架构边界或产品口径 → 立即停下回问 `agile` 侧裁决，禁止私自加中间阶段）。
  3. 执行方回传超精简回执（6 必填 + 3 可选字段，见 `references/sprint-template.md §四` 与 `agile-docs/interfaces/sprint-schema.yaml`）。联调期微调跨仓契约时，就地更新活契约（`references/handoff-template.md`）并在回执 `contract_changed` 写一句话，仅触发下游仓复核。

写完按 §4 做结构化审阅；确认后问"是否将任务卡交付执行？"

### 环节 B：回执审阅与 DoD 核对

- **多仓（$N \ge 2$）**：逐份审阅 `sprints/receipts/{序号:03d}/*.receipt.json`（重点核对 `changed_files`、`checks`、`contract_changed`；若 `contract_changed` 非空，先确认下游仓已复核活契约）。然后跑 `agile.py close [Sprint主名] [中枢根]`（未完成条目逐项显式传 `--move ID`，暂不推进基线时加 `--no-advance-sha`）。脚本校验回执、生成 `.done.json`、合并 `feedback`，并**仅对回执均为 `completed`、无 `contract_changed` 且无顺延未完成条目的仓库推进 `repos.json` 的 `last_sha`**；其余仓库按脚本提示跑 `agile.py drift --mark` 处理。**承接与归属保护**（优先按 manifest `assignments` 定位回执并核对，目录中未声明的多余回执忽略并警告）：①回执 `sprint` 字段必须与本轮一致，串轮或乱写直接拒绝；②只列本仓承接条目，非应承接仓代报他仓条目直接拒绝；③跨仓共同承接（≥2 仓）条目须所有应承接仓覆盖，单仓条目若本仓已交 `completed` 回执却漏列 items 也拒绝（显式 `--move <ID>` 顺延可豁免覆盖检查）。**回执口径（重要）**：顶层 `result` 作用于 `items` 列出的每一个 ID，本仓未列进任何回执的条目也会归入 `moved_next`。同仓“部分完成、部分顺延”官方写法二选一：①单卡场景（推荐）：回执写 `result: "completed"`，`items` **只列已完成 ID**，跑 `close` 时对未完成 ID 显式传 `--move <ID>` 顺延（因含顺延项，该仓 `last_sha` 不会自动推进）；②同仓拆多单元卡（`card` 的 `unit` 用 `{repo}-1`、`{repo}-2`，`repo` 仍填仓 ID）：完成单元交 `completed` 回执列本单元已完成项，未完成单元交 `partial`（或 `blocked`）回执列本单元项，`close` 会按 manifest `assignments` 把同一仓的每份单元回执都读进来逐条聚合。**禁止**只写一份 `result: "partial"` 只列未做完 ID 来保留已做完项（未列出的已做完项同样会被顺延）。
- **单仓（$N = 1$）**：读取 `sprints/sprint-{序号:03d}-{日期}.done.json`（不存在时，单仓允许用户人工确认每条完成情况）。
- **结构校验**：关闭前跑 `agile.py check [中枢根]`，发现阻断错误即停下修复。
- **feedback 处置**：`reason` 展示未完成原因；`issue`/`decision` 路由 `agile-backlog`（已即时处理的勿重复建条目），本环节不代产品裁决。
- **DoD 核对**：逐条过 `agile-docs/DOD.md` 的纯产品/发布级门禁（`✗` 拿"代码已提交""无 TODO/FIXME"或单仓 lint/test/build/Flyway 当 Sprint 门禁 → `✓` 单仓工程校验归各仓库自身负责）。涉及跨仓交接契约但尚未补齐活契约的条目归入 `moved_next`。
- 在本 Sprint 文件追加「条目状态建议」（格式见 `references/sprint-template.md §二`；多仓须与 `agile.py close` 结果一致）。
- 停下问："是否关闭本 Sprint？"

### 环节 C：关闭

1. **改 manifest 状态（只写 JSON，不动 `.md`）**：跑 `agile.py sprint-set-status <序号或主名> closed --root <中枢根> --result "<.done.json 路径或 人工确认>"`。脚本只原子更新 manifest 里的 `status="closed"` 与 `execution_result`，`.md` 视图（本身不含状态字段）与 prompts 一个字节都不重写（`✗` 不要 Edit 手改 `.md` 添加或修改状态行）。存量无同名 `.json` 的纯 `.md` Sprint 先跑一次 `agile.py sprint-migrate <序号或主名> --root <中枢根>`（保留原 `.md` 字节）再执行本命令。
3. **统计快照重算**：跑 `agile.py stats`，输出附进「变更记录」段（条目数 + `S`/`M`/`L` 分布，禁止在旧数字上增量加减）。
4. **发布路由**：提示核对 `agile-docs/releases.json`，问用户"本 Sprint 完成条目是否并入 release 或明确不发布"——**只路由 `agile-backlog` 发布管理入口，不写 `releases.json`**（见 `agile-backlog/references/release-rules.md`）。
5. **归档路由（本技能不碰）**：提示下一步交由 `agile-backlog` 阶段 4 闭环——依据 `.done.json` 同步 `backlog.json` → 处理 `feedback` → 重命名 `.done.processed.json` → 将 Sprint 同名 `.json` manifest、`.md`、`.done.processed.json`、`sprints/receipts/{序号:03d}/` 与 `sprints/handoffs/`（如有）移入 `sprints/archive/`、`sprints/archive/receipts/{序号:03d}/` 及 `sprints/archive/handoffs/`（`.json` 与 `.md` 必须一起移走，避免归档后 manifest 仍被当作活跃 Sprint）。

## 4. 写完即停（结构化审阅）

按 `using-agile/references/probing-protocol.md §四（结构化审阅）` 输出决策点确认清单（重点列：取条依据 / 规模与 `S/M/L` 分布 / 一句话 Sprint 目标 / `drift` 结果 / 仓库与交接契约 × 来源），全部确认前停下等待。

## 5. 硬约束

- 规划文件命名为 `sprints/sprint-{序号:03d}-{日期}.md`（不用 `current.md`）；不顺手改 `VISION.md` / 已有需求文档 / `ARCHITECTURE.md` / `ADR.md`。
- `✗` 纳入 `confirmed: false` 或 `blocked`/`deferred` 条目 → `✓` 仅取 `status == "todo"`（待开发）且 `confirmed == true`。
- `✗` 在规划期静默改文档或手动篡改 `repos.json` `last_sha` → `✓` `drift` 只报不改；`last_sha` 仅由 `agile.py close`（回执全 `completed`、`contract_changed` 为空且无顺延条目）或用户显式 `agile.py drift --mark` 推进。
- `✗` 在任务卡写工具专有路径、类路径、SQL/DDL 或改码步骤 → `✓` 只写四块自包含业务契约卡 + 升级回问条款。
- `✗` 因一处联调微调冻结或作废整轮 Sprint → `✓` 更新活契约并在回执 `contract_changed` 写一句话，仅下游仓复核。
- `✗` 在 Sprint 文件内追踪本地 checkbox、子任务或阻塞 → `✓` 仅「闭环检查」用 `- [ ]` 核对关闭门禁。
- `✗` 写 `RETRO.md` / `RELEASE.md` / `FB-NNN.md` / `backlog.json` / `risks.json` / `releases.json` / `decisions.json` 或预建 `sprints/archive/`（归档目录由 `agile-backlog` 阶段 4 创建）。

## 6. 门禁

- **写前战略与漂移门禁（`gate-protocol.md §一`）**：战略冲突、未界定规则或 `drift` 检出 🔴 漂移 → 停下等用户裁决。
- **技术任务 ADR 门禁（`gate-protocol.md §二 ①`）**：`T-NNN` 涉及架构决策但缺少 ADR 关联 → 停下回 `agile-strategic` 补 ADR。
- **DoD 出口门禁（`gate-protocol.md §二 ③`）**：未过纯产品/发布级 DoD 或 `agile.py check` 报阻断错误 → 停下修复后方可关闭。
