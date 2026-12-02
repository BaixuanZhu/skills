# BaixuanZhu Skills

[English](./README.en.md) | **中文**

面向**中文 Java / Spring 生态**的 Agent Skills 套装。覆盖编码契约、项目测试规范与本地质量门禁、主流框架（Sa-Token / MyBatis-Plus）开发、敏捷流程——让 AI 编码助手在中文 Java 项目里表现得更专业。

## 安装

支持两种安装方式，**任选其一**。两种方式安装的是同一份技能内容。

### 方式一：Claude Code（推荐）

每个技能都是独立的 plugin，**可单独安装**你需要的：

```
/plugin marketplace add BaixuanZhu/skills
/plugin install java-standard         # 按「插件名」安装，一个插件可能含多个技能
/plugin install java-test-sentry
```

> 插件名见下方「包含的插件」表格。装多个就重复 `/plugin install <插件名>`。
>
> **从 `java-test` 升级**：原 `java-test` 插件（`java-unit-test` + `java-integration-test` 两技能）已合并为 `java-test-sentry`，旧插件已下架。先 `/plugin uninstall java-test`，再装新的。

### 方式二：npx skills（其他 Agent 通用）

适用于 Cursor / Codex / Zed / Windsurf / Gemini CLI 等 41+ agent。会把技能文件**复制到你的项目**（可自行编辑）：

```bash
npx skills add BaixuanZhu/skills
```

> **两者区别**：Claude Code plugin 是托管只读包，更新随插件走；`npx skills` 给你的是可编辑文件副本，更灵活但需自己跟进更新。

## 包含的插件

| 插件 | 包含技能 | 用途 | 适用场景 |
|------|----------|------|----------|
| **java-standard** | `java-contract` | 读 pom 定目标 JDK，把边界决策（八项）落成 `.claude/rules/java-contract.md`——用前主动读一次（不会自动注入），写完编译验证；附按失效模式追问的存量审查七组 | 新项目立规矩、定某个方法返回 null 还是空集合、审存量代码 |
| **java-test-sentry** | `java-test-sentry` | 项目测试规范：先管**代码形状**（可测试 / 可验证 / 可复现——依赖与时间随机走构造注入、失败要显式、不吞异常），再按「断言离开什么还能成立」分**六档**（纯单测 / 契约切片 / 替身集成 / 真实引擎专项 / 结构红线 / 静态检查），配 L1/L2/L3 节奏与四件套门禁。唯一判据是**把被测代码改坏这条断言会不会红**；覆盖率只观测、质量靠变异抓杀举证；存量冻结、增量硬拦。附抄错也无害的装配件（`.gitattributes` / `lombok.config` / pre-push / 项目契约模板） | 写业务代码时判断可测性、写或评审测试、判断断言该放哪一层、给项目装门禁、老项目接入、诊断「全绿但线上出问题」 |
| **sa-token-dev** | `sa-token-dev` | Sa-Token 权限认证框架开发助手 | 登录鉴权、权限角色、SSO、JWT、会话管理 |
| **mybatis-plus-dev** | `mybatis-plus-dev` | MyBatis-Plus ORM 增强框架开发助手 + 项目播种机制 | CRUD、分页查询、Mapper/Service 层、事务、逻辑删除 |
| **agile** | `using-agile`<br>`agile-strategic`<br>`agile-backlog`<br>`agile-sprint` | 敏捷套件（4 技能合一）：入口路由 → 愿景/架构 C4/ADR → 产品待办 → Sprint 规划。待办真源是 `backlog.json`，人读的 `PRODUCT-BACKLOG.md` 由脚本渲染。**附带三个 hook**：按项目当前阶段（冲突裁决 / 回填闭环 / 建愿景 / 架构选型 / 建待办 / 排 Sprint / Sprint 进行中）每轮注入「下一步该做什么 + 这步最容易漏的铁律」，没有 `agile-docs/` 的项目只在规划类提问上提示一次入口，不用手动调入口技能；写 `backlog.json` 后校验结构、重渲染并核对 Sprint 点数（统计不再由模型现场算，手改渲染产物会被回滚） | 从零做项目规划、迭代管理、写架构决策记录 |

### 分层建议

- **通用底座**（几乎必装）：`java-standard` + `java-test-sentry`
- **框架增强**（按技术栈选）：`sa-token-dev` / `mybatis-plus-dev`
- **敏捷流程**（团队选装）：`agile`（入口 `using-agile` 自动路由到其余三个）

## 维护

技能内容在 `skills/<name>/` 直接编辑；`plugins/<name>/` 是为 Claude Code / ZCode 插件规范准备的镜像（嵌套 `.claude-plugin/plugin.json` + `skills/<name>/`），由 pre-commit hook（`scripts/sync-plugins.mjs`）自动同步，push 时 GitHub Actions 兑底校验。**改技能只改 `skills/`**。

## 测试与评估

各技能的达尔文评估产物（测试 prompt、产出快照、判分记录）公开在 [`eval/`](./eval/)，按技能分子目录，可自行查看与复现。

## License

MIT © BaixuanZhu
