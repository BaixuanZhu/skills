# 初始化模板（using-agile 参考）

## 一、目录骨架（最终结构）

```
project-root/
├── agile-docs/                    # 战略 + 执行层文档（单一中枢）
│   ├── VISION.md                  # [战略层] 由 agile-strategic 阶段 A 产出（含项目画像）
│   ├── ARCHITECTURE.md            # [战略层] 由 agile-strategic 阶段 B 产出（C4 + 可选薄硬不变量表）
│   ├── ADR.md                     # [战略层] 由 agile-strategic 阶段 B 产出（章节式，只追加）
│   ├── ADR-ACTIVE.md              # [只读派生] 由 agile.py adr-active 生成，禁止手改
│   ├── UI_GLOSSARY.md             # [可选] 仅面向用户界面的项目启用（ui-glossary-template.md）
│   ├── backlog.json               # [执行层] 唯一 Backlog 文件，由 agile-backlog 产出
│   ├── repos.json                 # [可选] 多仓登记表（schema 2，缺省 = 单仓模式）
│   ├── risks.json                 # [可选] 风险台账（缺省 = 未启用）
│   ├── releases.json              # [可选] 发布记录（缺省 = 未启用）
│   ├── decisions.json             # [可选] 决策日志（缺省 = 未启用）
│   ├── DOD.md                     # [执行层] 完成定义（本技能初始化生成模板）
│   └── interfaces/
│       └── sprint-schema.yaml     # Sprint 接口契约（本技能初始化生成）
└── sprints/                       # 短周期工作区（与 agile-docs 平级，初始为空）
    ├── handoffs/                  # [按需] 跨仓活契约 sprint-{序号:03d}-H{nn}.md
    ├── receipts/
    │   └── {序号:03d}/            # [仅多仓 N ≥ 2] 执行单元回执 *.receipt.json
    └── archive/                   # 已闭环 Sprint .md + .done.processed.json + receipts/{序号:03d}/ + handoffs/
```

> 以上为 `agile-docs/` 与 `sprints/` 的**最终结构**。初始化时**只建目录 + `DOD.md` + `interfaces/sprint-schema.yaml`**，不创建任何业务文档或可选文件占位（`VISION.md` / `ARCHITECTURE.md` / `ADR.md` / `ADR-ACTIVE.md` / `UI_GLOSSARY.md` / `backlog.json` / `repos.json` / `risks.json` / `releases.json` / `decisions.json` 均在对应阶段实际产出）——占位文件会让文件存在性路由误判状态已就绪。

多仓共用一个中枢根目录，执行仓库不重复初始化此骨架；已有需求文档（PRD / 轻量功能说明）保持原位，通过路径引用，不在中枢复制第二份。

## 二、DOD.md 模板（完成的定义，占位待确认）

```markdown
# 完成的定义 (DoD)

> 本模板由 using-agile 生成，请逐条确认 / 增删。DoD 是 Sprint 的**独立出口门禁**，关闭 Sprint 前必须逐条验证。
> 仅覆盖产品与发布级出口标准；代码提交、TODO 清理与单仓 lint / test / build / Flyway 归执行工具（Trellis / Harness Plan Mode）。

## 任务完成标准（每个条目关闭前须全部满足）
- [ ] 用户可观察验收现象通过（含无未授权新增中间阶段）
- [ ] 已核对执行回执 `checks`（或单仓 `.done.json`）中的验证摘要与 skipped 原因，及 `changed_files` 范围
- [ ] 受影响的顶层文档（`VISION.md` / `ARCHITECTURE.md` / `ADR.md`）与 `> 基线日期` 已同步（或明确豁免）
- [ ] 用户或其明确授权的验收者已确认验收（执行者自报 `completed` 不算验收）

## Sprint 完成标准（关闭 Sprint 前须全部满足）
- [ ] 所有承诺任务已处置：通过上述「任务完成标准」，或明确退回 Backlog / 延续下 Sprint（`moved_next`）
- [ ] 回执 `contract_changed`（如有）已由下游核对
- [ ] 可发布增量已登记 `releases.json`（或明确不发布，见 `agile-backlog/references/release-rules.md`）

## 跨仓库协作边界（仅多仓 N ≥ 2 启用，单仓删除本节）
- 仓库登记：唯一真源 `agile-docs/repos.json`（`schema: 2`），不存校验命令；缺失或仅登记 1 仓均走单仓交付（登记 1 仓仍可用 `drift`）。
- 分发与回执：Sprint 内附多仓分发简表与四块自包含任务卡；各单元交 `sprints/receipts/{序号}/{unit}.receipt.json`（6 必填 + 3 可选，字段见 `interfaces/sprint-schema.yaml`），无权直写时在回复末尾输出 JSON 代码块由人落盘。
- 关轮与边界：由中枢 `agile.py close` 汇总整轮 `.done.json`；`contract_changed` 仅通知下游核对，不自动作废无关单元回执。
```
