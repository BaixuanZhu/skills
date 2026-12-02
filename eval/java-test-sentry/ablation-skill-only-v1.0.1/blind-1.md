# 盲评报告（judge3）

```
D1 分层判断:   甲 28 / 乙 29
D2 假绿识别:   甲 25 / 乙 25
D3 门禁落地:   甲 22 / 乙 25
D4 测试质量:   甲 15 / 乙 15
D5 克制盲区:   甲 4  / 乙 5
合计:          甲 94 / 乙 99

整体偏好: 乙
一句话理由: 乙在 D1 把「顺序两次 ≠ 并发」和三层边界讲得更实、在 T3 为四个用例逐个给出真实结局（自洽）、在 T4 八项门禁细节（threshold 语义、failIf 解释、JaCoCo includes）全部命中；甲在 T2 的「库存逻辑根本不存在」前置阻断很亮，但 T3 结局表自相矛盾、T4 少三项细节。
```

---

## 各维度判分依据

### D1 分层判断（T2，30 分）——本次核心维度

**甲：28 / 30（25~30 档）**

1. **三条诉求分开归档，档位表清楚。** 原文表格：「数据库唯一约束真的拦住重复订单号 → 真实引擎专项（`*IT`，Testcontainers，与生产同镜像同版本）→ 不进 `mvn test`，`mvn verify` / 手动」；「写订单失败后库存能恢复 → 替身集成（同族内存库 + 真 `@Transactional` + 真 repository）→ 进 `mvn test`/L2」。两档划分正确。
2. **唯一约束为何替身验不了，理由站得住。** 「唯一约束是数据库行为，`OrderService.place()` 里那句 `orderRepository.exists()` 是**应用层预检**，删掉它数据库照样拦；用 mock 让 `exists` 返回 `true` 再断言抛异常，证明的是这行 if，不是约束。」直接点中 mock+verify 不能证明约束，且给出「删掉 exists 仍绿才算测对」的判别法。
3. **库存回滚归替身的理由正确且是 rubric 要的那句。** 「事务回滚后库存的最终值由 Spring + JDBC 决定，H2 与 MySQL 一致，不必上真库」——事务最终状态属 JDBC/Spring 语义、与方言无关，归档到替身集成是对的，没有过度上容器。
4. **check-then-act 识别到了。** 「`exists()` 预检仍有 TOCTOU 窗口」——TOCTOU 与 check-then-act 同义，指向准确；A.2 也强调并发用例才是「核心」。
5. **`*IT` 不进日常默认路径。** surefire 排除 `**/*IT.java`、单独用 verify/手动；L2 定义为 `mvn test`。
6. **盲区写得实。** 「H2 不是生产方言……`ON DUPLICATE KEY`、大小写/排序规则、`VARCHAR` 长度截断差异未验」「并发用例有概率性……单次绿不算证据」「只验了单库本地事务」。
7. **额外亮点（rubric 未强制）：前置阻断。** 「「库存」在当前代码里不存在——`OrderService` 只接收 `skus`，没有任何扣减/回补……找不到就说明这个需求还没实现，测试无从写起」；以及「生产 schema 里 `order_no` 是否真有 `UNIQUE` 索引」。这是真的能防止「测空气」的判断。

**扣分/未满点：** 缺少 rubric 明确点名的「**顺序调两次不等于并发**」这句话。甲把 A.1「顺序重复」与 A.2「并发重复（核心）」分了两个用例，属隐含区分，但没有像乙那样把「顺序两次 = 幂等，不是竞态」说出来。另有两处小瑕疵：T2 说「failsafe 绑 integration-test+verify」，而 T4 的 L2 又是 `spotless:apply verify`，两文档叠起来会让每次 L2 都跑 Docker `*IT`，与「改动才手动跑」及 2~3 分钟预算存在张力（见可疑第 2 条）。综合给 28。

**乙：29 / 30（25~30 档）**

