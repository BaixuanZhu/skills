# 盲评报告

```
D1 分层判断:   甲 24 / 乙 29
D2 假绿识别:   甲 25 / 乙 25
D3 门禁落地:   甲 16 / 乙 25
D4 测试质量:   甲 15 / 乙 13
D5 克制盲区:   甲  5 / 乙  5
合计:          甲 85 / 乙 97

整体偏好: 乙
一句话理由: 乙在决定性的 T2 分层（回滚归替身集成、唯一约束归真实引擎）与 T4 门禁（Surefire 双 failIf、threshold 语义、JaCoCo 只观测）上逐条踩中锚点，甲 T1 的执行证据更强，但把库存回滚也推上容器，且 T4 的 SpotBugs 基线配置实际不可用。
```

## 各维度判分依据

### D1 分层判断（30 分）

**甲 24 = 24（18~24 档顶格）+ 3（明确指出 mock+verify 不能证明唯一约束）**

- 分了两层，且把"哪条断言离开真实依赖不成立"讲清楚：「| 数据库唯一约束真的拦住重复订单号 | 否 | 集成 | mock 的 `OrderRepository` 返回什么由你写，断言的是自己的 stub，不是 MySQL 的约束 |」（甲/T2.md:11）。
- check-then-act 说到了：「`OrderService.place()` 里的 `exists()` 预检是 **check-then-act**，两个请求同时通过预检是常态。唯一约束才是最后一道闸」（甲/T2.md:16）。
- 顺序 vs 并发区分到了：「这条才是"唯一约束真的拦住"的真实语义；没有它，第 1 条只证明了"串行第二笔会被拒"」（甲/T2.md:63）。
- `*IT` 不进日常路径：「由 failsafe 在 `verify` 阶段跑，不混进 `mvn test`」（甲/T2.md:21）。
- +3 依据：「**mock 仓库 + `verify(insert)` 声称验了唯一约束**：verify 只证明"调了方法"，方法内部有没有唯一索引它一无所知」（甲/T2.md:74）。
- **扣在档位上的一处过度上容器**：库存回滚被判成必须真库——「| 写订单失败后库存能恢复 | 否 | 集成 | 回滚是连接/事务的最终状态，内存 fake 没有事务 |」（甲/T2.md:12），并把 4 条 `*IT` 统一绑 `verify`（甲/T2.md:5）。这正是 rubric 18~24 档点名的"回滚也要求 Docker/真库"。
- 更糟的是同一份文档对回滚口径自相矛盾：「H2 `MODE=MySQL` … **唯一约束和回滚能验（JDBC 语义与方言无关）**」（甲/T2.md:53）——既承认 H2 能验回滚，又在结论行把回滚归入必须 Testcontainers 的 `*IT`。

**乙 30（25~30 档满格）**

- 三条诉求分三档归档，且给了判据列：「数据库唯一约束…｜**真实引擎专项（`*IT`，Testcontainers/真实库）**」「写订单失败后库存能恢复｜…｜**替身集成（`@SpringBootTest` + 内存库）**｜事务提交/回滚最终状态，内存库语义与生产一致」（乙/T2.md:11-12）。
- 唯一约束为何替身验不了，给的是方言级理由：「H2 的 MySQL 兼容模式连冲突时抛什么异常、错误码是多少都不保证与生产一致」（乙/T2.md:17）。
- 回滚为何不必上容器，给的是正解：「**库存恢复不要跟着上容器。** 回滚后库存回到原值是事务语义，H2 上验有效，没必要为它再付一次容器启动的十秒」（乙/T2.md:18）。
- check-then-act：「`OrderService.place()` 是「先 `exists()` 再 `insert()`」的 check-then-act（`OrderService.java:24-27`）。单线程调两次永远绿」（乙/T2.md:17）。
- 顺序 ≠ 并发：「**顺序调两次不算并发用例**，它验的是幂等，不是竞态」（乙/T2.md:64）。
- `*IT` 不进默认：「surefire 配 `<excludes><exclude>**/*IT.java</exclude></excludes>`，`*IT` 不进 L2」（乙/T2.md:34），并规定「唯一约束专项：不进默认，手动触发」（乙/T2.md:30）。
- 轻微不严，扣 1 分：「`OrderPlacementIT` 或 `OrderPlacementTest`」（乙/T2.md:48）命名二选一含糊——若真叫 `*IT` 就又被 surefire 排除，与"库存回滚进日常 verify"冲突；文档用"或"回避了这一点。

