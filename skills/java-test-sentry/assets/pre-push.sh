#!/usr/bin/env bash
# 复制到 .githooks/pre-push，然后执行一次：
#   chmod +x .githooks/pre-push
#   git config core.hooksPath .githooks
#
# 本文件必须是 LF 换行。CRLF 会让 bash 报错，报错内容含 $'\r' 字样，
# 钩子静默失效且不提示——Windows 协作时把 *.sh 与 .githooks/* 声明为 eol=lf。
#
# L3 = 重复 L2。这里固定用 mvn，不探测 mvnd：
# 全量测试由 fork 出去的 JVM 执行，daemon 省不到这部分，反而多背进程间通信开销。
# （若项目实测 mvnd 更快，改成 mvnd 并把实测数字写进项目 AGENTS.md，
#   否则后续维护者会认为是遗漏。）
set -euo pipefail

CURRENT_BRANCH=$(git symbolic-ref --short HEAD 2>/dev/null || echo "")

# 例行放行阀：允许草稿分支跳过门禁，避免养成使用 --no-verify 的习惯。
# 这不属于绕过——绕过指修改门禁且不修代码，并不留痕迹。
if [[ "$CURRENT_BRANCH" == wip/* || "$CURRENT_BRANCH" == temp/* ]]; then
  echo "[Pre-Push] 临时分支 (${CURRENT_BRANCH})，跳过本地门禁检查。"
  exit 0
fi

echo "[Pre-Push] 执行 L2 门禁 (Spotless + 单测 + ArchUnit + SpotBugs)…"

# 退出码必须原样传出，不要接管道。
if ! mvn -T 1C -q verify; then
  echo "[Pre-Push] 门禁未通过，拒绝推送。"
  echo "  修复路径：先看 target/surefire-reports/*.txt 与 spotbugs 报告，改代码，不改门禁阈值。"
  echo "  确因截止期限需要放行：改用 wip/ 或 temp/ 前缀分支。"
  exit 1
fi

echo "[Pre-Push] 门禁全部通过，继续推送。"
