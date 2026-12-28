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

| 插件 | 包含技能 | 一句话说明 |
|------|----------|------------|
| [java-standard](./plugins/java-standard/) | `java-contract` | 读 pom 定 JDK，生成 Java 编码契约（八项边界决策）与存量代码审查清单 |
| [java-test-sentry](./plugins/java-test-sentry/) | `java-test-sentry` | Java 测试规范与门禁：代码形状、六档测试分层，靠变异测试验证断言真能抓 bug |
| [sa-token-dev](./plugins/sa-token-dev/) | `sa-token-dev` | Sa-Token 权限认证：登录鉴权、角色权限、SSO、JWT 与会话管理 |
| [mybatis-plus-dev](./plugins/mybatis-plus-dev/) | `mybatis-plus-dev` | MyBatis-Plus 开发助手与项目初始化：CRUD、分页、事务与逻辑删除 |
| [rabbitmq-dev](./plugins/rabbitmq-dev/) | `mq-reliability` | RabbitMQ 可靠性契约：幂等、重试死信、顺序与积压预案，防丢消息/重复消费（不含运维） |
| [agile](./plugins/agile/) | `using-agile`、`agile-strategic`、`agile-backlog`、`agile-sprint` | 敏捷规划闭环：愿景/架构/ADR → Backlog → Sprint 与多仓协同（JSON manifest 驱动；支持 Claude Code / ZCode / Codex / OpenCode） |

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
