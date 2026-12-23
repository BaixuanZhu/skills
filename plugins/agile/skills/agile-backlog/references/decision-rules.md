# 决策日志规则（agile-backlog 参考）

`agile-docs/decisions.json` 是决策记录唯一真源。**文件不存在 = 尚无需要留痕的裁决，不建空文件**。跨技能流转全貌见 `using-agile/references/workflow.md`，本文件定义边界、字段与口径。

## 与 `ADR.md` 的边界

| 归属 | 内容范围 |
|------|----------|
| `decisions.json` | 产品范围、UI 文案/交互取舍、后置/暂停/「不做」、方向替代 |
| `ADR.md` | 跨仓/跨模块一致性、改错代价高的架构/技术约束 |

涉及架构决策时，`decisions.json` 仅在 `refs[]` 保留 `ADR-NNN` 短指针，**严禁复制 ADR 技术正文或写代码改动方案**。

## 一、结构与字段

```json
{
  "schema": 1,
  "decisions": [
    {
      "id": "D-001",
      "decision": "首版不做分销",
      "outcome": "不做",
      "status": "superseded",
      "superseded_by": "D-002",
      "basis": "用户裁决：MVP 聚焦核心链路",
      "date": "2026-11-07",
      "refs": ["F-002"]
    },
    {
      "id": "D-002",
      "decision": "分销能力改为二期启动，先做邀请码统计",
      "outcome": "替代",
      "status": "active",
      "basis": "用户裁决：替代 D-001，数据约束见 ADR-008",
      "date": "2026-11-20",
      "refs": ["D-001", "C-003", "ADR-008"]
    }
  ]
}
```

| 字段 | 必填 | 说明 |
|------|------|------|
| `id` | ✅ | `D-NNN`，零填充 3 位，全局唯一 |
| `decision` | ✅ | 裁决内容一句话 |
| `outcome` | ✅ | `做` / `不做` / `后置` / `暂停` / `替代` |
| `status` | 新条目 ✅ | `active` / `superseded` |
| `superseded_by` | 条件必填 | `D-NNN`：`status == "superseded"` 时**必填**；`status == "active"` 时**禁止填写** |
| `basis` | ✅ | 依据 + 裁决来源（用户裁决 / agent 推荐，用户授权） |
| `date` | ✅ | 裁决日期 ISO `YYYY-MM-DD` |
| `refs` | — | 可选，`string[]`（合法 `T-/F-/C-/B-/ADR-/D-` + 3~4 位数字） |

## 二、何时记

| 来源 | 时机 |
|------|------|
| `feedback.decision` 裁决 | 阶段 4 处理反馈时裁决完即记；`outcome` 为 `做` / `替代` 且需交付时再建条目 |
| L3 变更裁决 | `change-matrix` L3 用户拍板后记 |
| 用户主动 | 说「记录决策」时 |

**「明确忽略」= `outcome: "不做"`，必须留痕**。

## 三、口径

- 只记裁决结果，不记讨论过程（讨论素材留对话；技术约束归 `ADR.md`）
- **替代旧决策**：新建一条（`status: "active"`），并把旧条目更新为 `status: "superseded"` + `superseded_by: "D-NNN"`——**只改状态与指针，严禁改写旧决策文本**
- agent 推荐未经用户确认的不记；用户说「你看着办」按推荐执行的，记 `basis: "agent 推荐，用户授权"`

## 四、命令

结构与引用校验随 `agile.py check`；最近裁决进 `agile.py report`。
