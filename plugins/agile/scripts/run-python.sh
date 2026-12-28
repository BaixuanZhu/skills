#!/bin/sh
# hook 的解释器入口（供直接调用 run-python.sh 的 wrapper 使用）。
#
# 依次探测 python / python3 / py，找到就 exec（exec 保证 exit code 原样传出）。
# 每个候选先跑一次 `-c pass` 预检：Windows 应用商店占位 stub 能被 command -v
# 找到，但一执行就返回 9009，直接 exec 会让整个脚本以 9009 退出，后面的
# python3 / py 永远轮不到。
#
# fail-open：一个都没有时安静退出 0。门禁装不上，不能让用户的每次编辑都报错。

here=$(dirname "$0")

for py in python python3 py; do
  if command -v "$py" >/dev/null 2>&1; then
    if "$py" -c "pass" >/dev/null 2>&1; then
      exec "$py" "$here/agile.py" "$@"
    fi
  fi
done

exit 0
