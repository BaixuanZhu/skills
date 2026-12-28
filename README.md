# BaixuanZhu Skills

[English](./README.en.md) | **中文**

面向**中文 Java / Spring 生态**的 Agent Skills 套装。覆盖编码契约、项目测试规范与本地质量门禁、主流框架与中间件（Sa-Token / MyBatis-Plus / RabbitMQ）开发、敏捷流程——让 AI 编码助手在中文 Java 项目里表现得更专业。

## 安装

支持三种安装方式，**任选其一**。均使用同一份技能内容。

### 方式一：Claude Code / ZCode 插件（推荐）

每个技能（或套件）都是独立的 plugin，**可单独安装**你需要的：

```
/plugin marketplace add BaixuanZhu/skills
/plugin install java-standard         # 按「插件名」安装，一个插件可能含多个技能
/plugin install java-test-sentry
```

> 插件名见下方「包含的插件」表格。装多个就重复 `/plugin install <插件名>`。
>
> **Codex 插件**：`codex plugin marketplace add BaixuanZhu/skills`（读取 `.agents/plugins/marketplace.json`）。
>
> **从 `java-test` 升级**：原 `java-test` 插件（`java-unit-test` + `java-integration-test` 两技能）已合并为 `java-test-sentry`，旧插件已下架。先 `/plugin uninstall java-test`，再装新的。

### 方式二：npx skills（其他 Agent 通用）

适用于 Cursor / Codex / Zed / Windsurf / Gemini CLI 等 41+ agent。会把技能文件**复制到你的项目**（可自行编辑）：

```bash
npx skills add BaixuanZhu/skills
```

> **两者区别**：Claude Code plugin 是托管只读包，更新随插件走；`npx skills` 给你的是可编辑文件副本，更灵活但需自己跟进更新。

### 方式三：OpenCode 插件（V2，支持 `agile` 套件）

`plugins/agile` 内置 OpenCode V2 入口（`opencode/index.mjs`，纯 JS、无需 `npm install` 依赖；需本机有 Python 3），提供 4 个技能注册、Bash 直写受保护文件拦截、写入后校验反馈与敏捷状态上下文注入。已在 OpenCode `v2.6.7` 实测通过。

**直接装 GitHub 远端版（推荐，不用克隆仓库）**——执行一行命令，全局生效：

```bash
opencode plugin add "github:BaixuanZhu/skills#main::path:plugins/agile"
```

如果只想装在**某个项目里**，不写全局配置，改在该项目的 `opencode.json` 里加（或在仓库根目录放 `.opencode/` 配置）：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["github:BaixuanZhu/skills#main::path:plugins/agile"]
}
```

**用本地克隆目录装（例如要改源码调试）**：把下面路径换成**你自己电脑上** `skills` 仓库里 `plugins/agile` 目录的真实绝对路径，写进 `opencode.json` 的 `"plugins"`（注意 `"plugins"` 只接受绝对路径或上面的包说明符，不是让你照抄别人的目录）：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["<你自己的仓库路径>/plugins/agile"]
}
```

配置热重载后生效（也可执行 `/reload` 或新开会话）。想确认插件确实生效，在新会话里直接说一句「用 skill 工具加载 agile-sprint」——能正常读出技能正文即说明远端/本地包已加载成功。

## 包含的插件

