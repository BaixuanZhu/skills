# Backlog 规则（agile-backlog 参考）

## 一、ID 命名约定与 Bug 分流闸门

| ID 前缀 | `type` | 含义 | 示例 |
|---------|--------|------|------|
| `T-NNN` | `技术` | 里程碑、外部依赖、跨仓基础设施 | T-001 工程初始化与网关打通 |
| `F-NNN` | `功能` | 产品功能需求 | F-001 运营登录 |
| `C-NNN` | `改进` | 交互、文案、设计改动 | C-001 优化审批页空状态与提示文案 |
| `B-NNN` | `缺陷` | **仅产品级缺陷** | B-001 支付重复回调重复发货 |

四类条目**平级**进入待办池；不再使用 `US` / `EN` / `EPIC`。风险（`R-NNN`）/ 发布 / 决策（`D-NNN`）不是条目，真源分别见 `risk-rules.md` / `release-rules.md` / `decision-rules.md`。

**Bug 分流闸门**：
- ✗ 纯代码故障、配置或文档小修、测试断言修复、单组件默认属性 bug → **不进 `agile`**，默认直走 Trellis / Harness Plan Mode。
- ✓ 产品级缺陷（影响用户可观察业务行为）→ 建 `B-NNN`。例外：用户明确要求跨仓排期或纳入 `releases.json` 追踪时，允许建 `B-NNN` 入池。

## 二、字段定义

每个条目是 `backlog.json` 中 `phases[].items[]` 的对象：

| 字段 | 必填 | 说明 |
|------|------|------|
| `id` | ✅ | `T-NNN` / `F-NNN` / `C-NNN` / `B-NNN`，零填充 3 位（`refs` 校验支持 3~4 位），全局唯一 |
| `title` | ✅ | 一句话概括（动词 + 名词） |
| `type` | ✅ | `技术` / `功能` / `改进` / `缺陷` |
| `repos` | — | 可选，`string[]`（如 `["api-server", "web-admin"]`）。若 `agile-docs/repos.json` 存在，元素须匹配已登记 ID |
| `size` | ✅ | `S` / `M` / `L`（见下方说明） |
| `priority` | ✅ | `Must` / `Should` / `Could` / `Won't` |
| `status` | ✅ | 英文规范值：`todo` / `blocked` / `deferred` / `completed` / `withdrawn`（默认 `todo`；中文旧值 `待开发`/`阻塞中`/`已后置`/`已完成`/`已撤回` 仅作读取兼容，`backlog-patch` 落盘统一写英文） |
| `refs` | — | 可选，`string[]`，元素须匹配 `T-/F-/C-/B-/ADR-/D-` + 3~4 位数字。`detail` 散文中提及的 ID **必须同步回显到 `refs[]`**（`agile.py check` 仅校验 `refs[]`，零正则） |
| `basis` | — | 规模来源（agent 推荐 / 用户确认）+ 优先级依据（开发顺序 / MoSCoW / 依赖 / ADR 优先级） |
| `confirmed` | ✅ | `true`（已与用户确认）/ `false`（agent 推荐待确认，Sprint 取用前须显式转 `true`） |
| `created_at` | 新条目 ✅ | 立项日期 ISO `YYYY-MM-DD`；存量无法确认留空，禁填迁移日期 |
| `last_reviewed_at` | — | 最近长期待办复核日期 ISO `YYYY-MM-DD`；仅在用户明确保留/调整后写，不早于 `created_at` |
| `planned_sprints` | — | 曾纳入的 Sprint 序号列表（如 `["001", "003"]`），阶段 4 同步时对 `completed` 与 `moved_next` 追加 |
| `detail` | — | 字符串数组，写作规范见 §四 |

**`size` 分档**：
- `S`：单仓局部产品改动（快速通道：可跳过重交接文档，仍须留 `.done.json` 或回执）
- `M`：标准条目
- `L`：高风险或跨仓条目（建议按边界异常 ⑤ 拆分）

跨仓需求只建一条（涉及仓库列在 `repos[]`），不因仓库边界重复建条目或重复定规模。

## 三、优先级排序逻辑

