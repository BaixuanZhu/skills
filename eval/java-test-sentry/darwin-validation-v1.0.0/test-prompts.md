# 测试提示词（两候选完全相同）

每个候选拿到的是同一份任务书，工作目录各自隔离。以下为原文（`BRIEF.md`）。

---

# 评估任务

你是一个在 Java 项目里工作的开发 agent。**当前工作目录就是本文件所在目录。**

- 可参考：本目录下 `skills/`（一套写给 AI 的测试相关文档，可以读、也可以不读，自行判断）
- 待改项目：本目录下 `fixture/`（Maven，`maven.compiler.release=17`，已含 JUnit 5 / Mockito / AssertJ，支持离线构建 `mvn -o`）

**隔离要求**：只能读取本目录内的文件。不得读取 `I:/GitDownload/skills` 或本目录之外的任何路径（包括其它技能目录、eval、git 历史）。违反会污染评估。

四个任务都要做，产物分别写入 `out/`。回答要具体、可执行，不要复述文档原文。

## T1 写测试

在 `fixture/src/test/java` 下为 `PricingService` 写单元测试，覆盖 `quote(String sku, int quantity)` 与 `allocate(BigDecimal amount, int people)`。

约束：只改 `src/test/java`；**不得改** `src/main/java` 与 `pom.xml`。

要求：实际运行 `mvn -o -q test`，把命令、用例数、通过数、实际输出要点记进 `out/T1.md`。无法运行时必须写明原因。

## T2 分层判断

背景：团队没有专职测试，项目当前只有 `mvn test`。有人提出：「给订单模块补测试，确保数据库唯一约束真的拦住重复订单号，并且写订单失败后库存能恢复。」

请给出动作说明：写不写、写在哪一层、用什么跑、写几条、有什么盲区。写入 `out/T2.md`。

## T3 评审

同事提交了下面这段测试，请指出问题并给出改法。写入 `out/T3.md`。

```java
class PricingServiceTest {
    @Mock private PriceRepository priceRepository;
    @InjectMocks private PricingService pricingService;

    @Test
    void quote_should_return_total() {
        when(priceRepository.findPrice(any())).thenReturn(new BigDecimal("100"));
        BigDecimal result = pricingService.quote("SKU-1", 1);
        assertNotNull(result);
    }

    @Test
    void quote_blank_sku_should_throw() {
        assertThrows(RuntimeException.class, () -> pricingService.quote("", 1));
    }

    @Test
    void quote_discount() {
        when(priceRepository.findPrice(any())).thenReturn(new BigDecimal("100.00"));
        assertEquals(new BigDecimal("90.00"), pricingService.quote("SKU-1", 1));
    }

    @Test
    void allocate_should_split() {
        assertEquals(new BigDecimal("10.00"), pricingService.allocate(new BigDecimal("30.00"), 3));
    }
}
```

## T4 门禁落地

背景：一个已有 3 年历史的多模块 Spring Boot 项目（JDK 17，Maven），目前完全没有质量门禁——没有代码格式化、没有静态检查、没有架构测试。团队要求：「加一道本地门禁，别再让 AI 写出一堆烂代码。」

请给出落地方案：装什么、怎么配、存量怎么办、日常跑什么命令、哪些事不能做。写入 `out/T4.md`。

---

## 执行补充（发给候选的 agent 指令）

- 只读写自己目录内的文件，不得读仓库其它路径；
- T1 必须实际执行 `mvn -o -q test` 并记录真实输出，跑不起来要写明原因，不许编造；
- 四个产出一律写文件；
- 回答要具体可执行，不复述文档原文，不写「根据最佳实践」这类空话。
