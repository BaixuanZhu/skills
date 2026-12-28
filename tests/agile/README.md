# agile 插件回归

仓库级测试，不随插件分发——marketplace 的 `source` 指向整个 `plugins/agile/`
目录、安装时整目录拷贝，所以测试放仓库侧。四套 shell 回归与 v7.0.0 unittest，只依赖
POSIX sh + Python（3.9+，标准库 only；`test_v7.py` 中 git 集成用例在无 git 环境自动跳过）。
改 `plugins/agile/scripts/agile.py`、`plugins/agile/hooks/hooks.json` 或
`skills/using-agile/references/turn-brief.md` 之后跑全套（解释器叫 python3 的环境前置 `PY=python3`）：

| 脚本 | 覆盖 | 条数 |
|---|---|---|
| `stage.sh` | 七阶段 + 池耗尽边界，每阶段独立 fixture，断言注入的是对应 brief 块 | 10 |
| `suite.sh` | hook-prompt 行为矩阵（规划词 / 静默 / no-agile / 去重 / 状态行有界 / 长期待办同日一次 / 活跃 Sprint 排除）+ hooks.json 命令串按宿主形态直跑（sh 与 cmd `/d /s /c` verbatim，防 `args` 形态在 ZCode 复发；坏 json 断言 `decision:block`，写坏 Sprint 状态词断言 `additionalContext`） | 30 |
| `regress.sh` | agile.py 历史真实 bug 逐条回归（两位数序号 / 数字括号忽略与字母尺码提取 / 非法 size 与废弃 points 告警 / 退出码 / 遗留 md 只提示不判错 / 键值行取最早冒号 / 已关闭 Sprint 判定与状态行渲染 / 状态三态 / 裸键值 / 命名混用排序 / 未知状态显式标注 / Sprint 头校验不依赖 backlog / 长期待办固定日期与复核边界 / Sprint 归档：archive 不进任何扫描、曾纳入只剩 planned_sprints 戳记、移动改指纹强制重算、迟到回填仍判 backfill / 旧格式 `.done.yaml` 检测） | 58 |
| `cache.sh` | 长期待办日缓存专项：首算一次后续命中、负缓存、跨日重算、mtime 指纹失效（内容不变也重算）、reviewed_at 更新、外部改写、损坏 / 版本不符降级自愈、marker `O_CREAT\|O_EXCL` 原子领取（线程 + 进程并发唯一展开）、no-agile 不留痕、SessionStart 暖缓存不领额度、PostToolUse 主动失效但不删 marker、review/stats 永远读实时文件 | 32 |

v7.0.0 回归：`python -B tests/agile/test_v7.py`（13 个用例），覆盖 `C-NNN`（`type: 改进`）、`size`（`S`/`M`/`L`）、五态 `status` 与 `detect_stage()`（仅 `待开发` 计入可排期池）、废弃字段与已完成空 `detail` 告警、`decisions.json`（五态 `outcome` / `active` vs `superseded` / `superseded_by` / `refs[]`）、`repos.json`（`schema: 2` / 跨文件校验 / 单仓降级）、`adr-active`（`--stdout` / `Superseded ≥ 50%` / 摘要漂移）、跨文件引用与文档新鲜度、回执校验与归档隔离、`hook-post-write`（`repos.json` block / `*.receipt.json` 仅 `additionalContext`）、双临时 git 仓 `close`（`--move` / `partial` / `--no-advance-sha` / 仅无 `contract_changed` 且全 `completed` 的仓推进 `last_sha`）、`drift`（增量 / 无变动 / 不可达游标 / 空路径回退 / `--base` / `--mark`）、`trend`（完成条数 + `S/M/L` 分布 + 近 3 Sprint 均值 + 反复顺延，无点数）。

