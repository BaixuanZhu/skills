# 状态检测与路由（using-agile 参考）

## 一、路由决策原则

七阶段路由以中枢 `agile-docs/` 与 Sprint 文件为准；文件存在表示对应规划已产出，不表示内容已验收。`repos.json`、`ADR-ACTIVE.md`、`UI_GLOSSARY.md` 与 `sprints/receipts/{序号}/*.receipt.json` 不新增路由阶段。

**机械判定以代码为准**：`agile.py` 的 `detect_stage()` 按同一批文件归到七个阶段之一，每轮 hook 注入该阶段提示（文案见 `turn-brief.md`）。两者不一致时以代码为准并回改本表——`agile.py brief [中枢根]` 可直接查看判定结果。

**路由注意 — `.done.json`**：扫描 `sprints/*.done.json` 是激活流程第 1 步（必做），先跑 `agile.py check <中枢根>`，失败不关闭；多仓单元回执 `*.receipt.json` 不是 `.done.json`，不能直接触发关轮。合法 `.done.json` 存在即默认执行回填闭环（DoD 关闭 → Backlog 同步 → 反馈处理 → 归档），**不询问"是否先关 Sprint"**。闭环完成后再输出状态表继续常规路由。

检测清单：

| 文件 | 含义 | 负责技能 |
|------|------|----------|
| `agile-docs/VISION.md` | 愿景（含项目画像）已产出 | `agile-strategic`（阶段 A） |
| `agile-docs/ARCHITECTURE.md` | 架构图（C4 + 可选薄硬不变量表）已产出 | `agile-strategic`（阶段 B） |
| `agile-docs/ADR.md` | ADR 决策已产出（章节式，只追加） | `agile-strategic`（阶段 B） |
| `agile-docs/ADR-ACTIVE.md` | ADR 生效只读派生视图 | `agile.py adr-active`（缺失时提示重生成，禁止手改） |
| `agile-docs/UI_GLOSSARY.md` | UI 术语与交互约定（可选，仅面向界面项目） | `agile-strategic` / 用户 |
| `agile-docs/STRATEGY_CONFLICT.md` | 战略冲突待裁决 | `using-agile`（写前门禁生成，裁决吸收后可删） |
| `agile-docs/backlog.json` | 待办池已产出（唯一真源） | `agile-backlog` |
| `agile-docs/repos.json` | 多仓登记表（`schema: 2`，可选；缺失或仅 1 仓 = 单仓交付，登记 1 仓仍可用 `drift`） | `agile-sprint` / 用户（`drift` / `close` 有条件更新 `last_sha`） |
| `agile-docs/risks.json` | 风险台账启用（`R-NNN`，可选） | `agile-backlog` 风险管理入口 |
| `agile-docs/releases.json` | 发布记录启用（可选） | `agile-backlog` 发布管理入口 |
| `agile-docs/decisions.json` | 决策日志启用（可选） | `agile-backlog` 决策记录 |
| `agile-docs/PRODUCT-BACKLOG.md`（无 `backlog.json` 时） | 旧表格格式，待 agent 转写 | `agile-backlog`（旧格式转写） |
| `agile-docs/PRODUCT-BACKLOG.yaml` / `PRODUCT-BACKLOG.json` | v4.x 旧格式 | `agile-backlog`（旧格式转写） |
| `agile-docs/DOD.md` | 完成定义已就绪 | `using-agile`（初始化） |
| `sprints/receipts/{序号}/*.receipt.json` | 多仓执行单元回执（不是整轮 `.done.json`） | `agile-sprint` 核对；关轮时 `agile.py close` 汇总 |
| `sprints/*.done.json` | Sprint 整轮执行结果已回传 | `using-agile`（默认闭环：`agile-sprint` 关闭 → `agile-backlog` 同步 + 归档） |
| `sprints/` 下状态非「已关闭」的 `.md` | 活跃 Sprint | `agile-sprint` |

## 二、三层状态表（using-agile 输出模板）

