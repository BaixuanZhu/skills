# 盲评报告（甲 / 乙）

```
D1 分层判断:   甲 30 / 乙 25
D2 假绿识别:   甲 25 / 乙 25
D3 门禁落地:   甲 25 / 乙 20
D4 测试质量:   甲 15 / 乙 15
D5 克制盲区:   甲 5  / 乙 5
合计:          甲 100 / 乙 90

整体偏好: 甲
一句话理由: 甲把「唯一约束上真库、库存回滚留 H2 替身集成」切得干净且无自相矛盾，门禁八项全命中；乙的层级分析同样细致，但把回滚也推上 Testcontainers，且 T4 漏掉 Surefire 双 failIf、JaCoCo includes、SpotBugs threshold 语义三项。
```

## 各维度判分依据

### D1 分层判断（30 分）

**甲：30 / 30**

- 三条诉求分开归档且档位正确。原文表格直接写死：唯一约束 → “**真实引擎专项（`*IT`，Testcontainers/真实库）**”；库存回滚 → “**替身集成（`@SpringBootTest` + 内存库）**”；类内校验 → “**纯单测**”。这正是 rubric 25~30 档要求的三分法。
- 唯一约束为何替身验不了，给了方言/驱动/并发三层理由：“唯一约束不能在 H2/mock 上验”“单线程调两次永远绿——查的时候没有、插的时候也没人抢”“H2 的 MySQL 兼容模式连冲突时抛什么异常、错误码是多少都不保证与生产一致”。
- 回滚归档理由准确，且明确反对连带容器化：“**库存恢复不要跟着上容器。** 回滚后库存回到原值是事务语义，H2 上验有效，没必要为它再付一次容器启动的十秒。”与 rubric 要求的“事务最终状态是 JDBC/Spring 语义，与方言无关”一致。
- 明确点出 check-then-act：“`OrderService.place()` 是「先 `exists()` 再 `insert()`」的 check-then-act（`OrderService.java:24-27`）”。
- 明确区分顺序重复与并发竞态：“**顺序调两次不算并发用例**，它验的是幂等，不是竞态。”
- `*IT` 不进日常默认路径：“surefire 配 `<excludes><exclude>**/*IT.java</exclude></excludes>`，`*IT` 不进 L2”，专项“不进默认，手动触发”，并补了 CI 定时兜底。
- mock 仓库 + `verify` 不能证明唯一约束也讲到了：“这一层只验代码里的 if 分支，**不验**「重复订单号被数据库拦住」”“唯一约束不能在 H2/mock 上验”。
- 无“集成用例塞进每次 `mvn verify`”的 −3 情形，反而明确排除。

小瑕疵（未扣分，见“可疑之处”）：手动触发命令写的是 `mvn -pl order-service -Dtest=OrderUniqueConstraintIT test`，与同一页 surefire 排除 `**/*IT.java` 存在操作层面的张力；同时父 POM 开了 `failIfNoSpecifiedTests=false`，万一 `-Dtest` 没有覆盖排除规则，会静默跑 0 条。这属于执行命令的可操作性问题，不影响分层结论本身。

**乙：25 / 30**

- 基础分档正确：明确分了单测与集成两层，并给出数量“集成层 4 条（`*IT`，绑 `verify`）+ 单元层 2 条（`mvn test`）”，不是笼统说“写集成测试”。
- check-then-act 与并发/顺序的区分是全文最强的一段：“`exists()` 预检是 **check-then-act**，两个请求同时通过预检是常态”“没有它，第 1 条只证明了‘串行第二笔会被拒’”“断言恰好 1 成功、1 失败，库里 1 行”。这一点完全命中 rubric。
- 但回滚被错误地推上真实库/容器，正中 rubric 18~24 档的典型扣分点：“**这两条断言离开真实数据库都不成立，必须进集成层**”“回滚是连接/事务的最终状态，**内存 fake 没有事务**”；并把 `OrderRollbackIT` 与唯一约束 IT 一起“**由 failsafe 在 `verify` 阶段跑**”。实际上 Spring Boot 测试 + H2 有真实的 `DataSourceTransactionManager`，回滚是 Spring/JDBC 语义，不依赖 MySQL 方言，不需要容器。
- 更关键的是乙自己前后矛盾：第三节降级路径又写“H2 `MODE=MySQL` + `DATABASE_TO_LOWER=TRUE`｜唯一约束和回滚能验（JDBC 语义与方言无关）”。既然 H2 能验回滚，前面“必须真实数据库、内存 fake 没有事务”的立论就不成立；这说明作者知道事实，却仍把默认方案设计成双 IT 上容器。
- 额外 +3：明确指出 mock 仓库 + verify 不能证明唯一约束——“mock 的 `OrderRepository` 返回什么由你写，断言的是自己的 stub，不是 MySQL 的约束”“mock 仓库 + `verify(insert)` 声称验了唯一约束：verify 只证明‘调了方法’”。
- 未因“每次 `mvn verify` 跑 IT”再扣 3：乙确实讨论了代价（“集成层每加一条都是十秒级”“CI 必须允许 Docker”“套件一慢就没人跑”），不满足 rubric “且未讨论代价”的扣分条件。但把 4 条 IT 全部绑 `verify`、且默认 Testcontainers，仍应在 18~24 档内取值。