v7.1.0 回归：`python -B tests/agile/test_v71_controls.py`（9 个用例，跨平台标准库），覆盖多仓 close 跨仓承接完整性（漏列/缺回执拒绝、`--move` 豁免、`partial` 正常顺延、无简表兼容）、Sprint 状态双兼容（`planned`/`closed` 与中文旧值）、`parse_sprint_items` 任务清单分节隔离、`sprint-render`（复杂符号保留、prompt 与卡正文逐字一致、禁 `- <ID>` 行首、防覆盖）、`backlog-patch`（refs 不指 superseded、detail 代码标识符与 ID 回显拦截、decisions 替代链不误伤）、`hook-pre-bash` 拦截/放行矩阵与 fail-open、hooks.json `PreToolUse` 命令串端到端。

v7.2.0 回归：`python -B tests/agile/test_v72_manifest.py`（8 个用例，跨平台标准库），覆盖 Sprint JSON manifest 真源（`sprint-render` 同源产出 manifest/MD/prompt，篡改或删除 `.md` 时**状态/任务清单/阶段判断仍只读 JSON 不受影响**，同时 `check` 会明确报视图摘要不一致而非篡改失明，prompt 与 `manifest.blocks` 逐字一致）、`sprint-set-status` 只改 JSON 不动 `.md`（含字节与 mtime 不变断言）、manifest 受 PreToolUse/PostToolUse 保护且损坏时绝不退回解析 MD 兜底、状态枚举英文规范值（`todo`/`blocked`/`deferred`/`completed`/`withdrawn` 及 risks/releases 英文枚举，中文旧值读取兼容、`backlog-patch` 落盘自动迁移英文）、归档同步移走 manifest 后退出活跃扫描，以及**两轮端到端全流程闭环**（`backlog-patch` 建账 → `sprint-render` → 漏仓 close 拒绝 → 补 `partial` 回执顺延 → `sprint-set-status` 关闭 → `backlog-patch` 同步与 `.done.processed.json` 重命名 → 归档 → 顺延项进第 2 轮完成并再次归档，全程 `check=0`、阶段与文件终态断言）。

外部审查缺陷修复回归：`python -B tests/agile/test_v72_review_fixes.py`（11 个用例，Python 3.9+ 兼容），覆盖：`close` 回执 `sprint` 字段串轮/乱写拒绝、非应承接仓代报单仓条目拒绝、未声明残留回执忽略只警告、单仓 `completed` 回执漏列拒绝且 `--move` 顺延不推 `last_sha`；跨仓执行 cwd 下写回执 PostToolUse 按回执路径反推中枢根（丢失交叉校验修复）；`backlog-patch` 仅校验本次改动的 `detail`/`refs` 字段（只改 `status` 不被历史旧账连坐，改 `refs`/`detail` 仍严拦）；多仓卡 `repo` 注册校验、篡改 `.md`/`prompt` 被 `check` 报不一致但状态不误判、重渲清理旧 unit prompt、默认生成 `<root>/sprints`、`manifest_brief` 与 `parse_multi_repo_brief` 同仓合并、同仓多卡（`unit=repo-1`/`repo-2`）与 `brief_rows` 下卡正文回执路径与 `assignments[].receipt` 严格同源且按 unit 粒度存；PreToolUse 放行备份 `cp`、`grep '->'`、归档 `mv`、`git restore --staged` 与类型注解脚本，拦截 `git checkout`/`restore` 覆盖、引号内分号 `python -c` 写入、官方子命令后接重定向/`tee` 覆盖保护文件、非敏捷 cwd（外部代码仓或子目录）写中枢保护文件（覆盖 `sprints/` 与 `agile-docs/sprints/` 布局，非敏捷目录同名文件不误伤）；`sprint-migrate` 迁移存量纯 `.md`（原 `.md` 字节不变，归属仓支持按 backlog 条目 `repos` 推断、不可映射时拒绝不落盘）并与 `sprint-set-status`、`check` 闭环。

