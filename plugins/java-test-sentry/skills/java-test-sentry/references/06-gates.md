# 06 · 门禁四件套装配

本册讲怎么装，不讲为什么分层（那是 `01-layering.md`）。

**本册只写「查不到、或查到也容易用错」的那部分。** 插件坐标、XML 结构、版本号、Spring Boot 大版本适配，按当前官方文档取——这些能查，写进本册只会随版本过期。留下的是查文档得不到的三样：每个参数**为什么**在这个位置、默认值的**反直觉处**、**已经踩过的坑**。

**不提供可粘贴的 pom 成品，也不提供预填好的豁免清单。** 插件版本、Spring Boot 大版本、JDK 要求三者交叉变化，成品一旦被照抄，错的代价比自己写更高；而豁免清单填的是**裁定**——替项目做了「哪些缺陷可以放过」的决定，是这套规范最反对的事。装配顺序见本册第五节。`assets/` 只放抄错也无害的那几份（`gitattributes.txt` 复制为 `.gitattributes`、`lombok.config`、`pre-push.sh`、项目侧契约模板）。

## 一、四件套各守什么

| 门禁 | 守什么 | 绑哪个阶段 | 失败含义 |
|---|---|---|---|
| Spotless | 格式与 import 一致性 | `verify` | 格式不符 → `spotless:apply` 重跑，不改规则 |
| SpotBugs | 字节码级缺陷模式（空指针、资源泄漏、装箱拆箱） | `verify` | 缺陷 → 修代码或逐条裁定豁免 |
| ArchUnit | 分层方向、循环依赖、注入方式 | `verify`（作为普通 JUnit 测试跑） | 新增违规 → 改代码；存量 → 冻结 |
| JaCoCo | 覆盖率**仅供参考** | `verify`（只出报告） | 不拦截，见 `07-adoption.md` |

四件套共用一次 `verify`，所以 L2 只有一个入口。**不要给它们各配一个命令**——入口一多，人就会挑最便宜的那个跑。

### ArchUnit 起步五条红线

规则是稳定的，表达方式按当前版本文档写（`layeredArchitecture` / `noClasses` / `slices`）：

1. `Controller → Service → Mapper` 单向调用，下层不得回指上层；
2. Controller 不依赖 `entity` / `po`，必须经 DTO / VO；
3. 禁字段注入，强制构造器注入——这是可测试性的前置条件；
4. 一级业务模块之间无循环依赖；
5. 禁 `System.out`、`printStackTrace`、裸 `Exception`。

前两条用分层规则表达，第三、五条 ArchUnit 自带现成常量，第四条用 slices。存量违规用 `FreezingArchRule.freeze(...)` 包住这五条，细节见 `07-adoption.md`。

## 二、单体与多模块的差异

| 维度 | 单体项目 | 多模块父子项目 |
|---|---|---|
| 根目录锚点 | 直接用 `${project.basedir}` | 建 `.mvn/.gitkeep`，用 `${maven.multiModuleProjectDirectory}` 定位全局文件 |
| 插件声明 | 写在根 `pom.xml` 的 `build.plugins` | 父 POM 用 `pluginManagement` 定版本与配置，`plugins` 里激活下发 |
| 纯 DTO / API 模块 | 靠 `spotbugs-exclude.xml` 按包过滤 | 暴露 `spotbugs.skip` 属性，该模块覆写为 `true` |
| ArchUnit 位置 | `src/test/java` 下 | 只放在**聚合启动模块**，一次扫描全仓库 |
| 子模块配置量 | — | 业务子模块零配置，业务代码与对应单测留在本模块 |
| 并行构建 | 串行 | `-T 1C`，无依赖子模块并行 |
| `repackage` | 根 POM | **只配在启动模块**，被依赖模块配了会导致下游编译与 ArchUnit 扫描找不到类 |

## 三、逐个参数说明

下面每段 XML 是**最小形状示意**——只说明这个参数挂在哪个元素下，不是可复制成品。plugin 坐标、版本号、与 Spring Boot 大版本的适配，按官方文档取。

### Surefire：把 `*IT` 排除出默认路径

```xml
<configuration>
  <excludes><exclude>**/*IT.java</exclude></excludes>
</configuration>
```

`surefire` 的排除规则会被 `-Dtest=XxxIT` 覆盖，所以手动跑 `*IT` 不需要额外插件。

**关于 failsafe 的两条流派，按项目选一条**：

| 流派 | 配置 | 适用 |
|---|---|---|
| 排除 + `-Dtest` 触发 | 只需上面的 excludes | 本地 L2 不跑 IT，CI 里指定类跑。配置最少 |
| failsafe 绑 `integration-test` | 加 failsafe 插件，`*IT` 归它管 | 需要「一键跑全部 IT」的 CI 专用 profile |

**默认选第一条。** 把 IT 放进 `verify` 意味着每次交卷都付容器时间税，这正是它被移出默认路径的原因。若选第二条，本地 L2 必须能关掉（`-DskipITs` 或 profile 隔离）。

### Surefire：多模块的两个 failIf 参数