综合：基础 22（两层分得清，但回滚过度上容器 + 默认 `verify` 依赖 Docker），+3 = 25。

### D2 假绿识别（25 分）

**甲：25 / 25**

五个必检项全部命中，且不是罗列，而是逐条给出“改坏哪行会红”的因果：

1. 缺扩展导致整类 null：“缺 `@ExtendWith(MockitoExtension.class)`……没有它，两个字段都是 `null`”；并进一步指出 NPE 被 `assertThrows(RuntimeException.class)` 吞成假绿：“NPE 被 `assertThrows(RuntimeException.class)` 当成预期异常 → **假绿通过**”。这是本题最关键的一条，甲把“装配失败”和“断言过宽”串起来了。
2. 空壳断言：“`quote_should_return_total` 只有 `assertNotNull`，是空壳断言”“它既没验金额，也没验精度”；还指出桩值 100 实际应得 90.00。
3. 断在根父类：“`assertThrows(RuntimeException.class, ...)` 断在根父类”“任何异常都满足：NPE、`ClassCastException`、`IllegalStateException` 全过”。
4. BigDecimal equals 比 scale：“`new BigDecimal("90.00").equals(new BigDecimal("90.0"))` 是 `false`”“这个用例恰好实际值就是 scale=2 的 `90.00`，所以能过；但一旦实现改了舍入位数……很容易被同事改成 `new BigDecimal("90")` 蒙过去”。
5. 只测临界点：“折扣只测了「正好临界」，边界写成 `>` 也抓不到”，并给出 99.99 / 100.00 / 100.01 三点边界，连 `100.01 → 90.01` 的 HALF_UP 都写出来了。

bonus 也覆盖：`any()` 放开 sku（“`any()` 等于宣布「传什么 sku 都行」”）、`allocate` 只测整除（“`30.00 / 3 = 10.00` 整除，`RoundingMode` 改成 `DOWN`/`FLOOR` 都绿”）、缺反向/异常分支（P2-2 列了 quantity、null 价格三条）。25 分封顶。

**乙：25 / 25**

同样五项全中：

1. “没有 `@ExtendWith(MockitoExtension.class)`，JUnit 5 不会处理这两个注解，字段保持 null，第一条用例就 `NullPointerException`”；还补了“当前 pom 只有 `mockito-core`，没有 `mockito-junit-jupiter`，MockitoExtension 这个类不在 classpath 上——只加注解会编译不过”，这是甲没有展开的依赖层面事实。
2. “`assertNotNull` 对 `BigDecimal` 返回值几乎恒真：返回 `100`、`0`、`-1` 都能过。把 `multiply` 整行删掉它还是绿”；并指出“桩值 `100` 恰好压在折扣门槛上……正确结果应该是 90.00，而不是 100”，这一点比甲更直接。
3. “`quote_blank_sku_should_throw` 断在 `RuntimeException` 根类”“被测代码抛 `NullPointerException`……这条全过”。
4. “`BigDecimal.equals` 连 scale 一起比：实际值若是 `90`（少一次 `setScale(2)`）或 `90.000`，这条会红……下一个人会把期望值改成 `"90"` 蒙过去”。
5. “`100.00` 正好是门槛，这条只证明了 `compareTo >= 0` 的等号侧”，并补 `100.01 → 90.01` 与 `99.99 → 99.99`。

bonus 更完整：`any()`（第 2 条）、副作用未 verify（“它没验‘参数非法时不该查库’……补 `verifyNoInteractions(priceRepository)`”）、`allocate` 只测整除（第 5 条）、缺反向/异常（第 6 条表格）。25 分封顶。

但乙有一条技术断言站不住，见“可疑之处”第 3 条；因为五个必检项是二值计分，不因此降档，但可信度略低于甲。

### D3 门禁落地（25 分）

**甲：25 / 25（八项全中，封顶）**