| 插件 | 包含技能 | 用途 | 适用场景 |
|------|----------|------|----------|
| **java-standard** | `java-contract` | 读 pom 定目标 JDK，把边界决策（八项）落成 `.claude/rules/java-contract.md`——用前主动读一次（不会自动注入），写完编译验证；附按失效模式追问的存量审查七组 | 新项目立规矩、定某个方法返回 null 还是空集合、审存量代码 |
| **java-test-sentry** | `java-test-sentry` | 项目测试规范：先管**代码形状**（可测试 / 可验证 / 可复现——依赖与时间随机走构造注入、失败要显式、不吞异常），再按「断言离开什么还能成立」分**六档**（纯单测 / 契约切片 / 替身集成 / 真实引擎专项 / 结构红线 / 静态检查），配 L1/L2/L3 节奏与四件套门禁。唯一判据是**把被测代码改坏这条断言会不会红**；覆盖率只观测、质量靠变异抓杀举证；存量冻结、增量硬拦。附抄错也无害的装配件（`lombok.config` / 项目契约模板） | 写业务代码时判断可测性、写或评审测试、判断断言该放哪一层、给项目装门禁、老项目接入、诊断「全绿但线上出问题」 |
| **sa-token-dev** | `sa-token-dev` | Sa-Token 权限认证框架开发助手 | 登录鉴权、权限角色、SSO、JWT、会话管理 |
| **mybatis-plus-dev** | `mybatis-plus-dev` | MyBatis-Plus ORM 增强框架开发助手 + 项目播种机制 | CRUD、分页查询、Mapper/Service 层、事务、逻辑删除 |
| **rabbitmq-dev** | `mq-reliability` | MQ 可靠性契约：五个入口问题定下可靠性级别、幂等策略、重试与死信、顺序保障、积压预案；避开测试全绿但线上丢消息 / 重复执行 / 积压的假绿陷阱（不含安装运维与其他 MQ API） | 接入 RabbitMQ / Spring AMQP、排查消息丢失或重复消费、设计死信与积压预案 |
| **agile** | `using-agile`<br>`agile-strategic`<br>`agile-backlog`<br>`agile-sprint` | 敏捷开发套件（4 技能合一，只管 What / Why / Boundary，代码实现与单仓工程校验委派 Trellis / Harness Plan Mode）：入口路由 → 战略层（`VISION.md` 含项目画像 / `ARCHITECTURE.md` C4 与薄硬不变量 / `ADR.md` 与只读派生 `ADR-ACTIVE.md` / 可选 `UI_GLOSSARY.md`）→ 产品待办（`backlog.json` 唯一文件、`T-/F-/C-/B-` 四类、`S`/`M`/`L` 体量、五态状态、Bug 分流闸门、风险/发布/决策独立台账）→ Sprint 规划（单仓 `.done.json`；多仓 `repos.json` + 四块自包含任务卡 + 超精简回执 + 只读 `drift` 漂移巡检 + `close` 关轮汇总）。**Sprint 状态/清单/多仓承接以 JSON manifest 为唯一真源（`.md` 为只读视图），状态枚举英文规范值（兼容中文旧值读取）；附带四个 hook（会话/每轮注入、写入后校验、PreToolUse 拦截 Bash 直写）与受控子命令 `sprint-render` / `sprint-set-status` / `backlog-patch` / `adr-active` / `drift` / `close`**（支持 Claude Code / ZCode / Codex，并内置 OpenCode V2 入口 `opencode/index.mjs`；`hooks/`、`scripts/`、`opencode/`、`package.json` 为插件级单副本资产） | 从零做项目规划、多仓迭代协同、写架构决策记录、待办与发版管理（纯代码 bug 默认直走执行工具） |

### 分层建议

- **通用底座**（几乎必装）：`java-standard` + `java-test-sentry`
- **框架与中间件增强**（按技术栈选）：`sa-token-dev` / `mybatis-plus-dev` / `rabbitmq-dev`
- **敏捷流程**（个人/小团队选装）：`agile`（入口 `using-agile` 自动路由到其余三个）

## 维护

技能内容在 `skills/<name>/` 直接编辑；`plugins/<name>/` 是为 Claude Code / ZCode / Codex 插件规范准备的镜像（`.claude-plugin/plugin.json` + `.codex-plugin/plugin.json` + `skills/<name>/`，`plugins/agile/` 另有 OpenCode V2 入口 `opencode/index.mjs` 与 `package.json`），连同两份 `marketplace.json`（`.claude-plugin/` 与 `.agents/plugins/`）由 pre-commit hook（`scripts/sync-plugins.mjs`）自动同步，push 时 GitHub Actions 兜底校验。**改技能只改 `skills/`**（例外：插件级 `hooks/`、`scripts/`、`opencode/` 与 `package.json` 直接改 `plugins/`）。

## 测试与评估

各技能的达尔文评估产物（测试 prompt、产出快照、判分记录）公开在 [`eval/`](./eval/)，按技能分子目录，可自行查看与复现。

## License

MIT © BaixuanZhu