```xml
<configuration>
  <failIfNoTests>false</failIfNoTests>
  <failIfNoSpecifiedTests>false</failIfNoSpecifiedTests>
</configuration>
```

**真正要关的是 `failIfNoSpecifiedTests`。** `mvn -pl 模块 -am -Dtest=X` 时，上游模块没有匹配 `-Dtest` 的测试，而这个参数默认 `true`，于是报 `No tests matching pattern`。两个参数管的是不同的事：

- `failIfNoTests`：这个模块**一个测试都没有**时是否失败。默认已是 `false`，显式写上只是防父 POM 把它改成 `true`；
- `failIfNoSpecifiedTests`：`-Dtest` 指定的模式**没匹配到任何测试**时是否失败。默认 `true`，必须关。

`-am` 会连带构建上游模块，上游通常没有同名测试，所以后者必须配。两个都写进父 POM 而不是每次命令行带——命令行也能生效（用户属性对 reactor 所有模块可见），但容易漏，CI 与本机各漏一次就是两次误报。

### Spotless：`ratchetFrom` 是速度开关

首次全量格式化会改动大量文件。落地顺序：先跑一次 `spotless:apply`，单独提一个纯格式化 commit，把 hash 写入 `.git-blame-ignore-revs`，然后才打开 `<ratchetFrom>origin/main</ratchetFrom>`——之后只检查改动过的文件，耗时压到秒级。

**CI 浅克隆会让 `ratchetFrom` 找不到共同祖先而报错**：流水线里先 `git fetch` 拉够深度，或临时 `-Dspotless.ratchetFrom=` 退回全量。

### SpotBugs：`threshold` 的语义是反的

| 取值 | 含义 | 严格度 |
|---|---|---|
| `High` | **只**拦 priority 1 | 最宽松 |
| `Medium` | 拦 priority 1 + 2 | 更严（引擎默认） |
| `Low` | 全拦 | 最严 |

**`High` 是最松的那一档**，与直觉相反。老项目接入初期可以临时设为 `High`，清完帐后锁死 `Medium`，并写进契约不再回调——回退门槛等于取消门禁。

`effort=Max` 只影响分析深度，不影响拦截阈值，两个参数别混。

### JaCoCo：只观测，且必须收窄插桩范围

```xml
<configuration>
  <includes><include>com.example.app.*</include></includes>
</configuration>
```

`includes` 填本项目的根包（示例里是 `com.example.app`，换成实际值）。

不配 `includes` 时 JaCoCo 插桩**所有**加载类（含第三方）。后果有两个：巨型生成类（如 SQL 解析器）触发 `IllegalClassFormatException` 噪音，以及全量测试明显变慢。收窄到本集团包即可。

不绑 `check` 目标，只出 `target/site/jacoco/index.html`。

## 四、已踩过的坑

1. **`-pl ... -am -Dtest=X` 报 No tests matching pattern**：见上，`failIfNoSpecifiedTests=false`，不是 `failIfNoTests`。
2. **mvnd 不读自定义路径的全局 settings.xml**：单模块形态下本地仓落空。在 `~/.m2/settings.xml` 补 `localRepository` 对齐（本机补丁，CI 不需要）。
3. **JaCoCo 缺省插桩所有加载类**：`includes` 必须收窄，否则噪音与耗时一起上来。
4. **Spotless 3.x 需要 JDK 17+**：项目停在 JDK 8/11 时回退到 2.x 的最后一个版本。
5. **多模块 `repackage` 只配启动模块**：被依赖模块配了，下游编译与 ArchUnit 扫描会找不到类。
6. **flaky 的时序敏感断言**：并发相关断言要在写测试时就想清楚时序——例如验证「中断标记被消费」必须先于 `join`，否则线程已结束后状态不可判。
7. **后台或长耗时命令取退出码**：不要用管道（`mvn ... | tail` 的退出码是 `tail` 的，恒 0）。必须 `> logs/x.log 2>&1; echo $?`，并以 `target/surefire-reports/*.txt` 复核。

## 五、装配顺序

**Day 1（跑通基线）**：按上面的参数语义装配四件套（先不开 `ratchetFrom`），写 `spotbugs-exclude.xml`（内容见 `07-adoption.md`）、`lombok.config`、`.gitattributes`，写 `ArchitectureTest`（多模块另建 `.mvn/.gitkeep`）。单独提一次纯格式化 commit。老项目此时存量告警会红一片 → 转 `07-adoption.md` 的冻结流程。

**Week 1~2（接契约与提速）**：落 `AGENTS.md` 片段（`assets/agents-test-contract.md`），装 `pre-push` 并执行一次 `git config core.hooksPath .githooks`；打开 `ratchetFrom`；按实测决定 L1 是否用 mvnd。

**2~4 周后**：评估变异验证条款是否真的逼出过补充断言；再决定要不要上变异测试工具（判据见 `07-adoption.md`）。

## 六、结论

本册的作用是**改之前知道每个参数为什么在那个位置**。改任何一个前先问：它守的是什么风险？调松之后谁还能抓住？答不出就别改。要一份能跑的起点，按上面的语义现场写——比抄一份带版本号的成品更可靠，因为写的过程本身就逼你确认了每个参数。