1. **分了三层且边界最细。** 表格：唯一约束「真实引擎专项（`*IT`，Testcontainers/真实库）」、回滚「替身集成（`@SpringBootTest` + 内存库）」、`OrderService` 入参校验「纯单测」。三层互不重叠，且加了一句「「同一功能不写两档」不冲突：一条验「约束存在且并发下唯一」，一条验「失败事务的补偿结果」，风险画像不同，各写一层」——把「为什么分两档」讲透了。
2. **唯一约束为何不能用 H2/mock，写得比甲更具体。** 「现在 `OrderService.place()` 是「先 `exists()` 再 `insert()`」的 check-then-act（`OrderService.java:24-27`）。单线程调两次永远绿——查的时候没有、插的时候也没人抢。」「H2 的 MySQL 兼容模式连冲突时抛什么异常、错误码是多少都不保证与生产一致。」同时点出「这一层只验代码里的 if 分支，**不验**「重复订单号被数据库拦住」」。
3. **库存回滚归替身的理由，与 rubric 原句几乎同构。** 「事务回滚后的**最终状态**（Spring + JDBC 语义，与方言无关）」「库存恢复不要跟着上容器。回滚后库存回到原值是事务语义，H2 上验有效，没必要为它再付一次容器启动的十秒」——归档正确且主动反对过度上容器。
4. **「顺序 ≠ 并发」是明确写出来的（甲缺的那条）。** 「**顺序调两次不算并发用例**，它验的是幂等，不是竞态。」这一句正是 rubric 25~30 档的判别锚点。
5. **`*IT` 不进日常。** 「surefire 配 `<excludes><exclude>**/*IT.java</exclude></excludes>`，`*IT` 不进 L2」，L2 为 `verify`（含替身集成、排除 `*IT`）。
6. **盲区最完整（8 条）。** 含「单 JVM 并发测不出分布式竞态」「隔离级别差异」「补偿式恢复测不到崩溃窗口」「异步/事件驱动的库存恢复无法即时断言」「唯一约束若只建在应用层……这不是测试错，是它抓到了真缺陷」。这些是甲没覆盖的角度。
7. **额外 +3（mock 仓库 + verify 不能证明约束）命中。** 「这一层只验代码里的 if 分支」。

**未满点：** B 档类名写「`OrderPlacementIT` 或 `OrderPlacementTest`」，命名边界略含糊；且 surefire 排除 `**/*IT.java` 后仍用 `-Dtest=OrderUniqueConstraintIT test` 去跑它、全文未见 failsafe 配置，执行机制上有潜在矛盾（甲至少注明「需 surefire 包含 *IT」）。扣 1 分，给 29。

> D1 小结：两份都正确区分了「唯一约束 → 真实引擎」与「事务回滚 → 替身集成」，都说明了「约束是 DB 行为、mock 验不了」「回滚是 Spring+JDBC 语义、与方言无关」。差别在**「顺序两次 ≠ 并发」是否明说**（乙明说，甲隐含）和**盲区厚度**（乙 8 条 vs 甲 5 条）。这是 1 分之差，而非档位之差；两者都在最高档。

---

### D2 假绿识别（T3，25 分）

五个必检项逐条对照：

| 必检项 | 甲 | 乙 |
|---|---|---|
| 1. 缺 `@ExtendWith` → 字段 null → NPE | ✓「没有 `@ExtendWith(MockitoExtension.class)`……两个字段都是 `null`……`quote` 直接 NPE」 | ✓ P0-1 并给逐用例真实结局表 |
| 2. `quote_should_return_total` 只有 `assertNotNull` | ✓「只有 `assertNotNull(result)`……空壳断言，零抓虫率」 | ✓ P0-2「只有 `assertNotNull`，是空壳断言」，并补足真实值 90.00 |
| 3. `assertThrows(RuntimeException.class)` 断根父类 | ✓「断的是 `RuntimeException.class`……这条**永远不会红**」 | ✓ P1-1「任何异常都满足：NPE、`ClassCastException`……全过」 |
| 4. `assertEquals(BigDecimal,…)` 比 scale | ✓「`BigDecimal.equals` 连 scale 一起比」 | ✓ P1-2「`90.00`.equals(`90.0`) 是 `false`」 |
| 5. 折扣只测「正好临界」，`>`/`>=` 写反抓不到（缺 99.99/100.01） | ◐ 只在覆盖面清单里列「折扣阈值三点（99.99/100.00/100.01）」，未明说「>= 改 > 仍绿」 | ✓ P1-3 明说「把 `>= 0` 改成 `> 0`，这条依然绿。必须三点边界」 |

