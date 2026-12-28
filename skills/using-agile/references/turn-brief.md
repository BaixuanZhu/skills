# 每轮提示文本（hook 的真源）

`agile.py` 的 `hook-prompt` / `hook-session` 按当前阶段读这里的一段注入上下文；`hook-prompt` 在当日首次发现待复核条目时另读 `review` 辅助块。脚本只判断阶段与提醒条件、不内置文案：改提示词改这个文件即可，不用动代码。

**只被读取的块**：`[agile-brief:阶段]` … `[/agile-brief:阶段]`，其它内容不会进上下文，可以随意写给人看的说明。

## 编写规则

1. **一段只给下一步 + 这一步最容易漏的那条铁律。** 提示是每轮通道，不是技能摘要。
2. **阶段块长度上限约 200 字**。`review` 是低频辅助块，只在有待复核条目且当日未展开时附加，条目明细至多 3 条。
3. **必须带来源指针**（`→ 技能 §节`）。
4. 阶段名与 `agile.py` 的 `detect_stage()` 一一对应，增删阶段要同步改代码与 `tests/`。

阶段判定顺序（先到先得）：

| 阶段 | 判据 | 对应技能 |
|---|---|---|
| `conflict` | `agile-docs/STRATEGY_CONFLICT.md` 存在 | `using-agile §5` |
| `backfill` | `sprints/*.done.json` 存在 | `using-agile §3` → `agile-sprint §3 环节 B/C` → `agile-backlog §3 阶段 4` |
| `active` | 有状态非「已关闭」的 Sprint | `agile-sprint §5`（多仓分发与回执见 `workflow.md §三`）/ `agile-sprint §3 环节 B` / `gate-protocol.md §三 ④` |
| `sprint` | `backlog.json` 有 `todo`（待开发）活条目、无进行中 Sprint | `agile-sprint §2` |
| `init` | 无 `VISION.md` | `agile-strategic §2` |
| `architecture` | 有 `VISION.md`，缺 `ARCHITECTURE.md` 或 `ADR.md` | `agile-strategic §3` |
| `backlog` | 战略齐、`backlog.json` 不存在或没有 `todo`（待开发）活条目 | `agile-backlog §2b` / `agile-backlog §3` |

`review` 是长期待办辅助提醒块，不是第八个路由阶段：它只附加到当前阶段之后，不改变上表任何判据或优先级。

**看最靠后的里程碑，不按层顺序。** 套件允许显式跳层，所以「已有条目」优先于「`VISION.md` 在不在」；进行中 Sprint 同理，优先于建池判定。

[agile-brief:conflict]
有冲突待裁决：读 `STRATEGY_CONFLICT.md` 按表逐项请用户拍板，裁决前不写任何产物（骨架与冲突记录除外），吸收后删除该文件。不要在下一次写文件中"顺手"绕开它。→ using-agile §5
[/agile-brief:conflict]

[agile-brief:backfill]
有未闭环回填：过 DoD 关 Sprint → 同步 backlog 与 feedback → 改后缀 `.done.processed.json` → 将 Sprint `.md`、留痕与 `sprints/receipts/{序号}/` 移入 `sprints/archive/`。机械步骤直接做，仅 issue / decision 停下裁决。→ using-agile §3
[/agile-brief:backfill]

[agile-brief:init]
战略层未起步：走 `agile-strategic` 阶段 A。将收集的最小项目画像写入 `VISION.md`（不写进 `DOD.md`），先读外部已有需求文档补事实，按决策点一次一问，只写 `VISION.md` 后停。决策未确认不落盘。→ agile-strategic §2
[/agile-brief:init]

[agile-brief:architecture]
`VISION.md` 已就绪、架构层缺件：走 `agile-strategic` 阶段 B（C4 + 可选薄硬不变量表）。ADR 过准入门禁（跨仓/高代价，4 行结论 + 约束），用户裁决后落盘并跑 `agile.py adr-active` 刷新派生视图。→ agile-strategic §3
[/agile-brief:architecture]

[agile-brief:backlog]
待办池为空或已耗尽：走 `agile-backlog`。用 `C-NNN` 分类、`size`（`S`/`M`/`L`，无整数点数）、五态、`repos[]`/`refs[]`；纯代码 bug 默认走 Trellis/Harness；`detail` 禁代码处方；确认后写 `backlog.json`。→ agile-backlog §2b
[/agile-brief:backlog]

[agile-brief:sprint]
Backlog 就绪、无进行中 Sprint：走 `agile-sprint`。先确认 Sprint 目标与 `S`/`M`/`L` 组合，核对 `confirmed=false` 排除与活跃风险；多仓先查 `repos.json` 与 `agile.py drift`，产出分发简表与四块任务卡。→ agile-sprint §2
[/agile-brief:sprint]

[agile-brief:active]
Sprint 进行中：执行归 Trellis/Harness；多仓跟进 `sprints/receipts/{序号}/*.receipt.json`，遇边界变动或拟加中间阶段须升级回问；`contract_changed` 仅通知下游。新需求先比对 backlog，关轮走 `agile.py close` 与 DoD。→ agile-sprint §3 环节 B
[/agile-brief:active]

[agile-brief:review]
本轮把下列长期待办简要报告一次：年龄只是复核信号，不代表应撤回；完整清单用 `agile.py review`。用户明确保留 / 调整后才路由 agile-backlog 写 `last_reviewed_at`，只说「知道了」不写；不自动改优先级、开 Sprint 或撤回。→ agile-backlog §3 长期待办复核
[/agile-brief:review]
