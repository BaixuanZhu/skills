# BaixuanZhu Skills

**English** | [中文](./README.md)

An Agent Skills suite for the **Chinese Java / Spring ecosystem**. Covers coding contracts, project testing standards with local quality gates, mainstream framework and middleware development (Sa-Token / MyBatis-Plus / RabbitMQ), and agile workflows — making AI coding assistants sharper on Chinese-team Java projects.

> **Note:** Skill content is written in **Chinese** (rules, references, examples). The skill descriptions that trigger an agent are also Chinese. If you work on Chinese Java codebases, this is intentional; if your stack is English-only, be aware the skills will inject Chinese context.

## Installation

Three install paths are supported — **pick one**. All ship the same skill content.

### Option A: Claude Code / ZCode Plugin (recommended)

Each skill (or suite) is a standalone plugin you install individually:

```
/plugin marketplace add BaixuanZhu/skills
/plugin install java-standard         # install by PLUGIN name; one plugin may bundle several skills
/plugin install java-test-sentry
```

> Plugin names are in the table below. Repeat `/plugin install <plugin-name>` for each.
>
> **Codex plugin**: `codex plugin marketplace add BaixuanZhu/skills` (reads `.agents/plugins/marketplace.json`).
>
> **Upgrading from `java-test`**: the former `java-test` plugin (`java-unit-test` + `java-integration-test`) is now merged into `java-test-sentry`; the old plugin is retired. Run `/plugin uninstall java-test` first, then install the new one.

### Option B: npx skills (agent-agnostic)

For Cursor / Codex / Zed / Windsurf / Gemini CLI and 41+ other agents. Copies editable skill files into your project:

```bash
npx skills add BaixuanZhu/skills
```

> **Difference:** the Claude Code plugin is a managed, read-only package that updates with the plugin; `npx skills` gives you editable file copies — more flexible, but you track updates yourself.

### Option C: OpenCode V2 Plugin (for the `agile` suite)

`plugins/agile` ships a native OpenCode V2 entry (`opencode/index.mjs`, dependency-free JS; requires Python 3 on PATH or `py -3` on Windows). It registers the 4 skills, blocks shell bypass writes to protected files, appends post-write validation feedback to tool results, and injects agile state context. Verified on OpenCode `v2.6.7`.

**Install directly from GitHub (recommended — no local clone needed)**, globally in one command:

```bash
opencode plugin add "github:BaixuanZhu/skills#main::path:plugins/agile"
```

Or for a **single project only**, put this in that project's `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["github:BaixuanZhu/skills#main::path:plugins/agile"]
}
```

**Install from your own local clone (e.g., for development)**: replace `<your-clone-path>` below with the real absolute path to `plugins/agile` on YOUR machine, in `opencode.json` `"plugins"`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["<your-clone-path>/plugins/agile"]
}
```

Changes apply live (or run `/reload` / start a new session). Existing Claude Code / Codex installs are unaffected.

## Included plugins

| Plugin | Bundled skills | Summary |
|--------|----------------|---------|
| [java-standard](./plugins/java-standard/) | `java-contract` | Reads pom to pin JDK; generates Java coding contracts (8 boundary decisions) plus legacy review checklist |
| [java-test-sentry](./plugins/java-test-sentry/) | `java-test-sentry` | Java testing standards & gates: code shape, 6-tier test layers, mutation testing to prove assertions catch bugs |
| [sa-token-dev](./plugins/sa-token-dev/) | `sa-token-dev` | Sa-Token auth: login, role/permission checks, SSO, JWT & session management |
| [mybatis-plus-dev](./plugins/mybatis-plus-dev/) | `mybatis-plus-dev` | MyBatis-Plus dev helper & seeding: CRUD, pagination, transactions & logical delete |
| [rabbitmq-dev](./plugins/rabbitmq-dev/) | `mq-reliability` | RabbitMQ reliability contracts: idempotency, retries/DLQ, ordering & backlog plans (no broker ops) |
| [agile](./plugins/agile/) | `using-agile`, `agile-strategic`, `agile-backlog`, `agile-sprint` | Agile loop: vision/architecture/ADR → backlog → sprints & multi-repo coordination (JSON-manifest backed; Claude Code / ZCode / Codex / OpenCode) |

### Recommended layering

- **Base** (near-essential): `java-standard` + `java-test-sentry`
- **Framework & middleware boost** (match your stack): `sa-token-dev` / `mybatis-plus-dev` / `rabbitmq-dev`
- **Agile flow** (solo / small teams): `agile` (the `using-agile` entry routes to the other three)

## Maintenance

Skill content is edited directly in `skills/<name>/`. The `plugins/<name>/` directory is a mirror for the Claude Code / ZCode / Codex plugin specs (`.claude-plugin/plugin.json` + `.codex-plugin/plugin.json` + `skills/<name>/`; `plugins/agile/` also carries the OpenCode V2 entry `opencode/index.mjs` and `package.json`), kept in sync with both `marketplace.json` files (`.claude-plugin/` and `.agents/plugins/`) automatically by a pre-commit hook (`scripts/sync-plugins.mjs`), with a GitHub Actions check on push. **To change a skill, edit only `skills/`** (exception: plugin-level `hooks/`, `scripts/`, `opencode/`, and `package.json` live only under `plugins/`).

## Testing & evaluation

Darwin-style evaluation artifacts (test prompts, output snapshots, scoring records) for each skill are public under [`eval/`](./eval/), organized by skill — feel free to inspect and reproduce.

## License

MIT © BaixuanZhu
