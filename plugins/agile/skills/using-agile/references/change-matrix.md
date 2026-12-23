# 变更传播矩阵（using-agile §6 变更协调参考）

## 一、变更 → 影响面

| 改动源 | 影响面（须同步检查） |
|----------|---------------------------|
| 改 `VISION.md`（含项目画像 / 核心原则 / 红线） | 更新 `> 基线日期：YYYY-MM-DD`；核对 `backlog.json` 排序逻辑与对齐基准、`ARCHITECTURE.md` 边界 |
| 改 `ARCHITECTURE.md`（C4 / 薄硬不变量） | 更新 `> 基线日期：YYYY-MM-DD`；核对关联 ADR、跨仓契约、Sprint `T-NNN` |
| 改 `ADR.md`（技术选型 / 替代旧决策） | **重跑 `agile.py adr-active` 刷新 `ADR-ACTIVE.md`**；核对关联 `T-NNN`、Sprint 任务、`ARCHITECTURE.md` |
| 改 `UI_GLOSSARY.md`（可选） | 核对 UI 类待办验收描述与活跃 Sprint 任务卡措辞 |
| 改 `repos.json`（增删仓 / 分支 / 重置 `last_sha`） | 核对活跃 Sprint 多仓分发简表与下次 `agile.py drift` 基线 |
| 收到回执 `contract_changed` | **仅通知下游仓库核对**（更新任务卡或新排衔接条目），不自动作废无关单元回执 |
| 改 Backlog 条目（`backlog.json`） | 所在 Sprint 规划与 `refs[]` 引用完整性 |
| 加新任务到 Backlog（Sprint 执行中） | 进池等待下个 Sprint，校验与 `VISION.md` / 外部需求文档 / `ADR.md` 对齐 |
| 登记/处置风险（`risks.json`） | 活跃 Sprint 是否纳入应对条目；已发生时 `hit_ref` 关联条目 |
| 组版本/发布（`releases.json`） | `items` 引用条目须存在；已发布后 `items` 不改写 |
| 记决策（`decisions.json`） | `refs` 关联条目；`outcome=做` 需转条目 |
| 关 Sprint | `backlog.json` 对应条目 `status` 更新；归档 Sprint `.md` + `.done.processed.json` + `sprints/receipts/{序号}/` |
| 改 `DOD.md` | Sprint 出口检查、已完成条目复核 |

## 二、变更分级（先分级再动手）

| 级别 | 判定 | 动作 |
|------|------|------|
| **L1 措辞级** | 改标题/描述/验收措辞，不影响排序、体量（`S`/`M`/`L`）、架构边界、优先级 | 就地改，**不重访**；结构化审阅时一句带过 |
| **L2 同层级** | 影响同层多个条目（如改核心原则、改条目优先级/体量、增删同层条目） | 只对**受影响维度**做增量问询，其余复用现有文档；改完就地更新 |
| **L3 跨层/战略级** | 改定位/使命/战略红线，或触发 ADR 替代，或影响面跨下游（如 Backlog → Sprint） | 走完整问询 + 变更传播评估；跨层按依赖顺序逐层路由 |

分级只决定「重访粒度」，走向（更新 or 继续）始终由用户表态。

## 三、增量问询（L2 适用）

- **L2 不做整层重访**，只重问受影响维度：读现有文档，产出「已确认 vs 受影响」清单，仅对后者用选择题问（`references/probing-protocol.md §一`）。
- 未受影响的已确认结论直接复用，不重复确认（`references/probing-protocol.md §三`）。

## 四、下游影响评估（变更层 → 下游是否需改）

作为**结构化审阅清单的一项**落地，不单独成环节：

| 变更层 | 下游评估点 |
|----------|-----------|
| `VISION.md` / `ARCHITECTURE.md` 变更 | `> 基线日期` 是否已更新；下游 `backlog.json` 排序、契约约束与活跃 Sprint 是否需对齐 |
| `ADR.md` 被替代 | `ADR-ACTIVE.md` 是否已由 `agile.py adr-active` 重建；关联 `T-NNN` 与 Sprint 任务是否需调整 |
| Backlog 条目体量（`S`/`M`/`L`）/ 优先级 / 状态变更 | 活跃 Sprint 是否引用该条目？引用则评估目标与 `S`/`M`/`L` 组合是否仍合理 |
| Backlog 增删条目 | 活跃 Sprint 任务清单是否受影响（删掉已纳入条目 → Sprint 需重规划） |
| 回执含 `contract_changed` | 哪些下游仓库依赖该契约？列出待核对清单通知下游，不作废无关单元回执 |

**评估产出**：结构化审阅清单中追加一行「下游影响：{下游} 需/不需调整，理由 {…}」。需调整 → 给调整建议，**由用户裁决是否触发下游重规划**。

## 五、处理原则

- 影响面**先列后改**，不静默全量重写；绝不静默修改外部业务仓库。
- ADR 修改走 `references/gate-protocol.md §二 ②`（替代而非篡改），改后必跑 `agile.py adr-active`。
- 改完后回到 `using-agile` 做状态检测。