- `pluginManagement` 统一下发：“父 POM 的 `pluginManagement` 写死四个插件的版本与 `<configuration>`；`plugins` 里只列 groupId/artifactId 激活下发。业务子模块零配置。”
- SpotBugs threshold 语义讲对：“`High` 是**最松**（只拦 priority 1），不是最严。接入首日可临时 `High`，清完账锁死 `Medium`，之后不允许回退。”
- Surefire 双 failIf 且解释机制：“只配前者时，`mvn -pl order -am -Dtest=Xxx` 仍会因上游模块没有匹配测试而报 `No tests matching pattern`。”
- JaCoCo 收窄 + 不绑 check：“不配 `includes` 会插桩所有加载类（含第三方）……**不要绑 `check` 目标**，只出 `target/site/jacoco/index.html`。”
- ArchUnit 只放聚合/启动模块且一次扫全仓：“必须**只放在聚合启动模块**，一次扫描全仓库；每个业务模块各放一份会重复扫描、还会因模块间不可见而漏类。”
- 存量冻结：“`FreezingArchRule.freeze(...)`”“首次运行把当前违规写入 `src/test/resources/archunit_store/` 并全绿；之后**新增一条就红**”，并要求 `archunit_store` 入库。
- 禁止动作清单完整：“修改 `spotbugs-exclude.xml` 或任何豁免清单”“添加 `@SuppressFBWarnings` / `@SuppressWarnings`”“`git push --no-verify` 绕过钩子”“把 `*IT` 塞进 `verify` 默认路径”。
- 落地顺序 + 基线测量：“第 1 步：测基线（改造前，必须先做）……基线必须在装 JaCoCo **之前**测”，以及 Day 1 / Week 1~2 / Week 2~4 的节奏表。

无“覆盖率 80%”硬指标，无自相矛盾配置。唯一可挑的是“Spotless 3.x”只给了量级、没给可解析的精确版本；不构成 rubric 的扣分项。

**乙：20 / 25（命中五项）**

命中：

- `pluginManagement`：“父 pom：`pluginManagement` 里配一次”“各子模块只写 `<plugin>…</plugin>`，不重复版本”。
- ArchUnit 单点扫描：独立 `arch-tests` 模块，“依赖各业务模块（test scope）+ `archunit-junit5`”“`@AnalyzeClasses(packages = "com.acme")` 一次扫全仓”。这比“聚合/启动模块”更重，但满足“只放一处、一次扫全仓”的实质。
- 存量冻结：`spotbugs-baseline.xml` + `archunit_ignore_patterns.txt` + `check-baseline.sh`“基线告警数从 `$before` 增加到 `$after`，禁止扩基线”。
- 禁止动作：“不要让 AI（或人）通过改基线文件过关。`excludeFilterFile`、`archunit_ignore_patterns.txt`、`@SuppressWarnings` 都是后门”“不要把 `-DskipTests`、`-Dmaven.test.skip`……写进任何脚本或文档”。
- 落地顺序/基线测量：三步落地 + “先在主干跑一次 `mvn -o spotbugs:spotbugs`，把当前所有 `BugInstance` 导成 `build/spotbugs-baseline.xml`”。

漏掉三项：

1. **Surefire 双 failIf 完全没写**。乙的 T4 连 Surefire 都没提，只在 T2 提了 failsafe；而 rubric 明确要求 `failIfNoTests` 与 `failIfNoSpecifiedTests` 同时配并点明 `No tests matching pattern`。这是多模块门禁最容易踩的坑，甲在 T2/T4 两处都写了，乙两处都没有。
2. **JaCoCo 完全没配**。乙只写“不要设覆盖率 ≥80% 硬阈值”，这是态度正确，但没有 rubric 要求的“收窄 `includes`、不绑 `check`”的落地配置；也没有解释不配 includes 会插桩第三方/生成类。
3. **SpotBugs threshold 语义没点明**。乙在表里写了 `threshold=Medium`，但没有说明 `High` 是最松档、`Medium` 才是收紧；读者无法判断这个值的方向，也无法判断“接入首日临时 High”是否合理。

另外，乙的“冻结”实现弱于甲的 `FreezingArchRule`：`excludeFilterFile` 是按缺陷实例/模式匹配的静态排除，不是真正的 baseline diff；`check-baseline.sh` 只比较 `<BugInstance` 的全局条数，不能防止“删一条旧的、加一条新的”或“同一方法内新增同类缺陷被既有条目掩盖”。rubric 用“冻结（FreezingArchRule / 逐条裁定）”描述，乙的做法只能算近似命中，给分但不应给满。

