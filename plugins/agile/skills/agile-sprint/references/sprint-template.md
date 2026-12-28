# Sprint 模板（agile-sprint 参考）

Sprint 是全项目共享计划，不记录执行方的本地 checkbox 或子任务。按仓库数自然分流：单仓（$N = 1$）只保留「单仓回填」段，多仓（$N \ge 2$）保留「多仓分发与回执」段。

## 一、Sprint 文件命名

    sprints/sprint-{序号:03d}-{起始日期}.md

- **序号**：同时扫描 `sprints/` 与 `sprints/archive/` 下已有 `sprint-NNN-*.md`，取两处最大序号 +1；两处全空才从 `001` 起（三位补零，防归档后撞号）
- **起始日期**：ISO `YYYYMMDD`（如 `sprint-001-20261223.md`）

### 受控生成（推荐入口，避免符号转义与逐字一致问题）

用 `agile.py sprint-render --input <spec.json> --root <中枢根>` 一次生成 Sprint manifest（同名 `.json`，**机器真源**）、Sprint `.md`（由 manifest 渲染的**人读视图**）与各卡独立 prompt（`sprints/handoffs/prompts/{stem}-{unit}.md`，其中 `stem` = `sprint-{序号:03d}-{日期}`，例如 `sprint-018-20261228-web-app.md`，与 manifest `blocks[unit]` **逐字相等、末尾恰好一个换行**）。不要把大段含反引号/`{花括号}` 的 Markdown 经 Bash 命令行或 Python f-string 拼接——Bash 直写受保护的 manifest / `.md` / `backlog.json` 会被插件 PreToolUse 钩子拦截；后续改状态只跑 `agile.py sprint-set-status <序号或主名> <planned|closed>`，不要 Edit 手改 `.md` 或 prompt（`check` 会报视图/prompt 与 manifest 摘要不一致）。改卡内容请改 `spec.json` 后加 `"overwrite": true` 重跑 `sprint-render`（会自动清理该 Sprint 不再使用的旧 unit prompt 文件）。

`spec.json` 关键字段：`seq`（序号）、`date`（`YYYYMMDD`）、`theme`（主题）、`goal`、`period`、`status`（默认 `planned`，兼容中文输入）、`overwrite`（默认 `false`，同名不覆盖）、`cards[]`（每项 **`repo`（承接仓库 ID，多仓时必填且必须在 `repos.json` 注册）**、`unit`（单元标识，多仓推荐与 `repo` 相同）、`items` 条目 ID 数组、`goal`、`acceptance`、`non_goals`、`contract`；`brief_rows` 可选，不传则自动按卡汇总多仓简表）。多仓卡若省略 `repo`，只有当 `unit` 本身就是 `repos.json` 已注册仓库 ID 时才接受，否则会拒绝渲染（防止把 `"server"` 这类简写当成假仓写进 assignments 导致 close 死锁）。清单行 `- <ID> 标题 (<size>)` 由脚本从 `backlog.json` 自动拼装。状态词支持英文 `planned`/`closed` 与兼容中文 `规划完成`/`已关闭`（读取双兼容；模板下方中文示例同属合法值）。卡正文任何行禁止以 `- <条目ID>` 起行（生成器直接报错拒绝）。

存量纯 `.md` Sprint（无同名 `.json` manifest）需要改状态或参与严格对账时，先跑 `agile.py sprint-migrate <序号或主名> --root <中枢根>`：原 `.md` 字节保持不变、卡正文按切片原样收进 `blocks` 并对齐缺失 prompt，迁移后即可直接用 `sprint-set-status`。

## 二、Sprint 文件模板

> 注：下模板仅为 `sprint-render` 生成的 `.md` 视图示意——**不含 `- 状态:` 与 `- 执行结果:` 字段**（状态与执行结果只存在同名 `.json` manifest 里，关轮不改写本 `.md`）。