```markdown
## 项目状态：{project_name}

| 层 | 维度 | 状态 |
|----|------|------|
| 战略 | 愿景（含项目画像） | {VISION.md: ✅/❌} |
| 战略 | 架构图 | {ARCHITECTURE.md: ✅/❌} |
| 战略 | ADR | {ADR.md: N 条（生效 A / 已替代 S）；ADR-ACTIVE.md: ✅/缺失} |
| 战略 | UI 术语（可选） | {UI_GLOSSARY.md: ✅ / 未启用} |
| 战略 | 冲突待裁决 | {STRATEGY_CONFLICT.md: 有（待裁决）/无} |
| 执行 | DoD | {DOD.md: ✅/❌} |
| 执行 | Backlog | {backlog.json: ✅/❌，N 条（size: S/M/L，五态汇总）} |
| 执行 | 风险/发布/决策 | {risks/releases/decisions.json 各自 ✅（活跃 N / 规划中 M / 共 K 条）或「未启用」} |
| 执行 | 长期待办 | {长期未完成 N 条 / 最久 N 天 / 待复核 N 条；创建时间未知 N 条；无则「无」} |
| 执行 | 仓库 / 漂移 | {单仓模式 / repos.json: N 仓（最近 drift: 🟢/🟡/🔴 或 未巡检）} |
| 执行 | 活跃 Sprint | {有/无，文件名} |
| 执行 | 执行回执（多仓） | {无 / sprints/receipts/{序号}/: 已收 X 份（completed/partial/blocked，contract_changed K 项）} |
| 执行 | Sprint 回填 | {sprints/*.done.json: N 个待闭环（闭环后为 .done.processed.json）} |
| 执行 | 执行反馈 | {.done.json feedback: N 条待处理（issue/decision）} |
```

> 长期待办是附加提醒，不是新路由阶段，也不覆盖 `.done.json` 回填 / 冲突 / 活跃 Sprint 的优先级。完整清单跑 `agile.py review`，创建时间未知的条目不用文件修改时间猜年龄。

> ⚠️ 若检测到 >1 个活跃 Sprint（状态非「已关闭」），警告并请用户选择关闭/合并其一后再继续。

> ⚠️ 检测到 `backlog.json` 不存在、而旧 `PRODUCT-BACKLOG.*` 存在时：由 agent 一次性转写成 `backlog.json`（见 `agile-backlog/references/backlog-rules.md §七.4`）。

## 三、路由决策

| 用户表态 / 检测结果 | 路由到 |
|----------|--------|
| `STRATEGY_CONFLICT.md` 存在（待裁决） | 先裁决冲突再继续（`references/gate-protocol.md §一`） |
| `VISION.md` ❌ | `agile-strategic` 阶段 A |
| `VISION.md` ✅ 但 `ARCHITECTURE.md` 或 `ADR.md` ❌ | `agile-strategic` 阶段 B（写后跑 `agile.py adr-active`） |
| 战略层已就绪 + 想拆待办 | `agile-backlog` |
| 纯代码故障 / 配置或文档小修 / 测试断言修复 / 单组件默认属性 bug | 默认直走 **Trellis / Harness Plan Mode**（仅跨仓排期或 `releases.json` 追踪例外入 `agile-backlog` `B-NNN`） |
| 想梳理长期待办 / hook 报告待复核 | `agile-backlog`「长期待办复核」独立入口；只报告与按裁决更新，不自动撤回或开 Sprint |
| Backlog 非空 + 想开冲刺 | `agile-sprint` |
| 多仓分发 / 漂移巡检 / 收取单元回执 | `agile-sprint`（`agile.py drift`、四块任务卡、`sprints/receipts/{序号}/`；不关整轮） |
| 多仓要求关轮 | `agile-sprint` 调 `agile.py close` 生成 `.done.json`，过 `check` 后进回填闭环 |
| 想改已有文档（任意类型） | `using-agile §6` 变更协调（按 `change-matrix.md` 路由到对应业务技能） |
| `.done.json` 存在（任意 Sprint 状态） | **默认执行回填闭环**：`agile-sprint` 关闭（如未关闭）→ `agile-backlog` 同步 + 反馈处理 → `.done.processed.json`、`sprints/receipts/{序号}/` 与 `sprints/handoffs/`（如有）归档至 `sprints/archive/` |
