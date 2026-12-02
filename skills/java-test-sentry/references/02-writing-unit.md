# 02 · 纯单测与契约切片的编写规范

本册给**写法**。判据在正文「用例设计」与「断言三禁令」两节——两者冲突时判据优先：写法可以随项目变，判据不能。

## 一、先看注解落哪档

| 写法 | 档 | 判定要点 |
|---|---|---|
| 无 Spring：`@Mock` + `@InjectMocks`（`@ExtendWith(MockitoExtension.class)`） | 纯单测 | 首选，零上下文 |
| `@TestConfiguration` + `@Import`，上下文里只有 mock 与纯内存对象 | 纯单测 | 起了上下文但不碰外部 |
| `@WebMvcTest` / `@JsonTest` / `@RestClientTest` | 契约切片 | 只验接线，默认不加载数据源 |
| `@SpringBootTest`（默认 `MOCK`）+ 内存库 | 替身集成 | 见 `03-writing-integration.md` |
| `@SpringBootTest(webEnvironment = RANDOM_PORT)` | 由数据源定档；它只表示走真实 HTTP 管道 | 见 `03-writing-integration.md` |
| `@DataJpaTest` / `@JdbcTest` | 替身或真实引擎 | 看 `replace`：`ANY` 换库 = 替身，`NONE` = 真实 |
| `@MockitoBean`（旧 `@MockBean`） | 切片或上下文测试 | 不出现在纯单测里 |

拿不准时问一句：**这个测试跑起来会不会连一个真实进程或端口？** 会，就不在纯单测档。

## 二、Mock 纪律

只 mock 被测类的**直接协作者**，且只 mock 你控制不了的东西。

| 规则 | 理由 |
|---|---|
| 不 mock 值对象、wrapper、DTO | 重建不出同一实例；该校验构造内容，用 `ArgumentCaptor` |
| 不 mock 被测类自身 | 需要 mock 它就说明这个类不可测，先拆（内部 `new`、静态调用；拆法见 `00-testable-design.md`） |
| `spy` 一律用 `doReturn` / `doThrow` | `when(spy.x())` 会先执行真实方法，副作用已经发生 |
| `mockStatic` 是最后手段，且必须包 try-with-resources | 否则泄漏到同线程后续测试 |
| 不为「以后可能用」加 stub | 严格桩模式下多余 stub 直接报红 |
| 不 stub 被测方法的内部调用链 | 那是测实现，不是测行为 |

时间与随机：注入 `Clock.fixed(...)` / 固定种子 / `IdGenerator` 接口。不要用 `mockStatic(LocalDate.class)` 绕——`LocalDate` 是你自己调的，那是设计问题，不是测试问题；只有第三方库内部的静态调用才轮得到 `mockStatic`。接缝判据见 `00-testable-design.md`。

## 三、断言写法对照

| 场景 | 写法 |
|---|---|
| 金额、小数 | `isEqualByComparingTo("90.00")`；要校小数位就 `assertThat(actual.scale()).isEqualTo(2)` |
| 抛异常 | `assertThatThrownBy(() -> ...).isInstanceOf(IllegalArgumentException.class).hasMessage("...")` |
| 集合内容 | `containsExactlyInAnyOrder(...)`；只关心某些字段用 `extracting(Foo::getId).containsExactly(...)` |
| 集合规模 | `hasSize(n)` + 逐元素关键字段，不接受「非空即过」 |
| 简单值 | `isEqualTo(...)` |
| 只验不抛异常 | `assertThatCode(...).doesNotThrowAnyException()`——把意图写出来，别留空方法体 |
| 对象整体 | `usingRecursiveComparison()`；项目已有 `assertPojoEquals` 一类工具时跟随 |
| 副作用入参 | `ArgumentCaptor` + `verify(mock).method(captor.capture())`，再逐字段断言 |
| 调用次数 | `verify(mock, times(1))`；「不该发生」用 `never()` |

项目统一用 JUnit 原生 `Assertions` 时跟随，但金额仍走 `compareTo(actual, expected) == 0`，不用 `assertEquals`。

## 四、一个方法写几条

正文「用例设计」给的是四维骨架，落到单测层补三条：

- 每个 `if` / `switch` 分支至少被一条用例走到；
- 有效 / 无效等价类清单逐项打勾——`null`、空串、越界最易漏；
- 3~8 条是常态，超出先自问是否在凑同质变体（那是冗余不是覆盖）。

决策表只对**存在业务组合规则**的逻辑画，列数即用例数；条件相互独立时各取等价类代表值，不展开全排列，规模大用 pairwise 压缩。代表值复核：同区间换一个值，期望行为应不变；变了说明等价类划错。

## 五、契约切片怎么写

- 只 mock 边界协作者（Service / Client），不 mock 被测 Controller 的内部；
- 断言 status + 响应体关键字段，不断言异常堆栈或内部实现；
- 业务分支矩阵不铺在这一层——切片验接线，分支归纯单测；
- 漏 mock 导致启动失败是**好事**：它暴露了被测组件真实的隐式依赖；
- JSON 编解码用 `@JsonTest`，不要在 `@SpringBootTest` 里顺手验序列化；
- 切片默认不加载数据源。显式 `replace = ANY` 换成内嵌库并开始断言 SQL 行为时，就按替身集成的标准要求它（数据清理、基类、逐字段断言），别用切片的低成本名义承担替身层的责任。

## 六、版本与框架纪律

- **JUnit 5 为主**；JUnit 4 项目按既有写法跟随，**同一模块不混用**——生命周期注解不互通，混用会出现「`@Before` 不执行」这类静默失效。
- Spring Boot 项目一行 `spring-boot-starter-test`，已含 JUnit 5 + Mockito + AssertJ。
- 非 Spring 项目按需引 `junit-jupiter` / `mockito-core` / `assertj-core`。**要用 `@ExtendWith(MockitoExtension.class)` 或 `@Mock` / `@InjectMocks`，必须再加 `mockito-junit-jupiter`**——这是两个 artifact，只引 `mockito-core` 时这些注解编译不过。缺这个依赖就退回手写 `Mockito.mock()` 构造注入，别为了注解去改构建文件。
- 版本跟随项目既有 BOM；升级造成的编译错误按报错改，不在本册维护版本事实清单。

## 七、这一档的自检

- [ ] 跑起来不连任何真实进程或端口；
- [ ] 每条断言能答出「哪行代码坏了它会红」；
- [ ] 副作用有 `verify` + 精确参数，没有 `any()`；
- [ ] 时间与随机源已注入，没有 `Thread.sleep`，不依赖执行顺序。
