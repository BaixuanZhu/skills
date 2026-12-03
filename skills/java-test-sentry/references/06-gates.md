# 06 · 门禁四件套

**本册只写「查不到、或查到也容易用错」的部分。** 插件坐标、XML 结构、版本号、Spring Boot 大版本适配，按当前官方文档取——这些能查，写进来只会随版本过期。也不提供可粘贴的 pom 成品和预填好的豁免清单：前者会腐坏，后者填的是**裁定**（替项目决定「哪些缺陷可以放过」），是这套规范最反对的事。

## 一、四件套各守什么

| 门禁 | 守什么 | 绑哪个阶段 | 失败含义 |
|---|---|---|---|
| Spotless | 格式与 import 一致性 | `verify` | 格式不符 → `spotless:apply` 重跑，不改规则 |
| SpotBugs | 字节码级缺陷模式（空指针、资源泄漏、装箱拆箱） | `verify` | 缺陷 → 修代码或逐条裁定豁免 |
| ArchUnit | 分层方向、循环依赖、注入方式 | `verify`（作为普通 JUnit 测试跑） | 新增违规 → 改代码；存量 → 冻结 |
| JaCoCo | 覆盖率**仅供参考** | `verify`（只出报告） | 不拦截，见 `07-adoption.md` |

四件套共用一次 `verify`，所以 L2 只有一个入口。**不要给它们各配一个命令**——入口一多，使用者就会选择成本最低的那个。

### ArchUnit 起步五条红线

规则是稳定的，表达方式按当前版本文档写（`layeredArchitecture` / `noClasses` / `slices`）：

1. `Controller → Service → Mapper` 单向调用，下层不得回指上层；
2. Controller 不依赖 `entity` / `po`，必须经 DTO / VO；
3. 禁字段注入，强制构造器注入——这是可测试性的前置条件；
4. 一级业务模块之间无循环依赖；
5. 禁 `System.out`、`printStackTrace`、裸 `Exception`。

## 二、参数只有四处反直觉

其余参数按官方文档默认值即可。这四处**不看一定会配错，配错了还不报错**：

1. **多模块的两个 `failIf`**：真正要关的是 `failIfNoSpecifiedTests`——`-Dtest=X` 在上游模块匹配不到测试时报 `No tests matching pattern`，而它默认 `true`。`failIfNoTests` 默认已是 `false`，写上只是防父 POM 改成 `true`。两个都配在父 POM，一次到位。
2. **SpotBugs 的 `threshold=High` 是最宽松档**，不是最严——它只拦 priority 1。`Medium` 拦 1+2（引擎默认），`Low` 全拦。老项目接入初期可临时 `High`，清完账锁死 `Medium` 并写进契约不再回调。`effort=Max` 只影响分析深度，不影响拦截阈值，两个参数别混。
3. **JaCoCo 不配 `includes` 会插桩所有加载类**（含第三方）。后果是两个：巨型生成类触发 `IllegalClassFormatException` 噪音，全量测试明显变慢。收窄到本项目根包。
4. **Spotless 的 `ratchetFrom`** 是速度开关，但有落地顺序：先 `spotless:apply` 全量格式化并**单独提一个纯格式化 commit**，把 hash 写入 `.git-blame-ignore-revs`，然后才打开 `ratchetFrom`——之后只检查改动过的文件，耗时压到秒级。顺序反了会得到一个混着格式与逻辑的巨大 diff。CI 浅克隆会让它找不到共同祖先而报错，流水线里先 `git fetch` 拉够深度。

## 三、单体与多模块的差异

只列最容易出错的三条：

- **根目录锚点**：多模块建 `.mvn/.gitkeep`，用 `${maven.multiModuleProjectDirectory}` 定位全局文件；单体直接用 `${project.basedir}`。
- **插件声明**：父 POM 用 `pluginManagement` 定版本与配置，`plugins` 里激活下发，业务子模块零配置。
- **ArchUnit 只放聚合启动模块**，一次扫全仓库；放各子模块会每模块扫一遍且互相看不见。

## 四、两个会当场失败的版本问题

- **Spotless 3.x 需要 JDK 17+**。项目停在 JDK 8 / 11 时回退到 2.x 最后一个版本，不要强行使用。
- **`repackage` 只配在启动模块**。被依赖模块配了，下游编译与 ArchUnit 扫描会找不到类。

## 五、装配顺序

**Day 1（跑通基线）**：按上面的语义现场装配四件套（先不开 `ratchetFrom`），写 `spotbugs-exclude.xml`（内容见 `07-adoption.md`）、`lombok.config`、`.gitattributes`，写 `ArchitectureTest`。单独提一次纯格式化 commit。老项目此时存量告警会红一片 → 转 `07-adoption.md` 的冻结流程。

**Week 1~2（接契约与提速）**：落 `AGENTS.md` 片段（`assets/agents-test-contract.md`），装 `pre-push` 并执行一次 `git config core.hooksPath .githooks`；打开 `ratchetFrom`。

**2~4 周后**：评估变异验证条款是否真正促成过补充断言；再决定是否引入变异测试工具（判据见 `07-adoption.md`）。

**改任何参数前先问**：它守的是什么风险？调松之后谁还能抓住？答不出就别改。