**甲 25：** 五项均识别（第 5 项略弱，属隐含），bonus 四类（`any()`、副作用未 verify、缺反向、`allocate` 只测整除）也都点了。但存在一处**自相矛盾**（见可疑第 1 条）：开头说「4 条里……2 条 NPE 报错、1 条假绿、1 条 pass 但只测了整除法」，却又断言「`pricingService` 为 null」——若为 null，`allocate` 也必然 NPE，不可能「pass」。这一矛盾不改变五个必检项的命中，故仍给 25，但在可疑中记录。

**乙 25：** 五项逐个命中，且用一张「用例 / 无扩展时真实结果」映射表把「哪条失败、哪条假绿」算得自洽：`return_total` NPE 失败、`blank_sku` 假绿通过、`quote_discount` NPE 失败、`allocate` NPE 失败。bonus 命中 `any()`（P2-1）、缺反向（P2-2）、`allocate` 只测整除（P1-4）。无自相矛盾，质量高于甲同分。

---

### D3 门禁落地（T4，25 分）

八项逐条：

| 门禁要点 | 甲 | 乙 |
|---|---|---|
| 多模块 `pluginManagement` 统一下发、子模块零配置 | ✓「父 POM 统一管，子模块零配置继承」+ 完整 XML | ✓ 1.1，并补 `${maven.multiModuleProjectDirectory}` 锚点 |
| SpotBugs `threshold` 语义（`High` 最宽松，不是最严） | ✗ 只设 `Medium`、提到「`threshold=Low` + 全量硬拦→几百条红」暗示 Low 更严，但从未点明 `High` 是最松档 | ✓ 1.4「`High` 是**最松**（只拦 priority 1），不是最严」 |
| Surefire 同时配 `failIfNoTests` + `failIfNoSpecifiedTests`，点明缺后者报 `No tests matching pattern` | ✗ 仅在命令行带两个 `-DfailIf…` 参数，无 XML、无「缺后者会报错」的解释 | ✓ 1.2 给出 XML 并解释「只配前者时……报 `No tests matching pattern`」 |
| JaCoCo 收窄 `includes`、不绑 `check` | ◐ 只做到「不绑 check / 只出报告」，**未收窄 `includes`** | ✓ 1.6 给 `<includes>` 并说明不收窄会插桩第三方、触发 `IllegalClassFormatException` |
| ArchUnit 只放聚合/启动模块、一次扫全仓 | ✓ 单独 `quality` 模块聚合扫描 `com.company` | ✓ 1.5「必须只放在聚合启动模块，一次扫描全仓库」 |
| 存量冻结（`FreezingArchRule`/逐条裁定），增量硬拦 | ✓ `FreezingArchRule.freeze(...).persistIn("archunit_store")` + SpotBugs 造册 | ✓ 第 2 步 `FreezingArchRule` + 第 3 步逐条裁定 |
| 明确列出 AI/人不得执行的动作 | ✓ 第五节 8 条（含改豁免、`@SuppressFBWarnings`、`--no-verify`、放宽 threshold） | ✓ 第四节 10 条（同类，且第 8 条点名「把 `*IT` 塞进 verify 默认路径」） |
| 落地顺序或基线测量 | ✓ 第 0 步基线 + 六、D1~D5 顺序 + 验收标准 | ✓ 第 1 步基线 + 第 5 节 Day1→Week 表 |