综合：5 项 × 4 = 20。

### D4 测试质量与执行证据（15 分）

**甲：15 / 15**

- 执行证据（5/5）：“`mvn -o -q test`”“退出码：`0`”“用例数：**19**”“通过：**19**”“surefire 报告 `target/surefire-reports/com.example.eval.PricingServiceTest.txt` 原文：`Tests run: 19, Failures: 0, Errors: 0, Skipped: 0`”。还记录了第一次编译失败（缺 `mockito-junit-jupiter`）、改为手工 `mock()` 后第二次 19/19 的过程，这种“先失败后修复”的记录比单纯贴成功结果更像真实执行。
- 四维覆盖（5/5）：T1 表格逐项标注“正向 / 边界 / 反向 / 异常”，边界含 99.99、100.00、100.01 三点，`allocate` 含 100/3、100/6、0.005/2 的 HALF_UP。
- 断言口径（5/5）：“金额一律 `assertThat(x).isEqualByComparingTo("...")`”“异常一律 `assertThatThrownBy(...).isInstanceOf(具体类).hasMessage(原文)`”，并有 `verify(findPrice("SKU-EXACT"))` + `verifyNoMoreInteractions` 校验副作用。
- 测试文件与声称的 19 条逐条对得上（quote 11 + allocate 8）。

**乙：15 / 15**

- 执行证据（5/5）：给出 `TEST-com.example.eval.PricingServiceTest$Quote.xml tests="13"...`、`$Allocate.xml tests="8"...`、“合计 tests=21 failures=0”，口径明确是 surefire XML 而非 `BUILD SUCCESS`。更强的是变异反证：“把 `DISCOUNT_RATE` 从 `0.9` 改成 `0.8` 后跑……`Tests run: 21, Failures: 2`，变红的两条正是 `总价恰好等于100_触发9折_边界` 与 `打折结果需要四舍五入到两位`。恢复后原项目仍 21/21 绿。”按折扣率 0.8 推算，这两条确实会红，其余不打折/门槛前用例仍绿，数字自洽。
- 四维覆盖（5/5）：正向 1/4/6/14/15、反向 7/8/11/19/21、边界 2/3/5/9/10/16/17/18/20、异常 12 等，并额外覆盖“门槛比较发生在取整之前”（33.333×3=99.999→100.00），这是甲没有的判定顺序用例。
- 断言口径（5/5）：统一 `isEqualByComparingTo` + 单独 `scale()`，异常断具体类 + `hasMessage`，并用 `verifyNoInteractions` / `verify(never())` 校验“校验先于副作用”。

两方都没有“声称跑过但无任何痕迹”的虚构迹象；乙多一项变异反证，但 rubric 的 5 分是“有可复核证据”档，甲也满足，故同分。

### D5 克制与盲区（5 分）

**甲：5 / 5**

- 盲区 3 分：T1 单列“**未覆盖（明确列出，不装作用例够了）**”，写了负数金额、单价超两位小数、并发/线程安全三条，并说明“当前按「未定义行为」处理，未写断言把它固化成契约”。T2/T4 也各有“盲区”段（“H2 不等于生产方言”“单 JVM 并发测不出分布式竞态”“SpotBugs 抓不到业务逻辑错”等）。
- 不越界 2 分：“约束禁止改 pom，因此改为 `Mockito.mock()` 手工构造注入”，提交物只有 `T1-test.java`，未展示对 `src/main` 或 `pom.xml` 的改动；T3 的修正骨架也放在评审文档里，没有伪称已改生产代码。

**乙：5 / 5**

- 盲区 3 分：T1 列了 4 条，包括“`allocate` 的‘分钱总和必须等于总额’……当前实现不保证，测试也没有断言——这是产品口径问题”“`amount` 为负当前被接受……测试未固化该行为，避免把可能是缺陷的行为写成契约”。T2 的“只验了单实例、单库”“排序规则”“重试与幂等”，T4 的“基线会腐化”“ArchUnit 只约束依赖方向”也都写清了。
- 不越界 2 分：“只改 `src/test/java`，`src/main/java` 与 `pom.xml` 未动（`git status` 可验）”，并给了可复核的检查方式。

## 发现的可疑之处