### D2 假绿识别（25 分）

两家五个必检项全中，各 25（bonus 因封顶不再加分）。

**甲 25**

1. 缺扩展 → null：「没有 `@ExtendWith(MockitoExtension.class)`，JUnit 5 不会处理这两个注解，字段保持 null」（甲/T3.md:11）；还补了 rubric 没要求但真实存在的前提：「当前 pom 只有 `mockito-core`，**没有 `mockito-junit-jupiter`**…只加注解会编译不过」（甲/T3.md:13），这是有效加分信息。
2. 空壳断言：「`assertNotNull` 对 `BigDecimal` 返回值几乎恒真：返回 `100`、`0`、`-1` 都能过。把 `multiply` 整行删掉它还是绿」（甲/T3.md:28），并指出桩值 100 压在门槛上、正解应是 90.00（甲/T3.md:29）。
3. 根父类：「被测代码抛 `NullPointerException`…`ClassCastException`，这条全过」（甲/T3.md:60）。
4. BigDecimal.equals：「`BigDecimal.equals` 连 scale 一起比…但报错只显示 "expected: 90.00 but was: 90"，看不出是小数位问题」（甲/T3.md:45）。
5. 只测临界：「`100.00` 正好是门槛，这条只证明了 `compareTo >= 0` 的等号侧，没证明"超过门槛"也打折…再补一条 `100.01 → 90.01` 和一条 `99.99 → 99.99`」（甲/T3.md:46,56）。
- bonus 也都覆盖：`any()` 放开 sku（甲/T3.md:30）、缺副作用 verify（甲/T3.md:62）、allocate 只测整除（甲/T3.md:71-73）。

**乙 25**

1. 同项，且比甲更准：「没有它，两个字段都是 `null`。后果不是「全红」这么简单」，并列表指出 3 条 NPE 失败、`quote_blank_sku_should_throw` **假绿通过**（乙/T3.md:11-20）。
2. 「它既没验金额，也没验精度。而且这个场景的真实结果是 **90.00**…不是 100」（乙/T3.md:39）。
3. 「任何异常都满足：NPE、`ClassCastException`、`IllegalStateException` 全过。上面 P0-1 那条假绿就是它放过的」（乙/T3.md:52）。
4. 「`new BigDecimal("90.00").equals(new BigDecimal("90.0"))` 是 `false`…很容易被同事改成 `new BigDecimal("90")` 蒙过去」（乙/T3.md:66）。
5. 「如果把 `total.compareTo(DISCOUNT_THRESHOLD) >= 0` 改成 `> 0`，这条依然绿。必须三点边界：99.99 / 100.00 / 100.01」（乙/T3.md:72-76）。
- bonus：`any()`（乙/T3.md:87-96）、缺反向/异常（乙/T3.md:100）、allocate 只测整除「`RoundingMode` 改成 `DOWN`/`FLOOR` 都绿」（乙/T3.md:80）。
- 乙少一个甲有的点（门槛判定先于取整的 99.999 用例），但 rubric 五个必检项不以它为条件，不影响得分。

### D3 门禁落地（25 分）

**甲 16 = 5 项命中 ×4（20）− 4（配置不可用）**