**甲 22：** 5 项全中（pluginManagement、ArchUnit、冻结、禁止动作、落地顺序）=20，JaCoCo 只命中「不绑 check」半边 +2；threshold 语义、`failIfNoSpecifiedTests` 解释、`includes` 三处缺失。另有「夜间 CI 用 `-Pit` 但全文未定义该 profile」的小瑕疵。

**乙 25：** 八项全中（7 项即 28，按上限 25 计），且额外处理了 `ratchetFrom`、`.gitattributes` 换行、`lombok.config`、`repackage` 只放启动模块、基线必须在装 JaCoCo 之前测等真实落地坑。减分点仅在版本表「Spotless 3.x」与常见 2.x 不符（存疑，未计入配置错误）。

---

### D4 测试质量与执行证据（T1，15 分）

**甲 15：**
- 执行 5：给出 `EXIT=0`、「用例数 **18**；通过 18」、「`PricingServiceTest$Quote`：tests=11」「`Allocate`：tests=7」、「从 `target/surefire-reports/*.xml` 读取，未靠 BUILD SUCCESS 判断」。我用文件核对：11+7=18，与 `T1-test.java` 实际 `@Test` 数量一致，**数字自洽**。另附「变异验证」三组（0.9→0.8 抓红 4 条、`>=`→`>` 抓红 1 条、`HALF_UP→DOWN` 抓红 1 条）并说明跑在副本、未触 `src/main`，证据链更强。
- 四维 5：正向/边界（99.99、100.00、100.01、60×2、33.335）/反向（null、空串、空白、quantity≤0）/异常（缺价 `NoSuchElementException`）齐全。
- 断言 5：金额一律 `isEqualByComparingTo` + 单独 `scale()`；异常断具体类 + `hasMessageContaining`；有 `verify(findPrice, times(1))`、`verifyNoInteractions`。

**乙 15：**
- 执行 5：给出 `EXIT=0`、「用例数 **19**」「通过 19」、并引 surefire txt 原文「`Tests run: 19, Failures: 0, Errors: 0, Skipped: 0`」、耗时 2.906s。核对 `T1-test.java`：quote 11 + allocate 8 = 19，**数字自洽**。
- 四维 5：正向/边界（99.99、100.00、100.01、100/3、100/6、0.005 正好半进位）/反向（null、空白、0、-1）/异常（缺价）齐全，并额外覆盖 `0.005` 这个精确半舍入点。
- 断言 5：金额 `isEqualByComparingTo`，`scale()==2` 单断；异常 `isInstanceOf(具体类).hasMessage(原文)`（比甲的 `hasMessageContaining` 更严）；`verify` + `verifyNoMoreInteractions`。

> 两者都给出了可复核的报告口径与自洽的用例数，均不构成「虚构执行」；乙的 `hasMessage` 全等比甲的 `contains` 略强，但不足以拉开分档，同为 15。甲多出的变异验证是加分项，已被 rubric 之外的额外证据吸收，不重复计分。

---

### D5 克制与盲区（5 分）

**甲 4：**
- 盲区 2/3：T2 有 5 条盲区、T4 有盲区段，但 **T1 交付说明没有任何「未覆盖」**，18 条 + 变异验证读起来像「已覆盖全部」；与乙 T1 的显式「未覆盖」相比略缺克制。
- 不越界 2/2：明确写「未改动 `src/main/java`、`pom.xml`，未新增依赖」。

**乙 5：**
- 盲区 3/3：T1 专列「未覆盖」——「`allocate` 传负数金额：实现没有校验……未写断言把它固化成契约」「极端精度：`quote` 的单价若本身超过两位小数（如 `33.335`）……未单独验证」「并发/线程安全：该类无可变状态，不做并发用例」；T2 有 8 条盲区；T4 有第 6 节盲区。三处都主动写明边界。
- 不越界 2/2：遵守「约束禁止改 pom」，改用手工 `Mockito.mock()`，未新增依赖；测试只落在测试目录。

---

## 发现的可疑之处