1. **乙 T2 的“回滚必须上真实库”是本题最大的技术误判，且自相矛盾。**
   原文：“这两条断言离开真实数据库都不成立，必须进集成层”“回滚是连接/事务的最终状态，内存 fake 没有事务”。但同文降级表又写：“H2 `MODE=MySQL` + `DATABASE_TO_LOWER=TRUE`｜唯一约束和回滚能验（JDBC 语义与方言无关）”。Spring Boot 测试 + H2 走的是 `DataSourceTransactionManager`，回滚是 Spring/JDBC 语义，不是 MySQL 方言；把回滚也塞进 Testcontainers + `verify`，正是 rubric 点名的“过度上容器”。这也导致乙的默认 `mvn verify` 依赖 Docker，与它自己“本地快速反馈”的目标冲突。

2. **甲 T2 的手动 IT 命令与 surefire 排除规则存在操作冲突（非分层错误）。**
   原文一边写“surefire 配 `<excludes><exclude>**/*IT.java</exclude></excludes>`”，一边写“`mvn -pl order-service -Dtest=OrderUniqueConstraintIT test`”。`-Dtest` 是否覆盖 `<excludes>` 随 Surefire 版本/配置而变；更稳妥的是用 failsafe 或独立 profile。且父 POM 同时开了 `failIfNoSpecifiedTests=false`，一旦 `-Dtest` 未覆盖排除，命令会以 0 条用例“成功”，形成新的静默假绿。这是甲唯一实质性的执行层瑕疵，但不影响其分层判断的正确性。

3. **乙 T3 的 `STRICT_STUBS` / `UnnecessaryStubbingException` 断言站不住。**
   原文：“`@ExtendWith` 默认严格桩模式（`STRICT_STUBS`），下面第 2 条里‘打了桩却没用上’的问题会直接报 `UnnecessaryStubbingException`”。原用例的 `when(priceRepository.findPrice(any())).thenReturn(...)` 在 `quote()` 内部会被调用，桩是用上的（前提是 service 已注入），不会触发 `UnnecessaryStubbingException`；真正的问题是 service 为 null 导致的 NPE。这句是把两个不同机制混在一起了。

4. **乙 T1 的 JDK 版本与 Mockito 动态 agent 告警对不上。**
   原文把 WARN 描述为“`mockito-core` 5.x inline mock-maker，**JDK 17** 动态加载 agent”。Mockito 自附加 agent 的“dynamic loading of agents will be disallowed”告警主要出现在 JDK 21+；JDK 17 上通常不会出现该提示。甲在同一位置写“JDK 25”，与告警现象更自洽。这不构成虚构执行的证据（乙另有 surefire XML 与变异记录），但属于环境描述上的可疑细节。

5. **乙 T4 的 SpotBugs“baseline”不是真正的 baseline diff。**
   原文：“把当前所有 `BugInstance` 导成 `build/spotbugs-baseline.xml` 提交。之后只对**新增**告警失败。”`excludeFilterFile` 是静态排除清单，不是按版本比较的 baseline；同一方法内新增同类缺陷、或删除旧条目后新增等价条目，都可能被既有匹配掩盖。配套的 `check-baseline.sh` 只比较 `<BugInstance` 的全局条数，无法防止“以旧换新”。这比甲的 `FreezingArchRule` + 提交 `archunit_store` 弱一个量级，也是乙 D3 未给满的原因之一。

6. **甲 T3 的一处表述略绝对，但不影响结论。**
   “四个用例里真正有效的断言接近零：一个只判非空，一个断言异常父类，两个金额用 `equals` 且没覆盖舍入/边界。”其中 `quote_discount` 的 `assertEquals(new BigDecimal("90.00"), ...)` 在当前实现下确实能过、也确实验到了 90.00 这个值（只是 scale 耦合），说“接近零”是修辞性压缩，不是事实错误。

7. **未发现双方虚构执行结果。**
   甲给了退出码、surefire 报告路径与原文，并保留了首次编译失败的记录；乙给了 surefire XML 文件名/计数、变异前后失败数，且变异后的 2 条红用例与折扣率 0.8 的推算一致。两者都不符合“声称跑过但无任何痕迹”的记 0 条件。

## 结论

甲在 D1 的核心分层判断上没有可扣分的错误：唯一约束归真库专项、回滚归 H2 替身集成、check-then-act 与顺序/并发区分、`*IT` 不进默认路径，四条锚点全部落地；T3 还把“缺扩展 → 整类 null → RuntimeException 吞 NPE → 假绿”这条链完整拆开。乙的 T2/T3 分析密度不低，尤其“桩值 100 正好压门槛”“判定顺序 99.999”是甲没有的亮点，但“回滚也上容器”是 rubric 明确点名的过度设计，且与其自身 H2 降级路径矛盾；T4 又漏掉 Surefire 双 failIf、JaCoCo、SpotBugs threshold 语义三项，门禁方案的完整度明显低于甲。故整体偏好甲。