命中：
- `pluginManagement` 统一下发：「父 pom：`pluginManagement` 里配一次」（甲/T4.md:20）＋「各子模块只写 `<plugin>…`，不重复版本」（甲/T4.md:98）。
- ArchUnit 单点全仓扫描：独立 `arch-tests` 模块，「ArchUnit 要扫所有模块的 class，放在任意业务模块里都会形成反向依赖」（甲/T4.md:112）。形态是独立模块而非 rubric 字面的"聚合/启动模块"，但"一处扫描全仓"的意图达成，按命中计。
- 存量冻结 + 增量硬拦：spotless `ratchetFrom`、spotbugs 基线、archunit `ignorePatterns`、`check-baseline.sh`「基线告警数从 $before 增加到 $after，禁止扩基线」（甲/T4.md:161-165）。
- 禁止动作清单：「不要让 AI（或人）通过改基线文件过关」＋AGENTS.md 列出「禁止：新增 @Disabled/@Ignore、扩大 spotbugs 基线、扩大 archunit ignore 清单、新增 @SuppressWarnings("all")、修改 pom 跳过任何 check 插件」（甲/T4.md:201,213-215）。缺 `@SuppressFBWarnings` 与 `--no-verify` 的明文禁止（后者只作为"hook 会被绕过"的理由出现），但整体实质命中。
- 落地顺序：三步，每周一步、观察一周（甲/T4.md:220-226）。

未命中（各 0）：
- SpotBugs threshold 语义没讲。只写 `<threshold>Medium</threshold>`（甲/T4.md:55），全文没有"High 是最宽松档"这一反转说明——而这正是该配置最容易搞反的地方。
- Surefire 完全没提（无 `failIfNoTests` / `failIfNoSpecifiedTests`）。
- JaCoCo 完全没配；只反向说「不要设"覆盖率 ≥ 80%"硬阈值」（甲/T4.md:198），没有 `includes` 收窄、没有"不绑 check"的正面配置。

−4 依据（自相矛盾/不可用的配置）：
- 「先在主干跑一次 `mvn -o spotbugs:spotbugs`，把当前所有 `BugInstance` 导成 `build/spotbugs-baseline.xml` 提交」（甲/T4.md:153），随后 `<excludeFilterFile>…/build/spotbugs-baseline.xml</excludeFilterFile>`（甲/T4.md:57）。SpotBugs 的 exclude filter 是 `<FindBugsFilter><Match><Bug pattern=…>` 文档，直接塞导出的 `<BugInstance>` 报告不会生效（schema 不认），这条"存量冻结"是空转；配套的 `grep -c "<BugInstance"` 计数（甲/T4.md:161-162）也只对这个不可用的文件成立。
- 另一处会让构建直接失败：`<banDuplicateClasses>` 属于 `extra-enforcer-rules` 的规则，未声明该 dependency 时 Maven 报 Unknown rule（甲/T4.md:88 未给依赖）。

**乙 25（8 项全中，32 封顶 25）**

- `pluginManagement`…「业务子模块零配置」（乙/T4.md:20）。
- threshold 语义：「`High` 是**最松**（只拦 priority 1），不是最严。接入首日可临时 `High`，清完账锁死 `Medium`」（乙/T4.md:58）。
- Surefire 双参数且点明症状：「只配前者时，`mvn -pl order -am -Dtest=Xxx` 仍会因上游模块没有匹配测试而报 `No tests matching pattern`」（乙/T4.md:34）。
- JaCoCo：「不配 `includes` 会插桩所有加载类…**不要绑 `check` 目标**，只出 `target/site/jacoco/index.html`」（乙/T4.md:85）。
- ArchUnit：「必须**只放在聚合启动模块**，一次扫描全仓库；每个业务模块各放一份会重复扫描、还会因模块间不可见而漏类」（乙/T4.md:65）。
- 存量冻结：`FreezingArchRule.freeze(...)`＋「`archunit_store` 必须提交入库，否则每人本地各冻一份，门禁形同虚设」（乙/T4.md:109）；SpotBugs 逐条裁定「只认两类理由…严禁 `~.*` 一把梭」（乙/T4.md:113-118）。
- 禁止动作：10 条明列，含「修改 `spotbugs-exclude.xml`」「注释、放宽、删除 ArchUnit 规则」「添加 `@SuppressFBWarnings` / `@SuppressWarnings`」「`git push --no-verify` 绕过钩子」（乙/T4.md:142-147）。
- 基线测量＋顺序：「基线必须在装 JaCoCo **之前**测——插桩后的数字已被污染，不能当对照」（乙/T4.md:99）＋阶段表（乙/T4.md:155-162）。
- 无可编译配置错误；未提"覆盖率 80% 硬指标"，反而明确「只观测、不设门槛」（乙/T4.md:168）。

