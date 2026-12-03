# 02 · 纯单测与契约切片的判断要点

本册只收**模型容易判错**的地方。断言 API 怎么写、依赖坐标是什么，查文档即有，不在此列。判据在正文「用例设计」与「断言三禁令」两节，冲突时判据优先。

## 一、注解落哪档

| 写法 | 档 |
|---|---|
| `@Mock` + `@InjectMocks`（或只装 mock 的 `@TestConfiguration`） | 纯单测 |
| `@WebMvcTest` / `@JsonTest` / `@RestClientTest` | 契约切片（只验接线，默认不加载数据源） |
| `@SpringBootTest`（默认 `MOCK`）+ 内存库 | 替身集成 |
| `@SpringBootTest(webEnvironment = RANDOM_PORT)` | 由数据源定档，它只表示走真实 HTTP 管道 |
| `@DataJpaTest` / `@JdbcTest` | 看 `replace`：`ANY` 换库 = 替身，`NONE` = 真实引擎 |

拿不准时问一句：**这个测试跑起来会不会连一个真实进程或端口？** 会，就不在纯单测档。

`@MockitoBean`（旧 `@MockBean`）只出现在切片或上下文测试里，纯单测用了它说明档位选错了。

## 二、Mock 纪律

只 mock 被测类的**直接协作者**，且只 mock 无法控制的东西。

| 规则 | 理由 |
|---|---|
| 不 mock 值对象、wrapper、DTO | 重建不出同一实例；该校验构造内容 |
| 不 mock 被测类自身 | 需要 mock 它就说明这个类不可测，先拆分（见 `00-testable-design.md`） |
| `spy` 一律用 `doReturn` / `doThrow` | `when(spy.x())` 会先执行真实方法，副作用已经发生 |
| `mockStatic` 只用于第三方库内部，且必须 try-with-resources | 自己代码的静态调用是设计问题；不关会泄漏到同线程后续测试 |
| 不 stub 被测方法的内部调用链 | 那是测实现，不是测行为 |
| 不为「以后可能用」加 stub | 严格桩模式下多余 stub 直接报红 |

## 三、只有两条断言禁令是反直觉的

其余写法查 AssertJ 文档即可。这两条不看会写错：

- **金额、小数用比值不用 `equals`**——`equals` 连 scale 一起比，恰好一致时掩盖了「固定两位小数」这个真要求。要校小数位单独断 `scale()`。
- **副作用入参不许用 `any()`**——`any()` 等于宣布「传什么都行」。用 `ArgumentCaptor` 捕获后逐字段断言。

## 四、一个方法写几条

- 每个 `if` / `switch` 分支至少被一条用例走到；
- 有效 / 无效等价类逐项核对——`null`、空串、越界容易遗漏；
- 3~8 条是常态。超出先自问是否在凑同质变体——那是冗余，不是覆盖。

## 五、契约切片的三条判断

- **只 mock 边界协作者**，不 mock 被测 Controller 的内部；断言 status + 响应体关键字段，不碰实现细节。
- **漏 mock 导致启动失败是好事**——它暴露了被测组件真实的隐式依赖。不要为了让测试通过而补充无关 mock。
- **切片换了数据源就不再是切片**：显式 `replace = ANY` 换成内嵌库并开始断言 SQL 行为时，按替身集成的标准要求它（数据清理、逐字段断言），不要以切片的低成本名义承担替身层的责任。

## 六、两条版本纪律

- **JUnit 4 与 5 不在同一模块混用**——生命周期注解不互通，症状是 `@Before` 静默不执行。
- **要用 `@Mock` / `@ExtendWith(MockitoExtension.class)`，必须加 `mockito-junit-jupiter`**——它和 `mockito-core` 是两个 artifact，只引后者时这些注解编译不过。缺这个依赖就退回手写 `Mockito.mock()`，不要为注解修改构建文件。