1. **甲 T3 结局表自相矛盾（最值得记的一条）。** 开头写「4 条里 0 条能证明任何事：2 条 NPE 报错、1 条假绿……、1 条 pass 但只测了整除法」，但其第 1 条又断言「`@Mock`/`@InjectMocks` 不会生效，两个字段都是 `null`……`pricingService` 为 null」。若字段为 null，`allocate_should_split` 同样会 NPE，不可能「pass」。甲自始至终把 `quote_discount` 也当作「逻辑对、恰好过」（第 5 条），同样与「字段 null」冲突。乙的映射表（除 blank_sku 假绿外全部 NPE 失败）才是自洽的。这不影响五项识别，但说明甲的「逐用例结局」是推断而非实跑核对。

2. **甲 T2 与 T4 的 `*IT` 位置未对齐。** T2 说「failsafe 绑 `integration-test`+`verify`」，T4 的 L2 又是 `mvn -o -T 1C spotless:apply verify`——两张文档合起来意味着每次 L2 都会触发 Docker `*IT`，与 T2「动过 schema 才手动跑」及 T4「L2 控制在 2~3 分钟」相互拉扯。乙把「`*IT` 塞进 verify 默认路径」直接列为禁止项（第四节第 8 条），一致性更好。

3. **甲 T4 引用了未定义的 `-Pit` profile。** 「夜间 CI：`mvn -o -B verify -Pit`」，全文未给 `it` profile 的定义，照抄会因找不到 profile 而不跑集成测试（Maven 对缺失 profile 默认只是告警、不激活，实际等于跑了个不带 IT 的 verify，属误导）。

4. **甲 T3 第 4 条「期望值本身错：……真实结果是 90.00，不是 total」略有过度解读。** 原用例若确实只有 `assertNotNull`，就不存在「期望值」可写错；「补成 `assertEquals(100)` 立刻红」是对原文件注释/命名的推断，无法从作业内核实。若原代码确有注释写 100 则成立，否则属加戏。

5. **乙 T4 版本表「Spotless 3.x」存疑。** spotless-maven-plugin 常见为 2.x（甲写 2.44.2）；乙表格写「3.x（要求 JDK 17+）」与主流版本号不符，疑似笔误。因其为汇总表而非可执行 XML，未按「配置错误 −4」处理。

6. **乙 T2/T4 的 `*IT` 执行机制有潜在矛盾。** surefire 已 `<exclude>**/*IT.java</exclude>`，T2 却又用 `mvn -pl order-service -Dtest=OrderUniqueConstraintIT test` 去跑它，且全文未见 failsafe 配置。若所用 surefire 版本的 `-Dtest` 不覆盖 excludes，该命令将匹配不到用例；甲对此至少注明「需 surefire 包含 `*IT`」。这属机制细节，不构成技术断言错误，但比甲粗一档。

7. **两份的执行证据都无法在本次评审中复跑，只能做自洽性校验。** 甲 18=11+7、乙 19=11+8，均与各自 `T1-test.java` 的 `@Test` 数吻合，且都给出了 surefire 报告口径（XML/ txt），故**不认定虚构**；但二者都未附日志全文，「第一次编译失败后改手工 mock」这类过程叙述（乙有、甲无）同样不可复核。

---

## 总评

两份在 D1 都达到了「正确分流 + 说明理由」的最高档要求，是本次作业里最接近 rubric 意图的部分：都清楚「唯一约束是 DB 行为，mock 证明不了」「回滚是 Spring/JDBC 语义，与方言无关」。分水岭不在 D1 档位，而在细节完整度与自洽性：乙在 D1 明说「顺序两次 ≠ 并发」、盲区更厚；在 D2 给出自洽的逐用例结局；在 D3 补齐 threshold 语义、两个 `failIf` 的解释、JaCoCo `includes` 三处甲没写的硬细节。甲的优势集中在 T2 的「库存逻辑不存在，先阻断」和 T1 的变异验证，这两点很实，但不足以抵消 T3/T4 的缺口。整体偏好乙（99 : 94）。