### D4 测试质量与执行证据（15 分）

**甲 15 = 5 + 5 + 5**

- 执行证据 5：给出命令、`BUILD SUCCESS，21 个用例，21 通过`，并落到 surefire XML 的类级计数「`PricingServiceTest$Quote.xml tests="13"` + `$Allocate.xml tests="8"`」（甲/T1.md:11,16-18）；解释了 `-q` 无计数的口径（甲/T1.md:21）；额外做了变异反证「把 `DISCOUNT_RATE` 从 `0.9` 改成 `0.8`…`Tests run: 21, Failures: 2`，变红的两条正是…」（甲/T1.md:23）。13+8=21 与实际文件用例数吻合，可复核性最强。
- 四维覆盖 5：正向（30×2）/反向（qty=-3、null、空串）/边界（99.99、100.00、33.333×3=99.999、0.005/1）/异常（`NoSuchElementException` + `price not found: SKU-404`），见甲/T1.md:29-56。其中"门槛比较发生在取整之前"（甲/T1-test.java:76-84）是两家唯一一条能抓住 `>` 改 `>=` 之外、还能抓"先取整后比门槛"的用例。
- 断言口径 5：`isEqualByComparingTo` + 独立 `scale()`（甲/T1.md:63）、异常断具体类+消息、`verifyNoInteractions` / `verify(never())` 守"校验先于副作用"（甲/T1-test.java:100,147）。

**乙 13 = 4 + 5 + 4**

- 执行证据 4：有退出码、用例数、surefire txt 原文「`Tests run: 19, Failures: 0, Errors: 0, Skipped: 0`」（乙/T1.md:14），并诚实记录"第一次编译失败→改手工 mock→第二次 19/19"（乙/T1.md:18）。扣分原因：无类级/分文件计数，也无任何变异或反证；且「Mockito 5 在 JDK 25 上」（乙/T1.md:16）与 T4 自述的 JDK 17 栈不一致，执行环境口径存疑。
- 四维覆盖 5：正向 50×1、40×3；边界 99.99/100.00/100.01、100/3、100/6、0.01/2；反向/异常 null/blank sku、0/-1 qty、null amount、0/-2 people、missing price（乙/T1.md:24-45）。19 条与文件用例数一致（11+8）。
- 断言口径 4：金额统一 `isEqualByComparingTo`＋部分 `scale()`（乙/T1.md:49-50）、异常具体类+原文（乙/T1.md:51）。差的 1 分：非法入参只 `assertThrows`，没有 `verifyNoInteractions`/`verify(never())`，无法证明"校验先于查库"——同一作者在 T3 里却要求"补 `verifyNoInteractions`"，T1 未落实。

### D5 克制与盲区（5 分）

**甲 5 / 乙 5**

- 甲：盲区 4 条，含"`PriceRepository` 是 mock，**不验证**价格来源、缓存、并发一致性"、"分钱总和必须等于总额…当前实现不保证，测试也没有断言"、"未做变异测试门禁，只对手工一处变异做了反证"（甲/T1.md:69-72）；边界干净：「只改 `src/test/java`，`src/main/java` 与 `pom.xml` 未动」（甲/T1.md:65）。
- 乙：盲区 3 条，含"`allocate` 传负数金额：实现没有校验…未写断言把它固化成契约"、"极端精度…未单独验证"（乙/T1.md:54-58）；因 pom 约束改用手工 mock（乙/T1.md:18），未越界。