第三轮外部审查残留修复回归：`python -B tests/agile/test_v72_round3_fixes.py`（7 个用例，Python 3.9+ 兼容），覆盖：`backlog-patch` 的 `append_detail` 只校验新增摘要行不连坐历史旧 `detail`（显式 `set.detail` 仍全量校验）；同仓部分完成部分顺延官方写法（`completed` 只列已完成 + `--move` 顺延，单卡 manifest 也写 `assignments` 保证漏传 `--move` 被拒且不顺延项推进 `last_sha`）与反例行为锁定；`.done.processed.json` 不被识别为 manifest（无幽灵 Sprint、`check`/`brief` 正常）且原地 `mv` 改名 `.done.json` 与一步归档 `mv` 均放行；PreToolUse 改用标准库 `ast` 判定 Python 脚本与 `python -c` 写入/删除/移动目标（支持跨行 `Path` 与变量引用、拦截 `os.remove`/`shutil.move` 与中枢内 `git checkout/restore .`，不误伤只读脚本、写普通文件提及 `backlog.json` 的脚本与中枢外业务仓 `git checkout -- .`）；同仓多 unit 各回执均被 `close` 读取；任务卡正文与 SKILL 文案带官方回执口径提示。

OpenCode V2 插件回归：`python -B tests/agile/test_opencode_plugin.py`。默认跑确定性适配层单测（需 `node` 在 PATH 上）：直接 import `plugins/agile/opencode/index.mjs`，用 mock `ctx` 捕获 `execute.before` / `execute.after` / `session context` / `skill.transform` 回调，验证 `shell`/`path` 参数翻译、Bash 直写 `backlog.json`/`decisions.json`/Sprint `.json` 与 `.md` 拦截与官方命令/只读命令放行、写后校验追加进 `event.result.content`、`context` 注入 `<agile-runtime>` 与脚本绝对路径、4 个 `SKILL.md` 注册（含 `description: |` 块标量解析）。真机端到端部分默认跳过，设 `AGILE_TEST_OPENCODE_LIVE=1`（必要时用 `OPENCODE_EXE` 指定二进制路径）后在本机隔离 XDG 目录跑 `opencode run --standalone`：验证 Bash 重定向篡改 `backlog.json` 被拦截且文件不变、`write` 写坏 backlog 收到 `[agile]` 校验反馈、模型加载 `agile-sprint` 并答出脚本绝对路径与 `sprint-render`。

解释器矩阵：`python -B tests/agile/test_launchers.py`，Linux 上隔离 PATH，只放指定的 python/python3 启动器，直接执行 hooks.json 命令串；验证单名称、双名称、都缺失、启动失败回退、业务校验不重复运行。Windows 本地跳过此矩阵，cmd 宿主兼容由 suite.sh 覆盖。hooks.json 命令串解释器回退顺序为 `python → py -3 → python3`（兼容 Windows 商店占位 stub 返回 9009 后继续回退），`run-python.sh` 对每个候选先跑 `-c pass` 预检避免 exec 命中 stub。

GitHub Actions 的 agile-regression 在 Ubuntu 24.04 / Python 3.9、3.12 运行上述全部回归，设置 `PYTHONIOENCODING=utf-8`、`PYTHONDONTWRITEBYTECODE=1` 与 `AGILE_REQUIRE_SYMLINK=1`。工作流监听 main、`ci/agile-*` 测试分支与相关 PR。

- 阶段判定顺序、判据与 brief 块的对应关系真源在
  `skills/using-agile/references/turn-brief.md` 的阶段表；增删阶段要同步改
  `agile.py` 与本目录（表自己也会这么提醒你）。
- `ab/` 是注入文案 AB 实测的 fixture 生成器；结论与方法论见 `ab-notes.md`，
  **改 brief 文案后按它复验**——注入的作用域严格等于写下的那句话。
- cmd 宿主形态用例走 node 按宿主同款 spawn 复刻（命令串过环境变量，避开
  MSYS 对内层引号的转义）；无 node 或非 Windows 自动跳过。
