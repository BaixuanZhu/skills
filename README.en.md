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

| Plugin | Bundled skills | Purpose | Use when |
|------|----------------|---------|----------|
| **java-standard** | `java-contract` | Reads the pom to pin the target JDK, records boundary decisions (eight items) into `.claude/rules/java-contract.md` — read it before coding (it is not auto-injected), compile right after writing; plus a seven-group review checklist for legacy code | Setting ground rules for a new project; deciding null vs empty collection; reviewing legacy code |
| **java-test-sentry** | `java-test-sentry` | Project testing standards: code shape first (**testable / verifiable / reproducible** — dependencies and time/random injected, failures explicit, no swallowed exceptions), then six tiers keyed on *what the assertion depends on* (pure unit / contract slice / double-backed integration / real-engine special / structural red lines / static checks), plus L1/L2/L3 cadence and the four-gate set. The single quality test: **break the code under test — which assertion turns red?** Coverage is observed only; quality is proven by mutation kills. Legacy code is frozen, new code is blocked. Ships copy-ready assets that are harmless if misapplied (`lombok.config` / project contract template) | Judging testability while writing business code, writing or reviewing tests, deciding which tier an assertion belongs to, installing gates, onboarding legacy projects, diagnosing "all green but broken in production" |
| **sa-token-dev** | `sa-token-dev` | Sa-Token auth framework dev assistant | Login/auth, roles & permissions, SSO, JWT, session management |
| **mybatis-plus-dev** | `mybatis-plus-dev` | MyBatis-Plus ORM enhancement dev assistant + project seeding | CRUD, pagination, Mapper/Service layers, transactions, logical delete |
| **rabbitmq-dev** | `mq-reliability` | MQ reliability contract: five intake questions lock down delivery guarantees, idempotency, retries & DLQ, ordering, and backlog plans — catching "all green in tests, lost/duplicate/backed-up in prod" traps (excludes broker ops and other MQ APIs) | Adding RabbitMQ / Spring AMQP, fixing lost or duplicate deliveries, designing DLQ and backlog plans |
| **agile** | `using-agile`<br>`agile-strategic`<br>`agile-backlog`<br>`agile-sprint` | Agile suite (4-in-1; owns **What / Why / Boundary** only, delegating implementation and repo-local checks to Trellis / Harness Plan Mode): entry routing → strategy (`VISION.md` incl. project profile / `ARCHITECTURE.md` C4 + thin hard invariants / `ADR.md` + read-only derived `ADR-ACTIVE.md` / optional `UI_GLOSSARY.md`) → product backlog (single `backlog.json`, `T-/F-/C-/B-` types, `S`/`M`/`L` sizes, five statuses, Bug triage gate, separate risk/release/decision ledgers) → sprint planning (`.done.json` for single-repo; `repos.json` + 4-block self-contained task cards + slim receipts + read-only `drift` + `close` rollup for multi-repo). **Sprint status / item list / multi-repo assignments come from a single JSON manifest source of truth (the `.md` file is a read-only view), with English canonical status enums (legacy Chinese values read-compatible); ships four hooks** (session/turn context injection, post-write validation, PreToolUse blocking of Bash bypass writes) **and controlled subcommands `sprint-render` / `sprint-set-status` / `backlog-patch` / `adr-active` / `drift` / `close`** (supports Claude Code / ZCode / Codex, plus a built-in OpenCode V2 entry at `opencode/index.mjs`; `hooks/`, `scripts/`, `opencode/`, and `package.json` are plugin-level single-copy assets) | Greenfield planning, multi-repo iteration coordination, ADRs, backlog & release tracking (pure code bugs go straight to execution tools) |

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