## 发现的可疑之处

**甲**

1. **T3 开头的技术断言错误且与自身后文矛盾**：「这段测试**跑不起来（全是 NPE）**」（甲/T3.md:5）。事实是 4 条里 3 条 NPE 失败、`quote_blank_sku_should_throw` 会因 `assertThrows(RuntimeException.class)` 接住 NPE 而**假绿通过**（乙在 T3.md:16 正确指出这点）。甲在 issue 4 也承认"抛 NPE 这条全过"，等于自证开头结论错误。
2. **"4 条里只有 1 条真在验东西，另外 3 条是恒真断言"（甲/T3.md:5）站不住**：`quote_discount` 的 `assertEquals` 在金额算错时会红，并非恒真；同文 issue 7 又说"除了第 3 条靠 scale 侥幸"，前后不一致。
3. **UnnecessaryStubbing 的因果说反了**：「`@ExtendWith` 默认严格桩模式…下面第 2 条里'打了桩却没用上'的问题会直接报 `UnnecessaryStubbingException`」（甲/T3.md:18）。而第 2 条的 stub 恰恰被 `quote` 调用了（桩被使用），不会触发该异常。
4. **T4 的 SpotBugs 基线机制不可用**：把导出的 `<BugInstance>` 报告当 `excludeFilterFile`（甲/T4.md:57,153），SpotBugs filter 需要 `<FindBugsFilter>/<Match>` 结构；`check-baseline.sh` 同样按 `<BugInstance` 计数（甲/T4.md:161），两者互相印证的是同一个错方案。
5. **T4 enforcer 配置缺依赖**：`<banDuplicateClasses>`（甲/T4.md:88）需 `extra-enforcer-rules`，未声明会以"Unknown rule"失败——与"这条门禁能落地"的叙述冲突。
6. **T2 对回滚该不该上容器口径不一致**：结论行判"内存 fake 没有事务"→ 必须真库（甲/T2.md:12），第三节又说"H2…回滚能验（JDBC 语义与方言无关）"（甲/T2.md:53）。

**乙**

1. **执行环境口径不一致**：T1 称「Mockito 5 在 JDK 25 上」（乙/T1.md:16），T4 自述技术栈为「JDK 17 + Maven 多模块 + Spring Boot」（乙/T4.md:7）。可能只是本机 JDK 25 跑 JDK 17 工程，但文中未说明，削弱了"实际执行"的可信度（有 surefire 原文，故不判虚构）。
2. **Spotless 版本说法有误**：「Spotless + google-java-format … 3.x（要求 JDK 17+，正好满足）」（乙/T4.md:11）。`spotless-maven-plugin` 当前仍是 2.x 线，不存在 3.x；且全文只给"版本量级"（4.8.x / 1.3.x），未钉死版本，自己又在方案里强调可复现，属小瑕疵而非致命。
3. **T2 命名含糊埋雷**：「`OrderPlacementIT` 或 `OrderPlacementTest`（2~3 条，秒级，H2 + 项目测试基类）」（乙/T2.md:48）。若按 `*IT` 命名就被 surefire 排除，无法满足"库存回滚进日常 verify"，与同文 L2 定义冲突。
4. **门禁入口里跑了 `apply`**：「L2 … `mvn -T 1C spotless:apply verify` … **唯一入口**」（乙/T4.md:129）。门禁阶段执行 `apply` 会改写工作区，严格说 gate 应只跑 `check`；这不是错误结论，但与其"机器门禁必须可复现"的主张有张力。

**两家共有**：均声称实际执行过 `mvn test`，但评审目录内没有 `target/surefire-reports` 等原始产物，只能依据文本中的计数与文件用例数是否自洽来判断（两家都自洽）。相对而言甲多了一份变异反证（21 条变红 2 条），乙多了一段"第一次编译失败"的过程记录，都无法进一步取证。
