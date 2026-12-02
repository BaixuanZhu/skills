# 03 · 替身集成与真实引擎专项的编写规范

本册给**写法**，判据在 SKILL.md 第一节（分档与准入制）。两档共用一套数据隔离与执行路径的选择，差异在数据源与断言对象。

## 一、档位由数据源决定，不由注解决定

| 写法 | 档 |
|---|---|
| `@SpringBootTest`（`MOCK`）+ 内存库 / 嵌入式缓存 | 替身集成 |
| `@SpringBootTest` + `@AutoConfigureTestDatabase(replace = NONE)` + 真实库 | 真实引擎 |
| `@SpringBootTest(webEnvironment = RANDOM_PORT)` | 由数据源定档；它只表示走真实 HTTP 管道 |
| `@Testcontainers` + `@Container`，命名 `*IT` | 真实引擎 |
| `@DataJpaTest` / `@JdbcTest` + `replace = NONE` | 真实引擎（默认 `ANY` 换库属替身） |

同一个注解换个数据源就换档，所以判断永远落在「这条断言依赖哪个数据源的行为」上，不落在注解名上。切片侧的注解表见 `02-writing-unit.md`。

`RANDOM_PORT` 是 HTTP 管道的开关，不是档位标签：配 H2 属替身集成，配 Testcontainers 才是真实引擎专项。

**命名跟着档位走。** `*IT` 只留给真实引擎专项——它会被 surefire 排除、不进 L2。替身集成的类名不要用 `*IT`，否则会静默退出日常门禁，成为「写了但从不跑」的测试，这比没写更难发现。

## 二、执行路径三选一

| 环境 | 路径 | 代价 |
|---|---|---|
| 有 Docker（本机或 CI） | Testcontainers，镜像 tag 对齐生产 | 单条十秒级，首次拉镜像慢 |
| 无 Docker，本机能起真实库 | 连本地实库 + 每个测试类独立 schema | **不可重复**：换机器或上 CI 就挂，库版本可能与生产不一致 |
| 都没有 | 能验的用同族嵌入式替身验，不能验的列清单移交真库 | 有盲区，必须逐条写明 |

**同族嵌入式替身**指同一类依赖的内存版：关系库用 H2（`MODE` 对齐目标库）、缓存用嵌入式 Redis、消息用内嵌 broker。没有同族替身的组件（特定 NoSQL）就不验，直接进移交清单。

**选了哪条必须写进回复**（例：「走第二条，依赖本机 MySQL，不可重复」）。用替身时同样要标注：「非生产方言，以下行为未验」并列出移交真库的清单。

## 三、数据隔离三选一

| 手段 | 适用 | 代价 |
|---|---|---|
| 测试方法 `@Transactional` 回滚 | 只有 `MOCK` 模式的 `@SpringBootTest` 与切片测试 | `RANDOM_PORT` 下完全失效 |
| `@Sql` / 精确 `DELETE` 清理 | 任何模式 | 要写清理语句，漏表就残留 |
| 每个测试类独立库名 / 独立容器 | 需要并行、需要真提交的用例 | 上下文或容器多一份，启动更慢 |

**验回滚的用例不能用测试级 `@Transactional`**——Service 的事务会并入测试事务，回滚断言恒真。原因与验证方法见 `05-pitfalls-integration.md` 机制一。

## 四、Testcontainers 写法要点

```java
@SpringBootTest(classes = XxxIT.Application.class)   // 裁剪后的最小上下文
@Testcontainers
class NormalizerTaskIdempotencyMysqlIT {

    @Container
    static final MySQLContainer<?> MYSQL = new MySQLContainer<>("mysql:8.4.11") // 对齐生产 patch 版本
            .withDatabaseName("test").withUsername("root").withPassword("");

    @DynamicPropertySource
    static void datasource(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", MYSQL::getJdbcUrl);
        registry.add("spring.datasource.driver-class-name", MYSQL::getDriverClassName);
    }

    @SpringBootConfiguration
    // 只导入本次验证必需的自配置；列表按项目实际依赖调整，不要整包扫描
    @ImportAutoConfiguration({DataSourceAutoConfiguration.class, MybatisAutoConfiguration.class})
    static class Application { }
}
```

- **容器必须 `static`**：非 `static` 是每个测试方法启停一次，单条从十秒变成分钟级。
- **镜像 tag 对齐生产 patch 版本**，不要写 `mysql:8` 这类浮动 tag——真实库测试的价值就是「与生产同版本行为」，浮动 tag 会让测试语义随镜像漂移。具体数值写进项目配置，不在本册维护。
- **裁剪上下文**：`classes =` 指向一个只 `@Import` 必需自配置的内部类，不启动完整应用。容器已经十秒了，别再叠一份完整上下文启动。
- Boot 3.1+ 可用 `@ServiceConnection` 省掉手工 `@DynamicPropertySource`。
- 起多个容器时检查连接数：上限是「并行类数 × 池大小」，打满表现为随机卡住而非变慢。

## 五、写几条：准入制定性，值守定量

准入五条决定**能不能写**（见 SKILL.md 第一节），下面决定**写几条**：

| 值守情况 | 数量 |
|---|---|
| 有专职测试 / QA | 只保留冒烟 + 核心链路，不自建逐特性用例；用户明示要才写 |
| 无专职测试（个人 / 小团队） | 冒烟优先于逐特性——部署炸比逻辑错更致命 |
| 两种情况都一样 | 每个特性 1~3 条，只锚定真实行为；分支矩阵不铺在这一层 |

**普通 CRUD 用例发现即删**：它在替身层已经验过，拉到真实引擎上是蹭容器，十秒买一秒的东西。

## 六、断言与验证要点

- **结构化断言**：status + 响应体字段。`curl` 返回 200、手动起应用肉眼判断，都不算测试。
- **全链路验证**走 `RANDOM_PORT` + 真实客户端（`TestRestTemplate` / `RestTestClient` / `RestAssured`），不要用进程内 MockMvc 冒充。
- **断言打在驱动行为差异上**：方言效果（`ON DUPLICATE KEY UPDATE` 后的字段值）、真并发（多线程 + 屏障对齐起跑）、回填 id 的数量与顺序。顺序调两次验的是幂等，不是竞态。
- **启动日志的 WARN / ERROR 必须排查**：Bean 条件装配被跳过、迁移部分失败、连接池降级，往往只打日志不抛异常。
- **异步等待用轮询直到超时**，不用固定 `sleep`；断言要能区分「还没写」和「写错了」。
- **外部依赖一律 WireMock**，端口动态分配并经 `@DynamicPropertySource` 注入——固定端口并行跑会撞车。

## 七、这一档的自检

- [ ] 档位由数据源决定，注解只是表象；
- [ ] 回复里写明了走哪条执行路径；用替身时标了盲区并列了移交清单；
- [ ] 每个特性 ≤3 条，分支矩阵不在这一层；
- [ ] 验回滚的用例没有用测试级 `@Transactional`；
- [ ] 容器是 `static`，镜像 tag 对齐生产，上下文已裁剪。