```markdown
# Sprint: {主题中文描述}

- 文件名: sprint-{序号:03d}-{日期}
- 周期: {YYYY-MM-DD} ~ {YYYY-MM-DD}
- 目标: {一句 Sprint 目标}
- 规模: 共 {X} 条（S={a} / M={b} / L={c}）
- 来源: agile-docs/backlog.json（status == "todo" 且 confirmed == true，按 priority 排序）
- 消费方: {单仓：本文件 + 四块任务卡；多仓：分发简表 + 按仓四块任务卡}

> 状态、执行结果与多仓承接元数据只维护在同名 `.json` manifest 中；本文件仅展示计划与任务卡内容，不随状态流转改写。

## 任务清单

- T-001 {标题} (M) → ADR-{NNN}
- F-001 {标题} (M)
- B-001 {标题} (S)
- C-001 {标题} (S)
...

> 括号内为 `S`/`M`/`L`（无整数估算）。`backlog.repos` 为可选仓库 ID 数组（单仓可省略或写单元素数组）；跨仓业务条目仍只保留 1 条且仅计 1 次（`a + b + c == X`），涉及的仓库在「分发简表」中映射。ID 兼容 `T-`/`F-`/`B-`/`C-` 等前缀。

## 多仓分发与回执（仅 N ≥ 2 时保留）

| 仓库 | 涵盖条目 | 前置依赖 / 交接契约 | 回执路径 |
|------|----------|---------------------|----------|
| api-server | T-001, F-001 | —（产出 H-001：`sprints/handoffs/sprint-{序号:03d}-H01.md`） | `sprints/receipts/{序号:03d}/api-server.receipt.json` |
| web-app | F-001, B-001, C-001 | 依赖 api-server · H-001 | `sprints/receipts/{序号:03d}/web-app.receipt.json` |

> 表内交接与回执路径均为相对规划中枢根路径，投喂任务卡时须替换为 `{中枢根目录}` 绝对路径。同仓两阶段串行使用 `{repo}-1`、`{repo}-2` 作为 `{unit}`。交接契约文档按 `references/handoff-template.md` 维护（活契约，联调微调时在回执 `contract_changed` 写一句话触发下游复核）；已有版本化契约时直接填其路径，不另建副本。`S` 级单仓任务跳过重交接文档。

## 任务卡（每仓/每单元 1 张，四块自包含）

> 兼容 Trellis 与任意 Harness Plan Mode。`✗` 写入工具专有目录、类名路径、SQL/DDL 或逐步改码步骤 → `✓` 只写业务结果、可观察验收、Non-goals 与契约红线。**跨仓投喂时，把下方 `{中枢根目录}` 替换为规划中枢的实际绝对路径，避免执行 Agent 把契约或回执误读/误写进当前代码仓。**

### 任务卡：{unit}（涵盖：{条目 ID 列表}）

1. **目标**：{要达成的业务结果}
2. **验收**：{用户可观察的验收现象}
3. **不做**：{明确 Non-goals，避免范围蔓延}
4. **契约与红线**（以下路径均位于**规划中枢**，不是当前执行代码仓）：
   - 决策基线：`{中枢根目录}/agile-docs/ADR-ACTIVE.md`（若 `ADR.md` 存在，默认喂此文件）
   - 架构边界：{与本仓相关的边界约束}
   - UI 术语：`{中枢根目录}/agile-docs/UI_GLOSSARY.md`（存在且涉及 UI 仓库时列出；否则删除此行）
   - 交接契约：{`{中枢根目录}/sprints/handoffs/sprint-{序号:03d}-H01.md` 或已有版本化契约路径；无则写"无"}
   - 回执路径：`{中枢根目录}/sprints/receipts/{序号:03d}/{unit}.receipt.json`（仅多仓；**禁止写进执行代码仓**；无权直写中枢目录时，在回复末尾输出 JSON 代码块由人落盘）
   - **升级回问条款**：执行中发现必须改跨仓契约、宏观架构边界或产品口径 → 立即停下回问 `agile` 侧裁决，禁止私自加中间阶段。

## 回填要求（仅单仓 N = 1 时保留）

执行完毕后生成 `sprints/sprint-{序号:03d}-{日期}.done.json`（与本文件同名同目录；字段与校验规则见 `agile-docs/interfaces/sprint-schema.yaml`）：

```json
{
  "completed": ["T-001", "F-001", "B-001"],
  "moved_next": ["C-001"],
  "feedback": [
    {"item": "C-001", "type": "reason", "note": "第三方配额不足，需产品确认降级方案"}
  ]
}
```

- 仅允许填写「任务清单」中出现的 ID；未出现在 `completed`/`moved_next` 的条目在 DoD 关闭时归入 `moved_next`。
- `feedback` 可选（`reason` / `issue` / `decision`）；风险、缺陷或需产品裁决事项可随时路由 `agile-backlog`，不必等 `.done.json`。

## 闭环检查（关闭前逐项核对，全部通过方可关闭）

- [ ] 多仓：已审阅全部 `sprints/receipts/{序号:03d}/*.receipt.json`（`changed_files` / `checks` / `contract_changed`），并已跑 `agile.py close [Sprint主名] [中枢根]` 生成 `.done.json`（未完成项用 `--move ID`）
- [ ] 单仓：关联 `.done.json` 已存在并读取（或用户人工确认）
- [ ] 已跑 `agile.py check [中枢根]` 且无阻断错误
- [ ] `agile-docs/DOD.md` 纯产品/发布级门禁全部通过
- [ ] 统计快照已重算（`agile.py stats` 输出附在「变更记录」段，含条目数与 `S`/`M`/`L`）
- [ ] 已运行 `sprint-set-status` 将 manifest `status` 改为 `closed` 并写入 `execution_result`（只改 JSON，`.md` 保持原样）

## 条目状态建议（环节 B DoD 关闭时追加，规划时不写）

- T-001：已完成（DoD 全部通过）
- F-001：已完成（DoD 全部通过）
- B-001：已完成（DoD 全部通过）
- C-001：移至下个Sprint（未过：{具体 DoD 条目}）

> 关闭后本文件为只读历史。`agile-backlog` 阶段 4 依据 `.done.json` 同步 `backlog.json`、处理 `feedback`、改后缀 `.done.processed.json`，并将本文件、`.done.processed.json`、`sprints/receipts/{序号:03d}/` 与 `sprints/handoffs/`（如有）移入 `sprints/archive/`、`sprints/archive/receipts/{序号:03d}/` 及 `sprints/archive/handoffs/`。

## 变更记录（关闭后追加，按时间顺序）

| 时间 | 变更 | 来源 |
|------|------|------|
| {YYYY-MM-DD HH:MM} | Sprint 关闭：本批完成 {N} 条 / 移下 Sprint {M} 条 / 反馈 {K} 条 | agile-sprint 关闭环节 |
| {YYYY-MM-DD HH:MM} | 统计快照：总 {X} 条（S={a} / M={b} / L={c}）/ 待开发 {t} / 阻塞 {b2} / 已后置 {d} / 已完成 {f} | `agile.py stats` 输出 |
| {YYYY-MM-DD HH:MM} | {其它裁决/追加注记} | {用户裁决 / agent 推荐} |
```

## 三、环节定义

Sprint 生命周期 3 环节（规划与分发 / DoD 关闭 / 关闭）见 `SKILL.md §3`，本文件不重复。

## 四、回执与 .done.json 契约

- **多仓超精简回执**（`sprints/receipts/{序号:03d}/{unit}.receipt.json`）：
  - 6 必填字段：`sprint`、`repo`、`items`、`result`、`summary`、`changed_files`
  - 3 可选字段：`checks`、`contract_changed`、`feedback`
  - **`result` 口径**：`result` 作用于 `items` 里列出的每个 ID，未列出的本仓条目会顺延。同仓部分完成时：回执写 `result: "completed"` 且 `items` 只列已完成 ID，`close` 对未完成项传 `--move <ID>`；或拆 `{repo}-1`、`{repo}-2` 多单元卡各交回执。**不要**用单份 `partial` 只列未完成 ID（已完成项会因未列出而一并顺延）。
  - 完整字段类型、枚举与校验规则见 `agile-docs/interfaces/sprint-schema.yaml`（源模板：`using-agile/references/sprint-schema.yaml`），本文件不复制完整 schema。
  - `agile.py close [Sprint主名] [中枢根]` 校验回执、生成 `.done.json`、合并 `feedback`，并仅对所有回执均为 `completed` 且 `contract_changed` 为空的仓库推进 `repos.json` 的 `last_sha`（其余仓库提示运行 `agile.py drift --mark`）。
- **整轮 `.done.json`**：单仓执行完直接生成，多仓由 `agile.py close` 生成；生命周期与格式见 `agile-docs/interfaces/sprint-schema.yaml`。