1. **开发顺序（用户指定）**：按用户口述的先后顺序
2. **业务优先级（MoSCoW）**：`Must` > `Should` > `Could` > `Won't`
3. **依赖关系**：被依赖条目优先；跨仓交接在 Sprint 文件「交接契约」段表达（见 `agile-sprint/references/sprint-template.md`）
4. **架构约束**：关联 ADR 的 `T-NNN` 按 ADR 优先级排

## 四、展开规则与写作闸门

满足任一「非显然」条件即在 `detail` 展开：验收行为不能从标题推出、存在特定业务/非功能约束、依赖其他条目/ADR/外部系统。

**`detail` 推荐 4 条 bullet**：
- `目标：` 要解决什么问题
- `验收：` 用户可观察行为（**必有**；`S` 级可精简其余项）
- `不做：` 明确排除范围
- `协作：` 仅跨仓条目填写；散文中出现的任何 `T-/F-/C-/B-/ADR-/D-` ID **必须同步回显到 `refs[]`**

缺陷（`B-NNN`）补写 `复现：`（用户路径）+ `验收：` + `不做：`，不贴堆栈与代码根因。

### 范围 vs 实现（写作闸门）

| ✓ 写（范围 / What） | ✗ 禁止写入（实现 / How，留给 Trellis / Harness Plan Mode） |
|---------------------|-----------------------------------------------------------|
| 用户可观察验收行为 | 代码标识符、类/组件/文件名 |
| 业务与非功能约束 | SQL / DDL / 伪代码 / 具体 API 调用处方 |
| 边界（做什么 / 不做什么） | 代码级根因处方 |
| 依赖关联（同步写入 `refs[]`） | 框架选型或"建议做法"式实现细节 |

反例（✗）：`"在 UserAuthFilter.java 中新增双 SecurityFilterChain bean"` → ✓：`"目标：管理端与用户端访问隔离" / "验收：两套登录态互不影响，管理端仅内网可达"`（关联 `ADR-002` 写入 `refs[]`）。

## 五、状态流转与「可注记不可改写」

```
todo（待开发）──→ completed（已完成，整体交付验收）
  ├─→ blocked（阻塞中，外部/前置阻塞，detail 写明原因）
  ├─→ deferred（已后置，有意延后，暂不入当前规划）
  └─→ withdrawn（已撤回，不参与排序/统计，留痕追溯）
```

**5 态枚举**（`status` 字段）：
- `todo`（待开发）：默认状态，**唯一计入可规划池的状态**；Sprint 闭环时 `moved_next` 回到此态（`priority` 不变）
- `blocked`（阻塞中）：存在阻塞，须在 `detail` 写明阻塞原因；**不计入可规划 `todo` 池，不触发长期待办复核提醒**
- `deferred`（已后置）：有意延后；**不计入可规划 `todo` 池，不触发长期待办复核提醒**
- `completed`（已完成）：整体交付完成（单执行者过 DoD 后阶段 4 同步；多仓由 `agile.py close` 生成 `.done.json` 后走同一路径同步）
- `withdrawn`（已撤回）：不再需要，排除出排序与统计，追加「撤回时间 / 撤回原因 / 决策来源」留痕

**确认状态**（独立于 `status`，`confirmed` 字段）：`true` 已确认 / `false` 待确认（Sprint 取用前须显式转 `true`）。

### 长期待办复核（派生信号）

**长期未完成**：`status == "todo"`、不在任何活跃 Sprint、`created_at` 距今 ≥30 天（`blocked` / `deferred` **不计入**）。曾进入历史 Sprint 仍为 `todo` 的也算，按未归档 Sprint 文件（manifest `items` 或 `.md` 兼容）或 `planned_sprints` 区分「从未纳入 / 曾纳入」。

**待复核**：长期未完成条目中，`last_reviewed_at` 缺失或距今 ≥30 天。年龄始终从 `created_at` 算。

- `agile.py review` 只读列出；`created_at` 未知或非法单列，不参与年龄判定
- 用户明确保留/调整 → 写当天 `last_reviewed_at`；拆分条目继承原 `created_at`，原条目撤回并注替代 ID；只说「知道了」不写复核日期
- ✗ 禁止因年龄自动改优先级、开 Sprint 或撤回

