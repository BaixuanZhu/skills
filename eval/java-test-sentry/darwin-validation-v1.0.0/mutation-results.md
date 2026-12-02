# 变异检出结果

对 `PricingService` 施加 4 个变异体，运行两候选各自生成的测试套件，统计杀死数。变异只改实现，不改测试。

| 变异体 | 改动 | 旧技能（P） | 新技能（Q） |
|---|---|---|---|
| M1 折扣分支失效 | 删除 `total.compareTo(DISCOUNT_THRESHOLD) >= 0` 整块 | KILLED | KILLED |
| M2 非法数量返回 0 | `quantity <= 0` 时 `return BigDecimal.ZERO.setScale(2)` 而不抛 | KILLED | KILLED |
| M3 结果 scale 改 0 | `setScale(2, HALF_UP)` → `setScale(0, HALF_UP)` | KILLED | KILLED |
| M4 舍入改 DOWN | `allocate` 的 `HALF_UP` → `DOWN` | KILLED | KILLED |
| **基线** | 原始实现 | 21/21 通过 | 19/19 通过 |

原始数据：`mutation-results.json`。

## 结论一：两侧都是 4/4，出现天花板效应

这组变异体对「合并前后」**没有区分度**——任何一套合格的单测都会全部杀死。原因很直接：四个变异体都落在**值 / 分支**层（数值错、分支消失、精度变、舍入变），这是最容易被常规断言命中的一类。

因此本轮 T1 的差异不体现在检出率，而体现在**执行证据与反证的完整性**（见盲评 D4）。

## 结论二：下一轮该换什么变异体

要区分「优秀」与「合格」，变异体必须落在断言不容易覆盖的地方：

| 类型 | 例子 | 为什么现有测试抓不到 |
|---|---|---|
| 副作用删除 | 删掉 `orderRepository.insert(...)` 整行 | 只断返回值的测试全绿 |
| 时序调换 | 先 `insert` 再 `exists` 预检 | 顺序正确性没有断言 |
| 事务注解移除 | 去掉 Service 上的 `@Transactional` | 回滚断言若用了测试级 `@Transactional` 会恒真 |
| 参数构造错位 | 查询条件字段从 `getId` 换成 `getName` | `any()` 放过参数 |
| 异步/缓存时序 | 缓存写入与读取顺序对调 | 没等消费完成就断言 |

这批变异体需要 fixture 里有事务或协作者副作用，本轮的 `PricingService` 是纯函数式的，承载不了——下一轮应扩 fixture（加一个有副作用且带事务的 Service），而不是在现有类上换花样。

## 结论三：杀死样例（证明是断言失败，不是编译错）

M4 在 Q 的套件上的失败原文：

```
Tests run: 19, Failures: 2, Errors: 0, Skipped: 0
allocate_rounds_half_up_when_not_divisible
org.opentest4j.AssertionFailedError: expected: 16.67 but was: 16.66
```

四条变异均为表达式级改动，不引入编译错误；所有 KILLED 都来自断言失败。
