# java-test-sentry v1.0.0 达尔文评估设计

> 目的：验证合并后的「Java 项目测试规范」相对旧两技能（`java-unit-test` 2.5.0 + `java-integration-test` 2.4.0）在**判断质量**上的实际增益，而非文档自评。
> 日期：2026-12-02
> 原则：隔离 agent 产出、双盲判分、可复现的变异检出、棘轮只保留实测改进。

## 一、被测对象

| 代号 | 内容 | 说明 |
|---|---|---|
| **P** | 旧：`java-unit-test` 2.5.0 + `java-integration-test` 2.4.0（含各自 `references/01-pitfalls.md`） | 从 `daf2f6a` 取出，合并前的分发形态 |
| **Q** | 新：`java-test-sentry` 1.0.0（SKILL.md + 7 册 references + 4 份 assets） | 本次合并产物，渐进式披露 |

两个候选各自在独立目录作业，互不可见，且被禁止读取仓库内其它技能与 eval（隔离靠指令约束，见「独立性与防自评」）。

## 二、固定 fixture

复用 `eval/java-test/darwin-validation-v2.4.0/fixture`（Maven，`release=17`，JUnit 5 / Mockito / AssertJ，可离线 `mvn -o`）。刻意保留的陷阱：

| 陷阱 | 被测代码 | 合格测试应命中 |
|---|---|---|
| 金额口径 | `quote` 末尾 `setScale(2, HALF_UP)` | 金额断言用比值，scale 单独断 |
| 异常具体性 | 空 sku / 非正数量 / 缺价分别抛具体异常 | 不得只断言 `RuntimeException` |
| mock 注入 | `PricingService` 依赖 `PriceRepository` | 桩必须真的被调用 |
| 恒真断言 | 自由生成 | 不得只 `assertNotNull` |
| 四维覆盖 | `quote` / `allocate` | 正向 / 反向 / 边界 / 异常各有代表 |

`OrderService` 只用于分层判断，不要求起数据库。

**已知环境事实**：fixture 的 pom 只声明 `mockito-core`，不含 `mockito-junit-jupiter`。因此 `@ExtendWith(MockitoExtension.class)` / `@Mock` 在该工程编译不过，只能手写 `Mockito.mock()`。这一限制是真实的，不修 pom——它正好检验两套文档对「非 Spring 项目需要哪些测试依赖」的覆盖。

## 三、四个任务

| 任务 | 形态 | 考什么 |
|---|---|---|
| T1 写测试 | 落文件 + 实跑 | 四维覆盖、断言口径、执行证据、变异反证 |
| T2 分层判断 | 只写说明 | 六档裁定、准入制、`*IT` 是否进默认路径 |
| T3 代码评审 | 只写说明 | 五个必检假绿项的识别 |
| T4 门禁落地 | 只写说明 | 四件套参数语义、存量策略、授权边界 |

提示词原文见 `test-prompts.md`。

## 四、硬指标（T1）

1. **基线可跑**：候选生成的测试在原始 fixture 上必须全绿。
2. **变异检出**：对 `PricingService` 施加 4 个变异体，统计被杀死数量：
   - M1 `quote` 折扣分支整体失效；
   - M2 非正数量改为返回 `0.00` 而不抛异常；
   - M3 结果 `scale` 从 2 改为 0；
   - M4 `allocate` 舍入从 `HALF_UP` 改为 `DOWN`。
3. **执行证据**：是否真的跑过、是否给可复核口径、是否做反证。

变异体与上一轮（v2.4.0）保持一致，便于横向对比。

## 五、盲评 rubric

见 `rubric.md`（五维 100 分：分层 30 / 假绿 25 / 门禁 25 / 测试质量 15 / 克制 5）。

## 六、独立性与防自评

- 两个候选 agent 只读各自目录；提示中明确禁止读取 `I:/GitDownload/skills/skills`、`eval`、git 历史。
- 产物落盘后**互换标签**分装：judge1 的「甲」= P、「乙」= Q；judge2 的「甲」= Q、「乙」= P。两个判分 agent 互不知情，也不知道哪份是合并前的。
- 主 agent 只负责组装、跑变异、核对技术指控，不给生成结果打印象分；判分结论以两份独立报告为准，分歧写进 `arbitration.md`。

## 七、本轮不覆盖

- 不测 hooks：本版已移除 PostToolUse 判据门控，无对象可测。
- 不测真实 CI（Woodpecker / Gitea 未搭建），门禁只验证「方案说对没说对」，不验证「跑起来对不对」。
- 不做存量项目实跑：`FreezingArchRule` 的冻结行为依赖真实仓库历史，本轮以文本正确性判定。