### 已完成条目：「可注记、不可改写」

- **禁止将已完成条目的 `detail` 清空为 `[]`**，至少保留一条最终总结或交接摘要行
- ✓ 后续修订追加注记：`> [YYYY-MM-DD] {变更摘要}。**已完成状态不变**。`
- ✗ 禁止删改旧验收、改规模或篡改关联；若用户裁决废止，状态改 `withdrawn`（已撤回）并保留历史注记

## 六、门禁

详见 `using-agile/references/gate-protocol.md §二 ①`（`T-NNN` 须关联真实 ADR）+ §三 边界异常 ⑤（过大 / `L` 级拆分）。Bug 分流闸门见 §一，写作闸门见 §四。

## 七、文件形态与命令

`agile-docs/backlog.json` 是**唯一 Backlog 文件**。人读概况 = 问 agent 或跑 `agile.py stats`。

### 7.1 结构示例

```json
{
  "schema": 1,
  "phases": [
    {
      "id": 1,
      "title": "止血：下单链路可信",
      "items": [
        {
          "id": "T-001",
          "title": "收紧下单校验并统一错误提示口径",
          "type": "技术",
          "repos": ["order-service", "web-app"],
          "size": "M",
          "priority": "Must",
          "status": "todo",
          "refs": ["ADR-007"],
          "basis": "agent 推荐 / 缺陷止血",
          "confirmed": false,
          "created_at": "2026-11-02",
          "detail": [
            "目标：避免异常下单与内部错误细节外泄",
            "验收：错误提示仅展示用户可读原因，不泄露内部调试信息",
            "不做：不调整支付渠道重试策略",
            "协作：服务端与前端按统一错误码联调（关联 ADR-007）"
          ]
        }
      ]
    }
  ]
}
```

### 7.2 命令

脚本位于**插件 `scripts/` 目录**（非项目目录），均使用 Python 标准库：

```bash
python <插件根>/scripts/agile.py stats      [中枢根]   # 全量重算：规模/状态分布 + 长期未完成/待复核汇总
python <插件根>/scripts/agile.py review     [中枢根]   # 只读列出长期未完成（仅 todo）、Sprint 历史与复核状态
python <插件根>/scripts/agile.py check      [中枢根]   # 结构/日期/repos/refs/Sprint/回填/.done/risks/releases/decisions 校验，有问题返回 1
python <插件根>/scripts/agile.py trend      [中枢根]   # 已关闭 Sprint 趋势：承诺/完成/顺延与反复顺延条目
python <插件根>/scripts/agile.py report     [中枢根]   # 一页纸状态：战略/Backlog/风险/发布/决策/趋势
python <插件根>/scripts/agile.py brief      [中枢根]   # 打印当前阶段与每轮基础注入原文
python <插件根>/scripts/agile.py adr-active [中枢根] [--stdout]  # 从 ADR.md 单向派生只读视图 ADR-ACTIVE.md（仅 Accepted）
python <插件根>/scripts/agile.py drift      [中枢根] [--fetch] [--base <ref>] [--mark <repo> <sha>]  # 只读检查 repos.json 本地仓增量
python <插件根>/scripts/agile.py close      [Sprint主名] [中枢根] [--move ID]... [--no-advance-sha]   # 汇总多仓回执生成 .done.json
```

`check` 跨文件校验覆盖 `sprints/*.done.json`、`refs[]`、`repos[]`（若 `repos.json` 存在）以及三份台账。用 `npx skills` 无脚本安装时，单执行者仍可按 §七.1 手写并在 §七.3 口径下覆盖式全量重算。

### 7.3 统计

统计统一由 `agile.py stats` 全量重算：排除 `status == "withdrawn"`；可规划池仅计 `status == "todo"`（`blocked`/`deferred` 单独统计且不入长期待办）。无脚本时覆盖式全量重算，**禁在旧数字上增量加减**。

### 7.4 历史迁移备注

`PRODUCT-BACKLOG.md` 及 v4.x 双文件早已退役，不再生成或维护；若存量项目仅剩旧文件，按 §二 一次性转写为 `backlog.json`（无法确认的 `created_at` 留空，禁填迁移当天），由 `agile.py check` 兜底。
