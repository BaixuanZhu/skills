#!/usr/bin/env python3
"""agile 套件的机械部分：Backlog/仓库/回执校验、统计、ADR 视图、漂移检测、关轮聚合与 hook 入口。

为什么存在：条目统计、引用对账、跨仓游标与回执聚合不该交给模型每次现场写脚本兑现。

设计取舍
--------
* **backlog.json 只装产品待办池（待开发等五态）。** 风险 / 发布 / 决策 / 仓库是四个可选小文件
  （risks.json / releases.json / decisions.json / repos.json），各管一个聚合、
  缺省 = 能力未启用——不并进 backlog.json，避免一个上帝文件。
* **标准库 only，零正则。** 结构化数据用 json 模块，行级判断用 startswith / split。
* **hook stdout 只说 JSON。** CC 与 ZCode 都从 stdout 解析 hook 结果，但 ZCode 对
  不以 `{` 开头的输出**静默忽略**（= 永不注入），所以 hook 入口的 stdout 不许混任何
  日志或纯文本；要注入就走 `hookSpecificOutput.additionalContext`，要阻断就走顶层
  `decision: "block"` + `reason`（两家的交集形态）。
* **fail-open，且有意退出码只有 0。** 脚本随插件分发到别人机器上，任何未预期异常
  都变成沉默退出 0。hook 有意非零退出会破坏 hooks.json 里 `python || python3`
  的兜底语义（`||` 只该在解释器缺失时轮到第二个），所以问题清单走 stdout JSON。
* **长期待办按日缓存，缓存与提醒额度互不失效。** 年龄快照（汇总行 + 至多 3 条
  提醒明细）按「自然日 + backlog/Sprint 文件指纹（mtime_ns / size）」落在临时
  目录：同日同文件不再重算，PostToolUse 写盘后主动删，外部改动靠指纹兜底；
  mtime 只判缓存新鲜度，绝不参与年龄计算（年龄唯一来源是 created_at）。缓存
  失效不删当日提醒 marker——文件怎么变，同日最多展开一次。review/stats/check
  永远读实时文件，不走这份缓存。
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import date
from pathlib import Path

# ── 约定 ────────────────────────────────────────────────────────────────────
DOCS_DIR = "agile-docs"
BACKLOG_JSON = "backlog.json"
BACKLOG_MD = "PRODUCT-BACKLOG.md"
ADR_MD = "ADR.md"
ADR_ACTIVE_MD = "ADR-ACTIVE.md"
ADR_DIGEST_PREFIX = "源 ADR.md 摘要"
BASELINE_DATE_KEY = "基线日期"
FRESHNESS_DOCS = ("VISION.md", "ARCHITECTURE.md")
STRATEGY_CONFLICT = "STRATEGY_CONFLICT.md"
SPRINT_DIRS = ("sprints", f"{DOCS_DIR}/sprints")

# 每轮提示文本的真源：脚本只判断阶段，文案在 markdown 里。
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
BRIEF_REL = "skills/using-agile/references/turn-brief.md"

TYPES = ("技术", "功能", "改进", "缺陷")
PRIORITIES = ("Must", "Should", "Could", "Won't")
# 状态枚举：统一英文规范值（写入只写英文），中文旧值仅在读取层做别名归一。
# 与回执 result（completed/partial/blocked）、决策 status（active/superseded）保持同一英文风格。
TODO_STATUS = "todo"
BLOCKED_STATUS = "blocked"
DEFERRED_STATUS = "deferred"
COMPLETED_STATUS = "completed"
WITHDRAWN = "withdrawn"
STATUSES = (TODO_STATUS, BLOCKED_STATUS, DEFERRED_STATUS, COMPLETED_STATUS, WITHDRAWN)
ACTIVE_ITEM_STATUSES = (TODO_STATUS, BLOCKED_STATUS, DEFERRED_STATUS)
BACKLOG_STATUS_ALIASES = {
    "待开发": TODO_STATUS,
    "阻塞中": BLOCKED_STATUS,
    "已后置": DEFERRED_STATUS,
    "已完成": COMPLETED_STATUS,
    "已撤回": WITHDRAWN,
}
STATUS_LABELS = {
    TODO_STATUS: "待开发",
    BLOCKED_STATUS: "阻塞中",
    DEFERRED_STATUS: "已后置",
    COMPLETED_STATUS: "已完成",
    WITHDRAWN: "已撤回",
}
SIZES = ("S", "M", "L")
# Sprint 文件头只认这两个键、状态只认这两个词（见 using-agile/sprint-schema.yaml）。
SPRINT_META_KEYS = ("状态", "周期")
SPRINT_STATUSES = ("规划完成", "已关闭")
SPRINT_STATUS_EN = ("planned", "closed")
SPRINT_STATUS_HELP = "planned/closed（兼容旧值 规划完成/已关闭）"
SPRINT_CLOSED = "已关闭"
SPRINT_MANIFEST_SCHEMA = 1
SPRINT_STATUS_UNKNOWN = "状态未识别"
SPRINT_LABELS = {"closed": SPRINT_CLOSED, "planned": SPRINT_STATUSES[0], "unknown": SPRINT_STATUS_UNKNOWN}
ID_PREFIXES = ("T-", "F-", "C-", "B-")
QUOTES = "\"'“”‘’"
SIZE_BRACKETS = (("(", ")"), ("（", "）"))
FEEDBACK_TYPES = ("reason", "issue", "decision")
REVIEW_AGE_DAYS = 30
DATE_FIELDS = ("created_at", "last_reviewed_at")
# 年龄快照缓存的结构版本：快照字段语义变化时递增，旧缓存整体作废重算。
AGE_CACHE_VERSION = 2

# 执行层四个可选小文件：各管一个聚合，缺省 = 该能力未启用。
RISKS_JSON = "risks.json"
RELEASES_JSON = "releases.json"
DECISIONS_JSON = "decisions.json"
REPOS_JSON = "repos.json"
SIDE_FILES = (RISKS_JSON, RELEASES_JSON, DECISIONS_JSON, REPOS_JSON)
RISK_STATUSES = ("active", "occurred", "resolved", "accepted")
RISK_HIT = "occurred"
RISK_STATUS_ALIASES = {
    "活跃": "active",
    "已发生": "occurred",
    "已解除": "resolved",
    "已接受": "accepted",
}
RELEASE_STATUSES = ("planned", "released", "cancelled")
RELEASE_PUBLISHED = "released"
RELEASE_STATUS_ALIASES = {
    "规划中": "planned",
    "已发布": "released",
    "已取消": "cancelled",
}
RELEASE_CHECKS = ("rollback", "migration", "notice")
DECISION_OUTCOMES = ("做", "不做", "后置", "暂停", "替代")
DECISION_STATUSES = ("active", "superseded")

# 回填与回执约定
DONE_SUFFIX = ".done.json"
DONE_PROCESSED_SUFFIX = ".done.processed.json"
LEGACY_DONE_SUFFIXES = (".done.yaml", ".done.processed.yaml")
RECEIPT_SUFFIX = ".receipt.json"
RECEIPT_RESULTS = ("completed", "partial", "blocked")
RECEIPT_REQUIRED = ("sprint", "repo", "items", "result", "summary", "changed_files")
RECEIPT_OPTIONAL = ("checks", "contract_changed", "feedback")
RECEIPT_ALLOWED = set(RECEIPT_REQUIRED + RECEIPT_OPTIONAL)


# ── 输入输出（Windows 控制台默认 GBK，显式切 utf-8） ────────────────────────
def _init_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass


def read_stdin_json() -> dict:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    except Exception:
        return {}
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def emit_context(event: str, text: str) -> None:
    """回注上下文（exit 0，模型看得到但不算错误）。"""
    payload = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def emit_block(reason: str) -> None:
    """阻断信号（exit 0）：CC 与 ZCode 都解析顶层 decision:block，reason 递给模型。"""
    payload = {"decision": "block", "reason": reason}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def atomic_write_text(path: Path, content: str) -> None:
    """同目录临时文件 + fsync + os.replace，避免半写入损坏机器可读文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".agile-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            try:
                os.fsync(stream.fileno())
            except OSError:
                pass
        os.replace(tmp_name, str(path))
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


# ── 数据层 ──────────────────────────────────────────────────────────────────
def _normalize_field(obj: dict, aliases: dict[str, str]) -> None:
    val = obj.get("status")
    if isinstance(val, str) and val in aliases:
        obj["status"] = aliases[val]


def normalize_backlog_statuses(data: dict) -> None:
    """把 backlog 条目里的中文旧状态别名原地归一为英文规范值（不改未知值，交给 validate 报错）。"""
    for phase in data.get("phases") or []:
        if not isinstance(phase, dict):
            continue
        for item in phase.get("items") or []:
            if isinstance(item, dict):
                _normalize_field(item, BACKLOG_STATUS_ALIASES)


def _normalize_loaded_statuses(path: Path, data: dict) -> None:
    """load_json 读取即归一：内存里始终是英文规范状态；磁盘原文件不被悄悄改写。"""
    if path.name == BACKLOG_JSON:
        normalize_backlog_statuses(data)
    elif path.name == RISKS_JSON:
        for row in data.get("risks") or []:
            if isinstance(row, dict):
                _normalize_field(row, RISK_STATUS_ALIASES)
    elif path.name == RELEASES_JSON:
        for row in data.get("releases") or []:
            if isinstance(row, dict):
                _normalize_field(row, RELEASE_STATUS_ALIASES)


def status_label(status: object) -> str:
    """人读提示文案里的中文状态标签；内部判断仍用英文常量。"""
    return STATUS_LABELS.get(status, str(status or "未标"))


def load_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    _normalize_loaded_statuses(path, data)
    return data


def iter_items(data: dict):
    for phase in data.get("phases") or []:
        if not isinstance(phase, dict):
            continue
        for item in phase.get("items") or []:
            if isinstance(item, dict):
                _normalize_field(item, BACKLOG_STATUS_ALIASES)
                yield phase, item


def is_item_id(value) -> bool:
    if not isinstance(value, str) or not value.startswith(ID_PREFIXES):
        return False
    tail = value[2:]
    return 3 <= len(tail) <= 4 and tail.isdigit()


def is_seq_id(value, prefix: str) -> bool:
    """R-/D-/ADR- 这类带前缀序号 ID 的通用判定，与 is_item_id 同口径。"""
    if not isinstance(value, str) or not value.startswith(prefix):
        return False
    tail = value[len(prefix):]
    return 3 <= len(tail) <= 4 and tail.isdigit()


def is_ref_id(value) -> bool:
    """可跨文件对账的引用 ID：条目（T-/F-/C-/B-）、ADR（ADR-）、决策（D-）。"""
    return is_item_id(value) or is_seq_id(value, "ADR-") or is_seq_id(value, "D-")


def is_repo_id(value) -> bool:
    """仓库 ID：非空 ASCII 字母/数字/`-`/`_`。"""
    return (
        isinstance(value, str)
        and bool(value)
        and all(ch.isascii() and (ch.isalnum() or ch in "-_") for ch in value)
    )


def is_int(value) -> bool:
    """布尔是 int 的子类：`true` 会被 isinstance(..., int) 当成 1 混过整数校验。"""
    return isinstance(value, int) and not isinstance(value, bool)


def parse_iso_date(value) -> date | None:
    """只接受跨 Python 版本行为一致的 YYYY-MM-DD，其它值交给校验层报出。"""
    if not isinstance(value, str) or len(value) != 10:
        return None
    if value[4] != "-" or value[7] != "-":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate(data: dict, today: date | None = None) -> tuple[list[str], list[str]]:
    """返回 (errors, warnings)。缺失日期兼容存量，写错的日期仍是结构错误。"""
    today = today or date.today()
    errors: list[str] = []
    warnings: list[str] = []

    normalize_backlog_statuses(data)
    if not isinstance(data.get("phases"), list):
        return ['缺少 phases 数组——顶层必须是 {"schema": 2, "phases": [{...}]}'], []

    seen: dict[str, str] = {}
    for index, phase in enumerate(data["phases"], start=1):
        if not isinstance(phase, dict):
            errors.append(f"phases[{index}] 不是对象")
            continue
        if not is_int(phase.get("id")):
            errors.append(f"phases[{index}] 缺少整数 id")
        if not phase.get("title"):
            errors.append(f"phases[{index}] 缺少 title")
        if not isinstance(phase.get("items"), list):
            errors.append(f"phases[{index}] 缺少 items 数组")
            continue
        phase_id = phase.get("id") if is_int(phase.get("id")) else index
        for item in phase["items"]:
            if not isinstance(item, dict):
                errors.append(f"阶段 {phase_id} 有非对象条目")
                continue
            ident = item.get("id")
            if not is_item_id(ident):
                errors.append(f"阶段 {phase_id} 条目 id「{ident}」不合规（T-/F-/C-/B- + 3~4 位数字）")
                continue
            if ident in seen:
                errors.append(f"{ident} 重复出现（阶段 {seen[ident]} 与阶段 {phase_id}）")
            seen[ident] = str(phase_id)

            for field in ("title", "type", "priority", "status"):
                if not item.get(field):
                    errors.append(f"{ident} 缺少必填字段 {field}")
            size = item.get("size")
            if size not in SIZES:
                errors.append(f"{ident} 的 size 必须是 {'/'.join(SIZES)}，当前是 {size!r}")
            if "points" in item:
                warnings.append(f"{ident} 含已废弃字段 points（请改用 size: S/M/L）")
            if "repo" in item:
                warnings.append(f"{ident} 含已废弃字段 repo（请改用 repos 数组）")
            if not isinstance(item.get("confirmed"), bool):
                errors.append(f"{ident} 的 confirmed 必须是 true/false，当前是 {item.get('confirmed')!r}")

            repos = item.get("repos")
            if repos is not None:
                if not isinstance(repos, list):
                    errors.append(f"{ident} 的 repos 必须是字符串数组")
                else:
                    seen_repos: set[str] = set()
                    for entry in repos:
                        if not isinstance(entry, str) or not entry.strip():
                            errors.append(f"{ident} 的 repos 含非法仓库 ID：{entry!r}")
                        elif entry in seen_repos:
                            errors.append(f"{ident} 的 repos 含重复仓库 ID：{entry}")
                        else:
                            seen_repos.add(entry)

            refs = item.get("refs")
            if refs is not None:
                if isinstance(refs, str):
                    warnings.append(f"{ident} 的 refs 应为字符串数组，当前是字符串 {refs!r}")
                elif not isinstance(refs, list):
                    errors.append(f"{ident} 的 refs 必须是字符串数组")
                else:
                    for entry in refs:
                        if not isinstance(entry, str):
                            errors.append(f"{ident} 的 refs 含非字符串元素 {entry!r}")
                        elif not is_ref_id(entry):
                            errors.append(
                                f"{ident} 的 refs 含非法引用 ID {entry!r}（预期 T-/F-/C-/B-/ADR-/D- + 3~4 位数字）"
                            )

            parsed_dates: dict[str, date] = {}
            for field in DATE_FIELDS:
                raw_date = item.get(field)
                if raw_date is None:
                    continue
                parsed = parse_iso_date(raw_date)
                if parsed is None:
                    errors.append(f"{ident} 的 {field} 必须是 YYYY-MM-DD，当前是 {raw_date!r}")
                    continue
                parsed_dates[field] = parsed
                if parsed > today:
                    errors.append(f"{ident} 的 {field} 不能晚于今天（{today.isoformat()}）")
            created = parsed_dates.get("created_at")
            reviewed = parsed_dates.get("last_reviewed_at")
            if created and reviewed and reviewed < created:
                errors.append(f"{ident} 的 last_reviewed_at 不能早于 created_at")

            if item.get("type") and item["type"] not in TYPES:
                warnings.append(f"{ident} 类型「{item['type']}」不在 {'/'.join(TYPES)}")
            if item.get("priority") and item["priority"] not in PRIORITIES:
                warnings.append(f"{ident} 优先级「{item['priority']}」不在 {'/'.join(PRIORITIES)}")
            if item.get("status") and item["status"] not in STATUSES:
                warnings.append(f"{ident} 状态「{item['status']}」不在 {'/'.join(STATUSES)}")

            detail = item.get("detail")
            if detail is not None:
                if not isinstance(detail, list) or any(not isinstance(entry, str) for entry in detail):
                    errors.append(f"{ident} 的 detail 必须是字符串数组")
            if item.get("status") == COMPLETED_STATUS and not detail:
                warnings.append(f"{ident} 已完成条目 detail 为空（建议保留至少一行终版摘要或交接入口）")

    return errors, warnings


# ── 执行层小文件（risks / releases / decisions / repos）校验 ──────────────────
def validate_risks(data: dict, today: date) -> tuple[list[str], list[str]]:
    """risks.json 结构校验。"""
    errors: list[str] = []
    warnings: list[str] = []
    risks = data.get("risks")
    if isinstance(risks, list):
        for row in risks:
            if isinstance(row, dict):
                _normalize_field(row, RISK_STATUS_ALIASES)
    if not isinstance(risks, list):
        return ['缺少 risks 数组——顶层必须是 {"schema": 2, "risks": [{...}]}'], []
    seen: set[str] = set()
    for index, risk in enumerate(risks, start=1):
        if not isinstance(risk, dict):
            errors.append(f"risks[{index}] 不是对象")
            continue
        ident = risk.get("id")
        if not is_seq_id(ident, "R-"):
            errors.append(f"risks[{index}] 的 id「{ident}」不合规（R- + 3~4 位数字）")
            continue
        if ident in seen:
            errors.append(f"{ident} 重复出现")
        seen.add(ident)
        for field in ("title", "status", "impact", "created_at"):
            if not risk.get(field):
                errors.append(f"{ident} 缺少必填字段 {field}")
        status = risk.get("status")
        if status and status not in RISK_STATUSES:
            errors.append(f"{ident} 状态「{status}」不在 {'/'.join(RISK_STATUSES)}")
        raw = risk.get("created_at")
        if raw is not None:
            parsed = parse_iso_date(raw)
            if parsed is None:
                errors.append(f"{ident} 的 created_at 必须是 YYYY-MM-DD，当前是 {raw!r}")
            elif parsed > today:
                errors.append(f"{ident} 的 created_at 不能晚于今天（{today.isoformat()}）")
        if status == RISK_HIT and not risk.get("hit_ref"):
            warnings.append(f"{ident} 已发生但还没填 hit_ref（转出的条目 ID）")
        hit = risk.get("hit_ref")
        if hit is not None and not is_item_id(hit):
            errors.append(f"{ident} 的 hit_ref「{hit}」不是条目 ID（T-/F-/C-/B-）")
    return errors, warnings


def validate_releases(data: dict, today: date) -> tuple[list[str], list[str]]:
    """releases.json 结构校验。"""
    errors: list[str] = []
    warnings: list[str] = []
    releases = data.get("releases")
    if isinstance(releases, list):
        for row in releases:
            if isinstance(row, dict):
                _normalize_field(row, RELEASE_STATUS_ALIASES)
    if not isinstance(releases, list):
        return ['缺少 releases 数组——顶层必须是 {"schema": 2, "releases": [{...}]}'], []
    seen: set[str] = set()
    for index, rel in enumerate(releases, start=1):
        if not isinstance(rel, dict):
            errors.append(f"releases[{index}] 不是对象")
            continue
        ident = rel.get("id")
        if not isinstance(ident, str) or not ident.strip():
            errors.append(f"releases[{index}] 缺少 id（版本号即 ID）")
            continue
        if ident in seen:
            errors.append(f"release {ident} 重复出现")
        seen.add(ident)
        if not rel.get("title"):
            errors.append(f"release {ident} 缺少 title")
        status = rel.get("status")
        if status and status not in RELEASE_STATUSES:
            errors.append(f"release {ident} 状态「{status}」不在 {'/'.join(RELEASE_STATUSES)}")
        items = rel.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"release {ident} 的 items 必须是非空数组（条目 ID）")
        else:
            for entry in items:
                if not is_item_id(entry):
                    errors.append(f"release {ident} 的 items 含非法 ID「{entry}」（T-/F-/C-/B-）")
        checks = rel.get("checks")
        if not isinstance(checks, dict):
            errors.append(f"release {ident} 缺少 checks（固定三键布尔 {'/'.join(RELEASE_CHECKS)}）")
        else:
            for key in RELEASE_CHECKS:
                if not isinstance(checks.get(key), bool):
                    errors.append(f"release {ident} 的 checks.{key} 必须是 true/false")
            extra = [key for key in checks if key not in RELEASE_CHECKS]
            if extra:
                warnings.append(f"release {ident} 的 checks 有多余键 {extra}（只认 {'/'.join(RELEASE_CHECKS)}）")
        raw = rel.get("released_at")
        if raw is not None:
            parsed = parse_iso_date(raw)
            if parsed is None:
                errors.append(f"release {ident} 的 released_at 必须是 YYYY-MM-DD，当前是 {raw!r}")
            elif parsed > today and status == RELEASE_PUBLISHED:
                errors.append(f"release {ident} 已发布，released_at 不能晚于今天（{today.isoformat()}）")
        if status == RELEASE_PUBLISHED:
            if raw is None:
                warnings.append(f"release {ident} 已发布但没有 released_at")
            if isinstance(checks, dict) and any(checks.get(key) is not True for key in RELEASE_CHECKS):
                warnings.append(f"release {ident} 已发布但 checks 有未确认项（提示不阻断）")
    return errors, warnings


def validate_decisions(data: dict, today: date) -> tuple[list[str], list[str]]:
    """decisions.json 结构校验。"""
    errors: list[str] = []
    warnings: list[str] = []
    decisions = data.get("decisions")
    if not isinstance(decisions, list):
        return ['缺少 decisions 数组——顶层必须是 {"schema": 2, "decisions": [{...}]}'], []
    seen: set[str] = set()
    pending_superseded: list[tuple[str, str | None, object]] = []
    for index, dec in enumerate(decisions, start=1):
        if not isinstance(dec, dict):
            errors.append(f"decisions[{index}] 不是对象")
            continue
        ident = dec.get("id")
        if not is_seq_id(ident, "D-"):
            errors.append(f"decisions[{index}] 的 id「{ident}」不合规（D- + 3~4 位数字）")
            continue
        if ident in seen:
            errors.append(f"{ident} 重复出现")
        seen.add(ident)
        for field in ("decision", "outcome", "basis", "date"):
            if not dec.get(field):
                errors.append(f"{ident} 缺少必填字段 {field}")
        outcome = dec.get("outcome")
        if outcome and outcome not in DECISION_OUTCOMES:
            errors.append(f"{ident} 的 outcome「{outcome}」不在 {'/'.join(DECISION_OUTCOMES)}")
        status = dec.get("status")
        if status is None or status == "":
            warnings.append(f"{ident} 缺少 status（active/superseded）")
        elif status not in DECISION_STATUSES:
            errors.append(f"{ident} 的 status「{status}」不在 {'/'.join(DECISION_STATUSES)}")
        raw = dec.get("date")
        if raw is not None:
            parsed = parse_iso_date(raw)
            if parsed is None:
                errors.append(f"{ident} 的 date 必须是 YYYY-MM-DD，当前是 {raw!r}")
            elif parsed > today:
                errors.append(f"{ident} 的 date 不能晚于今天（{today.isoformat()}）")
        refs = dec.get("refs")
        if refs is not None:
            if not isinstance(refs, list):
                errors.append(f"{ident} 的 refs 必须是字符串数组")
            else:
                for entry in refs:
                    if not isinstance(entry, str):
                        errors.append(f"{ident} 的 refs 含非字符串元素 {entry!r}")
                    elif not is_ref_id(entry):
                        errors.append(
                            f"{ident} 的 refs 含非法引用 ID {entry!r}（预期 T-/F-/C-/B-/ADR-/D- + 3~4 位数字）"
                        )
        if "superseded_by" in dec or status == "superseded":
            pending_superseded.append((ident, status, dec.get("superseded_by")))
    for ident, status, target in pending_superseded:
        if status == "superseded":
            if not is_seq_id(target, "D-"):
                errors.append(f"{ident} 状态为 superseded，superseded_by 必须是合法 D-NNN，当前是 {target!r}")
            elif target == ident:
                errors.append(f"{ident} 的 superseded_by 不能指向自身")
            elif target not in seen:
                errors.append(f"{ident} 的 superseded_by 指向不存在的 {target}")
        elif status == "active":
            if target is not None:
                errors.append(f"{ident} 状态为 active，不能填写 superseded_by")
        elif target is not None:
            if not is_seq_id(target, "D-"):
                errors.append(f"{ident} 的 superseded_by 必须是合法 D-NNN，当前是 {target!r}")
            elif target == ident:
                errors.append(f"{ident} 的 superseded_by 不能指向自身")
            elif target not in seen:
                errors.append(f"{ident} 的 superseded_by 指向不存在的 {target}")
    return errors, warnings


def validate_repos(data: dict, today: date) -> tuple[list[str], list[str]]:
    """repos.json 结构校验（schema 2）。"""
    del today
    errors: list[str] = []
    warnings: list[str] = []
    schema = data.get("schema")
    if not is_int(schema) or schema != 2:
        errors.append(f"schema 必须是整数 2，当前是 {schema!r}")
    repos = data.get("repos")
    if not isinstance(repos, list):
        return errors + ['缺少 repos 数组——顶层必须是 {"schema": 2, "repos": [{...}]}'], warnings
    seen: set[str] = set()
    for index, repo in enumerate(repos, start=1):
        if not isinstance(repo, dict):
            errors.append(f"repos[{index}] 不是对象")
            continue
        ident = repo.get("id")
        if not is_repo_id(ident):
            errors.append(f"repos[{index}] 的 id「{ident}」不合规（非空 ASCII 字母/数字/-/_）")
            continue
        if ident in seen:
            errors.append(f"repo {ident} 重复出现")
        seen.add(ident)
        for field in ("path", "branch", "last_sha"):
            if field in repo and repo[field] is not None and not isinstance(repo[field], str):
                errors.append(f"repo {ident} 的 {field} 必须是字符串")
    return errors, warnings


SIDE_VALIDATORS = {
    RISKS_JSON: validate_risks,
    RELEASES_JSON: validate_releases,
    DECISIONS_JSON: validate_decisions,
    REPOS_JSON: validate_repos,
}


# ── ADR 解析与生效视图（ADR-ACTIVE.md）────────────────────────────────────────
def extract_adr_id(text: str) -> str:
    """从行首或表格首格提取 ADR-NNN(N)，零正则。"""
    stripped = text.strip().strip("*`[]()（）").strip()
    if not stripped.startswith("ADR-"):
        return ""
    pos = 4
    while pos < len(stripped) and stripped[pos].isdigit():
        pos += 1
    if 3 <= pos - 4 <= 4:
        return stripped[:pos]
    return ""


def normalize_adr_state(raw: str) -> str:
    """将 ADR 状态文本归一为 Accepted / Proposed / Superseded / Deprecated / Unknown。

    仅判 `·` 之前的主状态段，避免 `· 替代: — · 被替代: —` 这类尾注把 Accepted 误判成 Superseded。
    """
    primary = raw.split("·", 1)[0].strip()
    lowered = primary.lower()
    if not lowered:
        return "Unknown"
    if "superseded" in lowered or "被替代" in primary or "已替代" in primary or "已取代" in primary:
        return "Superseded"
    if "deprecated" in lowered or "废弃" in primary:
        return "Deprecated"
    if "proposed" in lowered or "草案" in primary or "待拍板" in primary:
        return "Proposed"
    if "accepted" in lowered or "已采纳" in primary or "生效" in primary:
        return "Accepted"
    return "Unknown"


def _clean_adr_title(after_id: str) -> str:
    return after_id.strip().lstrip(":：-—·|").strip()


def _is_md_separator_row(cells: list[str]) -> bool:
    for cell in cells:
        cleaned = cell.replace("-", "").replace(":", "").strip()
        if cleaned:
            return False
    return True


def parse_adr_entries(text: str) -> list[dict]:
    """零正则解析 ADR.md：同时扫描 `## 索引` 表与 `## ADR-NNN` / `### ADR-NNN` 段落。"""
    lines = text.splitlines()
    index_map: dict[str, dict] = {}
    index_order: list[str] = []

    in_index = False
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            in_index = title == "索引" or title.startswith("索引 ") or title.startswith("索引（")
            continue
        if not in_index or not stripped.startswith("|"):
            continue
        parts = [part.strip() for part in stripped.split("|")]
        if parts and parts[0] == "":
            parts = parts[1:]
        if parts and parts[-1] == "":
            parts = parts[:-1]
        if len(parts) < 3 or _is_md_separator_row(parts):
            continue
        adr_id = extract_adr_id(parts[0])
        if not adr_id:
            continue
        row = {
            "title": parts[1] if len(parts) > 1 else "",
            "status_line": parts[2] if len(parts) > 2 else "",
            "date": parts[3] if len(parts) > 3 else "",
        }
        if adr_id not in index_map:
            index_order.append(adr_id)
        index_map[adr_id] = row

    entries: list[dict] = []
    seen_ids: set[str] = set()
    heads = ("## ADR-", "### ADR-")

    current: dict | None = None
    body_lines: list[str] = []

    def flush() -> None:
        nonlocal current, body_lines
        if current is None:
            return
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        adr_id = current["id"]
        idx_row = index_map.get(adr_id, {})
        sec_status = ""
        sec_date = ""
        for bline in body_lines:
            bstripped = bline.strip()
            if not bstripped:
                continue
            cleaned = bstripped[1:].strip() if bstripped[0] in "-*>" else bstripped
            key, sep, value = split_kv(cleaned)
            if not sep:
                continue
            lower_key = key.lower()
            if not sec_status and (key == "状态" or lower_key == "status"):
                sec_status = unquote(value)
            elif not sec_date and (key == "日期" or lower_key == "date"):
                sec_date = unquote(value)
        status_line = sec_status or idx_row.get("status_line", "")
        if not status_line:
            for bline in body_lines:
                st = normalize_adr_state(bline)
                if st != "Unknown":
                    status_line = bline.strip()
                    break
        title = current["title"] or idx_row.get("title", "")
        date_str = sec_date or idx_row.get("date", "")
        entries.append({
            "id": adr_id,
            "title": title,
            "status_line": status_line,
            "state": normalize_adr_state(status_line),
            "date": date_str,
            "heading": current["heading"],
            "body_lines": list(body_lines),
        })
        seen_ids.add(adr_id)
        current = None
        body_lines = []

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith(heads):
            flush()
            level_end = stripped.find(" ")
            heading_body = stripped[level_end + 1 :].strip()
            adr_id = extract_adr_id(heading_body)
            if adr_id:
                after = heading_body[heading_body.find(adr_id) + len(adr_id) :]
                current = {
                    "id": adr_id,
                    "level": level_end,
                    "title": _clean_adr_title(after),
                    "heading": stripped,
                }
                body_lines = []
            continue
        if current is not None and stripped.startswith("#"):
            hashes = 0
            while hashes < len(stripped) and stripped[hashes] == "#":
                hashes += 1
            if hashes <= current["level"] and (hashes == len(stripped) or stripped[hashes] == " "):
                flush()
                continue
        if current is not None:
            body_lines.append(raw.rstrip())
    flush()

    for adr_id in index_order:
        if adr_id in seen_ids:
            continue
        idx_row = index_map[adr_id]
        status_line = idx_row.get("status_line", "")
        entries.append({
            "id": adr_id,
            "title": idx_row.get("title", ""),
            "status_line": status_line,
            "state": normalize_adr_state(status_line),
            "date": idx_row.get("date", ""),
            "heading": f"## {adr_id} {idx_row.get('title', '')}".rstrip(),
            "body_lines": [],
        })
    return entries


def adr_counts(entries: list[dict]) -> dict[str, int]:
    counts = {
        "total": len(entries),
        "Accepted": 0,
        "Proposed": 0,
        "Superseded": 0,
        "Deprecated": 0,
        "Unknown": 0,
    }
    for entry in entries:
        state = entry.get("state") or "Unknown"
        counts[state] = counts.get(state, 0) + 1
    return counts


def adr_source_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def parse_adr_active_digest(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            stripped = stripped[1:].strip()
        key, sep, value = split_kv(stripped)
        if sep and key == ADR_DIGEST_PREFIX:
            return value.strip()
    return ""


def render_adr_active(text: str) -> str:
    entries = parse_adr_entries(text)
    active = [entry for entry in entries if entry["state"] == "Accepted"]
    digest = adr_source_digest(text)
    filtered = len(entries) - len(active)
    lines = [
        "# 生效架构决策（ADR-ACTIVE）",
        "",
        "> 自动生成只读，勿手改；请修改 ADR.md 后重新运行 agile.py adr-active。",
        f"> {ADR_DIGEST_PREFIX}：{digest}",
        f"> 生效 {len(active)} 条 / 共 {len(entries)} 条（已过滤 {filtered} 条作废/草案/废弃条目）",
        "",
        "## 索引",
        "",
        "| ADR | 标题 | 状态 | 日期 |",
        "| --- | --- | --- | --- |",
    ]
    for entry in active:
        status_cell = entry["state"]
        lines.append(f"| {entry['id']} | {entry['title']} | {status_cell} | {entry['date']} |")
    for entry in active:
        lines.append("")
        lines.append(entry["heading"])
        if entry["body_lines"]:
            lines.extend(entry["body_lines"])
        else:
            lines.append(f"- 状态：{entry['status_line'] or entry['state']}")
            if entry["date"]:
                lines.append(f"- 日期：{entry['date']}")
    return "\n".join(lines) + "\n"


def check_adr_files(root: Path) -> list[str]:
    """检查 ADR.md 的 Superseded 占比与 ADR-ACTIVE.md 新鲜度。"""
    docs = root / DOCS_DIR
    adr_path = docs / ADR_MD
    active_path = docs / ADR_ACTIVE_MD
    adr_text = read_text(adr_path) if adr_path.exists() else None
    active_text = read_text(active_path) if active_path.exists() else None
    warnings: list[str] = []

    if adr_text is not None:
        counts = adr_counts(parse_adr_entries(adr_text))
        expected = adr_source_digest(adr_text)
        active_matches = active_text is not None and parse_adr_active_digest(active_text) == expected
        if (
            counts["total"] > 0
            and counts["Superseded"] * 2 >= counts["total"]
            and not active_matches
        ):
            warnings.append(
                f"规范[{ADR_MD}]：Superseded 占比 ≥ 50%（{counts['Superseded']}/{counts['total']}），"
                f"建议运行 agile.py adr-active 刷新 {ADR_ACTIVE_MD}"
            )
        if active_text is not None and not active_matches:
            found = parse_adr_active_digest(active_text)
            warnings.append(
                f"规范[{ADR_ACTIVE_MD}]：源 {ADR_MD} 摘要不匹配"
                f"（视图 {found or '缺失'}，当前 {expected}），请运行 agile.py adr-active 重新生成"
            )
    elif active_text is not None:
        warnings.append(f"规范[{ADR_ACTIVE_MD}]：缺少源 {ADR_MD}")
    return warnings


# ── 跨文件引用与新鲜度对账 ──────────────────────────────────────────────────
def load_adr_map(root: Path) -> dict[str, dict] | None:
    path = root / DOCS_DIR / ADR_MD
    if not path.exists():
        return None
    text = read_text(path)
    if text is None:
        return None
    return {entry["id"]: entry for entry in parse_adr_entries(text)}


def load_decision_map(root: Path) -> dict[str, dict] | None:
    path = root / DOCS_DIR / DECISIONS_JSON
    if not path.exists():
        return None
    payload = load_json(path)
    if payload is None:
        return None
    return {
        dec["id"]: dec
        for dec in (payload.get("decisions") or [])
        if isinstance(dec, dict) and dec.get("id")
    }


def load_repo_ids(root: Path) -> set[str] | None:
    path = root / DOCS_DIR / REPOS_JSON
    if not path.exists():
        return None
    payload = load_json(path)
    if payload is None:
        return None
    return {
        repo["id"]
        for repo in (payload.get("repos") or [])
        if isinstance(repo, dict) and is_repo_id(repo.get("id"))
    }


def check_ref_target(
    owner: str,
    ref: str,
    known_items: set[str] | None,
    adr_map: dict[str, dict] | None,
    decision_map: dict[str, dict] | None,
) -> str | None:
    if is_item_id(ref):
        if known_items is not None and ref not in known_items:
            return f"{owner} 引用 {ref}，backlog.json 里没有这个条目"
    elif is_seq_id(ref, "ADR-"):
        if adr_map is not None and ref not in adr_map:
            return f"{owner} 引用 {ref}，ADR.md 里没有这个条目"
    elif is_seq_id(ref, "D-"):
        if decision_map is not None and ref not in decision_map:
            return f"{owner} 引用 {ref}，decisions.json 里没有这个条目"
    return None


def check_backlog_cross_refs(root: Path, data: dict) -> list[str]:
    """检查 backlog 条目 refs[] 的存在性及活跃条目对已作废 ADR/决策的引用。"""
    known_items = {item["id"] for _phase, item in iter_items(data) if item.get("id")}
    adr_map = load_adr_map(root)
    decision_map = load_decision_map(root)
    problems: list[str] = []
    for _phase, item in iter_items(data):
        ident = str(item.get("id") or "?")
        status = item.get("status")
        refs = item.get("refs")
        if not isinstance(refs, list):
            continue
        for entry in refs:
            if not isinstance(entry, str):
                continue
            problem = check_ref_target(f"{ident} 的 refs", entry, known_items, adr_map, decision_map)
            if problem:
                problems.append(problem)
                continue
            if status in ACTIVE_ITEM_STATUSES:
                if is_seq_id(entry, "ADR-") and adr_map and entry in adr_map:
                    if adr_map[entry]["state"] == "Superseded":
                        problems.append(f"{ident}（{status_label(status)}）引用已作废的 {entry}（Superseded），请核对是否更新")
                elif is_seq_id(entry, "D-") and decision_map and entry in decision_map:
                    if decision_map[entry].get("status") == "superseded":
                        problems.append(f"{ident}（{status_label(status)}）引用已替代的 {entry}（superseded），请核对是否更新")
    return problems


def check_backlog_repos(root: Path, data: dict) -> list[str]:
    """检查 backlog 条目的 repos[] 是否均已在 repos.json 注册。"""
    known_repos = load_repo_ids(root)
    if known_repos is None:
        return []
    problems: list[str] = []
    for _phase, item in iter_items(data):
        ident = str(item.get("id") or "?")
        repos = item.get("repos")
        if not isinstance(repos, list):
            continue
        for repo_id in repos:
            if isinstance(repo_id, str) and repo_id.strip() and repo_id not in known_repos:
                problems.append(f"{ident} 的 repos 引用未注册仓库「{repo_id}」（不在 repos.json）")
    return problems


def check_side_refs(root: Path, data: dict | None, name: str) -> list[str]:
    """单个小文件的跨文件引用对账。"""
    known_items = {item["id"] for _phase, item in iter_items(data) if item.get("id")} if data is not None else None
    adr_map = load_adr_map(root)
    decision_map = load_decision_map(root)
    payload = load_json(root / DOCS_DIR / name)
    if not isinstance(payload, dict):
        return []
    problems: list[str] = []
    if name == RISKS_JSON:
        for risk in payload.get("risks") or []:
            if not isinstance(risk, dict):
                continue
            hit = risk.get("hit_ref")
            if isinstance(hit, str) and hit:
                problem = check_ref_target(f"{risk.get('id', '?')} 的 hit_ref", hit, known_items, adr_map, decision_map)
                if problem:
                    problems.append(problem)
    elif name == RELEASES_JSON:
        for rel in payload.get("releases") or []:
            if not isinstance(rel, dict):
                continue
            for entry in rel.get("items") or []:
                if isinstance(entry, str):
                    problem = check_ref_target(f"release {rel.get('id', '?')} 的 items", entry, known_items, adr_map, decision_map)
                    if problem:
                        problems.append(problem)
    elif name == DECISIONS_JSON:
        for dec in payload.get("decisions") or []:
            if not isinstance(dec, dict):
                continue
            for entry in dec.get("refs") or []:
                if isinstance(entry, str):
                    problem = check_ref_target(f"{dec.get('id', '?')} 的 refs", entry, known_items, adr_map, decision_map)
                    if problem:
                        problems.append(problem)
    elif name == REPOS_JSON and data is not None:
        problems.extend(check_backlog_repos(root, data))
    return problems


def parse_baseline_date(text: str) -> date | None:
    """从 `> 基线日期：YYYY-MM-DD`（全角/半角冒号均可）提取基线日期。

    若同行用 `；` 附带 `最近战略演进：YYYY-MM-DD` 等修订日期，取其中较新的合法日期。
    """
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            stripped = stripped[1:].strip()
        key, sep, value = split_kv(stripped)
        if not sep or key != BASELINE_DATE_KEY:
            continue
        candidates: list[date] = []
        primary = parse_iso_date(value.strip()[:10])
        if primary is not None:
            candidates.append(primary)
        for seg in value.split("；"):
            for sub in seg.split(";"):
                skey, ssep, svalue = split_kv(sub.strip())
                if ssep:
                    parsed = parse_iso_date(svalue.strip()[:10])
                    if parsed is not None:
                        candidates.append(parsed)
        if candidates:
            return max(candidates)
    return None


def check_doc_freshness(root: Path) -> list[str]:
    """比较 VISION.md / ARCHITECTURE.md 基线日期与 decisions.json 最新决策日期。"""
    dec_path = root / DOCS_DIR / DECISIONS_JSON
    if not dec_path.exists():
        return []
    payload = load_json(dec_path)
    if payload is None:
        return []
    dated: list[tuple[date, str]] = []
    for dec in payload.get("decisions") or []:
        if not isinstance(dec, dict):
            continue
        parsed = parse_iso_date(dec.get("date"))
        if parsed is not None:
            dated.append((parsed, str(dec.get("id") or "?")))
    if not dated:
        return []
    dated.sort(key=lambda pair: (pair[0], pair[1]))
    latest_date, latest_id = dated[-1]
    warnings: list[str] = []
    for doc_name in FRESHNESS_DOCS:
        doc_path = root / DOCS_DIR / doc_name
        if not doc_path.exists():
            continue
        text = read_text(doc_path)
        if text is None:
            continue
        baseline = parse_baseline_date(text)
        if baseline is None:
            warnings.append(f"{doc_name} 缺少 `> 基线日期：YYYY-MM-DD`，无法自动检查文档新鲜度")
        elif latest_date > baseline:
            warnings.append(
                f"{doc_name} 基线日期（{baseline.isoformat()}）早于最新决策"
                f"（{latest_id}, {latest_date.isoformat()}），请确认是否同步或豁免"
            )
    return warnings


# ── 统计与年龄 ──────────────────────────────────────────────────────────────
def compute_stats(data: dict) -> dict:
    """全量重算。已撤回的留痕不入账。"""
    live: list[tuple[int, dict]] = [
        (phase.get("id") if is_int(phase.get("id")) else 0, item)
        for phase, item in iter_items(data)
        if item.get("status") != WITHDRAWN
    ]
    total = len(live)

    def group(key) -> list[tuple]:
        buckets: dict = {}
        for phase_id, item in live:
            k = key(phase_id, item)
            buckets[k] = buckets.get(k, 0) + 1
        return sorted(buckets.items(), key=lambda kv: kv[0])

    by_size: dict[str, int] = {size: 0 for size in SIZES}
    unmarked = 0
    for _phase_id, item in live:
        size = item.get("size")
        if size in SIZES:
            by_size[size] += 1
        else:
            unmarked += 1
    if unmarked:
        by_size["未标"] = unmarked

    return {
        "total": total,
        "confirmed": sum(1 for _, item in live if item.get("confirmed") is True),
        "withdrawn": sum(1 for _, item in iter_items(data) if item.get("status") == WITHDRAWN),
        "todo": sum(1 for _, item in live if item.get("status") == TODO_STATUS),
        "blocked": sum(1 for _, item in live if item.get("status") == BLOCKED_STATUS),
        "deferred": sum(1 for _, item in live if item.get("status") == DEFERRED_STATUS),
        "by_size": by_size,
        "by_type": group(lambda _p, item: item.get("type") or "未标"),
        "by_phase": group(lambda phase_id, _item: phase_id),
        "by_priority": group(lambda _p, item: item.get("priority") or "未标"),
        "by_status": group(lambda _p, item: item.get("status") or "未标"),
    }


def format_size_counts(by_size: dict[str, int]) -> str:
    parts = [f"{size}={by_size.get(size, 0)}" for size in SIZES]
    if by_size.get("未标"):
        parts.append(f"未标={by_size['未标']}")
    return " / ".join(parts)


def collect_backlog_age(data: dict, sprints, today: date) -> dict:
    """统一计算长期未完成（仅待开发）与待复核；活跃 Sprint 条目排除，日期未知单列。"""
    planned_ids = {ident for _p, _stem, _meta, items in sprints for ident, _size in items}
    active_ids = {
        ident
        for _p, _stem, meta, items in sprints
        if sprint_status(meta) != "closed"
        for ident, _size in items
    }
    aged: list[dict] = []
    due: list[dict] = []
    unknown: list[dict] = []

    for _phase, item in iter_items(data):
        if item.get("status") != TODO_STATUS:
            continue
        ident = str(item.get("id") or "?")
        if ident in active_ids:
            continue
        base = {
            "id": ident,
            "title": str(item.get("title") or ""),
            "priority": str(item.get("priority") or "未标"),
            "ever_planned": ident in planned_ids or bool(item.get("planned_sprints")),
        }
        created = parse_iso_date(item.get("created_at"))
        if created is None:
            unknown.append(base)
            continue
        age = (today - created).days
        if age < 0:
            unknown.append(base)
            continue
        if age < REVIEW_AGE_DAYS:
            continue
        reviewed = parse_iso_date(item.get("last_reviewed_at"))
        review_valid = reviewed is not None and created <= reviewed <= today
        needs_review = not review_valid or (today - reviewed).days >= REVIEW_AGE_DAYS
        row = {
            **base,
            "age": age,
            "created_at": created.isoformat(),
            "last_reviewed_at": reviewed.isoformat() if reviewed else None,
            "due": needs_review,
        }
        aged.append(row)
        if needs_review:
            due.append(row)

    sort_key = lambda row: (-row["age"], row["id"])
    aged.sort(key=sort_key)
    due.sort(key=sort_key)
    unknown.sort(key=lambda row: row["id"])
    return {"aged": aged, "due": due, "unknown": unknown}


def backlog_age_summary(report: dict) -> list[str]:
    """把年龄报告压成有界状态行；条目明细只进 review 或当日首次提醒。"""
    lines: list[str] = []
    aged = report["aged"]
    if aged:
        lines.append(
            f"长期未完成 {len(aged)} 条（≥{REVIEW_AGE_DAYS} 天，最久 {aged[0]['age']} 天；"
            f"待复核 {len(report['due'])} 条）"
        )
    if report["unknown"]:
        lines.append(f"创建时间未知或非法 {len(report['unknown'])} 条（review 查看）")
    return lines


def render_review_lines(report: dict) -> list[str]:
    """渲染完整只读复核清单，不改变任何条目状态。"""
    aged = report["aged"]
    lines = [
        f"长期未完成：{len(aged)} 条（≥{REVIEW_AGE_DAYS} 天，不含活跃 Sprint；仅统计待开发；待复核 {len(report['due'])} 条）"
    ]
    for row in aged:
        history = "曾纳入 Sprint" if row["ever_planned"] else "从未纳入 Sprint"
        reviewed = row["last_reviewed_at"] or "从未复核"
        due = "待复核" if row["due"] else "近期已复核"
        lines.append(
            f"- {row['id']} {row['title']}｜{row['priority']}｜立项 {row['age']} 天｜"
            f"{history}｜{reviewed}｜{due}"
        )

    unknown = report["unknown"]
    if unknown:
        lines.append(f"创建时间未知或非法：{len(unknown)} 条（不参与年龄判定）")
        for row in unknown:
            lines.append(f"- {row['id']} {row['title']}｜{row['priority']}")
    lines.append("提示：年龄只是复核信号；保留、调整或撤回均由用户裁决。")
    return lines


def render_stats_lines(stats: dict) -> list[str]:
    def join(groups, prefix=""):
        return "；".join(f"{prefix}{key} = {count} 条" for key, count in groups)

    lines = [f"- 条目：{stats['total']} 条（{format_size_counts(stats['by_size'])}）"]
    if stats["by_type"]:
        lines.append(f"- 按类型：{join(stats['by_type'])}")
    if stats["by_phase"]:
        lines.append(f"- 按阶段：{join(stats['by_phase'], prefix='阶段 ')}")
    if stats["by_priority"]:
        lines.append(f"- 按优先级：{join(stats['by_priority'])}")
    if stats["by_status"]:
        lines.append(f"- 按状态：{join(stats['by_status'])}")
    lines.append(f"- 已确认：{stats['confirmed']} 条 ✓ / {stats['total'] - stats['confirmed']} 条待确认")
    if stats["withdrawn"]:
        lines.append(f"- 已撤回：{stats['withdrawn']} 条（不计入以上统计）")
    return lines


def render_side_lines(root: Path) -> list[str]:
    """四个小文件的统计行；文件不存在 = 能力未启用，不输出占位行。"""
    docs = root / DOCS_DIR
    lines: list[str] = []
    specs = (
        (RISKS_JSON, "risks", "风险"),
        (RELEASES_JSON, "releases", "发布"),
        (DECISIONS_JSON, "decisions", "决策"),
    )
    for name, key, label in specs:
        payload = load_json(docs / name) if (docs / name).exists() else None
        if not isinstance(payload, dict):
            continue
        rows = [row for row in (payload.get(key) or []) if isinstance(row, dict)]
        buckets: dict = {}
        for row in rows:
            bucket = str(row.get("status") or row.get("outcome") or "未标")
            buckets[bucket] = buckets.get(bucket, 0) + 1
        joined = "；".join(f"{bucket} = {count}" for bucket, count in sorted(buckets.items()))
        lines.append(f"- {label}：{len(rows)} 条" + (f"（{joined}）" if joined else ""))
    repos_payload = load_json(docs / REPOS_JSON) if (docs / REPOS_JSON).exists() else None
    if isinstance(repos_payload, dict):
        rows = [row for row in (repos_payload.get("repos") or []) if isinstance(row, dict)]
        lines.append(f"- 仓库：{len(rows)} 个")
    return lines


# ── 跨文件读取（全部行扫描，不解析 Markdown 结构） ──────────────────────────
def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return None


def root_of(backlog_path: Path) -> Path:
    """backlog.json 在 agile-docs/ 下时，项目根是上两层。"""
    parent = backlog_path.parent
    return parent.parent if parent.name == DOCS_DIR else parent


def unquote(value: str) -> str:
    return value.strip().strip(QUOTES)


def split_kv(line: str) -> tuple[str, str, str]:
    """拆 `键: 值`，半角与全角冒号都认，取行内**最先出现**的冒号做分隔。"""
    positions = [(line.find(sep), sep) for sep in ("：", ":")]
    positions = [(idx, sep) for idx, sep in positions if idx != -1]
    if not positions:
        return line.strip(), "", ""
    idx, sep = min(positions)
    return line[:idx].strip().strip("*").strip(), sep, line[idx + 1 :].strip()


def _parse_item_list_lines(lines: list[str]) -> list[tuple[str, str | None]]:
    """`- T-001 标题 (M) → ADR-007`。取 id 与括号里的 S/M/L，忽略代码围栏内的示例行。"""
    found: list[tuple[str, str | None]] = []
    in_fence = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not stripped.startswith("- "):
            continue
        parts = stripped[2:].strip().split(None, 1)
        if not parts or not is_item_id(parts[0]):
            continue
        ident = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        size: str | None = None
        for open_ch, close_ch in SIZE_BRACKETS:
            search_end = len(rest)
            while True:
                close = rest.rfind(close_ch, 0, search_end)
                if close == -1:
                    break
                opening = rest.rfind(open_ch, 0, close)
                if opening == -1:
                    break
                inner = rest[opening + 1 : close].strip()
                if inner in SIZES:
                    size = inner
                    break
                search_end = opening
            if size is not None:
                break
        found.append((ident, size))
    return found


def _section_body_lines(text: str, heading_key: str) -> list[str] | None:
    """取 `## <heading_key>...` 到下一个二级标题之间的行；找不到该二级标题返回 None。"""
    lines = text.splitlines()
    start: int | None = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## ") and stripped[3:].strip().startswith(heading_key):
            start = idx + 1
            break
    if start is None:
        return None
    body: list[str] = []
    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("###"):
            break
        body.append(line)
    return body


def parse_sprint_items(text: str) -> list[tuple[str, str | None]]:
    """sprint 任务清单：优先只认 `## 任务清单` 段（避免卡正文 `- B-041` 混入）；无该段时退回全文扫描兼容存量。"""
    section = _section_body_lines(text, "任务清单")
    return _parse_item_list_lines(section if section is not None else text.splitlines())


def parse_multi_repo_brief(text: str) -> dict[str, dict]:
    """解析 `## 多仓分发与回执` 简表：{仓库ID: {"items": [...], "receipt": "..."}}。无表或表头不全返回 {}。"""
    lines = _section_body_lines(text, "多仓分发与回执")
    if not lines:
        return {}
    col_repo: int | None = None
    col_items: int | None = None
    col_receipt: int | None = None
    brief: dict[str, dict] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells and all(cell and set(cell) <= set("-: ") for cell in cells):
            continue
        if col_repo is None:
            if "仓库" in cells and "涵盖条目" in cells:
                col_repo = cells.index("仓库")
                col_items = cells.index("涵盖条目")
                col_receipt = cells.index("回执路径") if "回执路径" in cells else None
            continue
        if col_repo >= len(cells) or col_items is None or col_items >= len(cells):
            continue
        repo = cells[col_repo].strip("`").strip()
        if not repo or not is_repo_id(repo):
            continue
        raw_items = cells[col_items]
        for sep in (",", "，", "、", ";", "；", "`"):
            raw_items = raw_items.replace(sep, " ")
        idents: list[str] = []
        for token in raw_items.split():
            if is_item_id(token) and token not in idents:
                idents.append(token)
        receipt = cells[col_receipt].strip("`").strip() if col_receipt is not None and col_receipt < len(cells) else ""
        cur_b = brief.setdefault(repo, {"items": [], "receipt": ""})
        for ident in idents:
            if ident not in cur_b["items"]:
                cur_b["items"].append(ident)
        if not cur_b["receipt"] and receipt:
            cur_b["receipt"] = receipt
    return brief


def parse_sprint_meta(text: str) -> dict[str, str]:
    """只取白名单键，避免把任务清单行也读成字段。"""
    meta: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        body = stripped[1:].strip() if stripped[0] in "-*" else stripped
        key, found, value = split_kv(body)
        if found and key in SPRINT_META_KEYS:
            meta.setdefault(key, unquote(value))
    return meta


def normalize_sprint_status_value(raw: str) -> str:
    """接受英文 planned/closed 或中文 规划完成/已关闭，返回规范英文值；不合法返回空串。"""
    value = raw.strip()
    low = value.lower()
    if low.startswith("planned") or value.startswith(SPRINT_STATUSES[0]):
        return "planned"
    if low.startswith("closed") or value.startswith(SPRINT_CLOSED):
        return "closed"
    return ""


def sprint_status(meta: dict[str, str]) -> str:
    """Sprint 状态归一成 `closed` / `planned` / `unknown`（英文规范值与中文兼容值双兼容）。"""
    return normalize_sprint_status_value(meta.get("状态", "")) or "unknown"


def sprint_number(stem: str) -> str:
    """`sprint-<序号>-<日期>` 里的序号段，原样字符串（保留前导零）。"""
    chunks = stem.split("-")
    return chunks[1] if len(chunks) > 1 and chunks[1].isdigit() else ""


def sprint_header_problems(name: str, meta: dict[str, str]) -> list[str]:
    status = meta.get("状态", "")
    legal = SPRINT_STATUS_HELP
    if not status:
        return [f"{name}: 缺状态行（合法值 {legal}）"]
    if sprint_status(meta) == "unknown":
        return [f"{name}: 状态「{status}」不在枚举 {legal} 内，当前按「进行中」处理"]
    return []


def sprint_seq(stem: str) -> tuple[int, int, str]:
    number = sprint_number(stem)
    return (0, int(number), stem) if number else (1, 0, stem)


def iter_sprint_files(root: Path):
    """SPRINT_DIRS 下平铺的 sprint-*.md，不进 archive/。"""
    for rel in SPRINT_DIRS:
        directory = root / rel
        if not directory.is_dir():
            continue
        try:
            entries = sorted(directory.iterdir())
        except Exception:
            continue
        for path in entries:
            if path.name.startswith("sprint-") and path.name.endswith(".md"):
                yield path


def is_sprint_manifest_name(name: str) -> bool:
    return (
        name.startswith("sprint-")
        and name.endswith(".json")
        and not name.endswith(DONE_SUFFIX)
        and not name.endswith(DONE_PROCESSED_SUFFIX)
        and not name.endswith(".receipt.json")
    )


def iter_sprint_manifest_files(root: Path):
    """SPRINT_DIRS 下平铺的 Sprint manifest（sprint-NNN-*.json），不进 archive/。"""
    for rel in SPRINT_DIRS:
        directory = root / rel
        if not directory.is_dir():
            continue
        try:
            entries = sorted(directory.iterdir())
        except Exception:
            continue
        for path in entries:
            if is_sprint_manifest_name(path.name):
                yield path


def load_sprint_manifest(path: Path) -> tuple[dict | None, str]:
    """读取并校验 Sprint JSON manifest，返回 (规范化的 manifest, 错误信息)。

    manifest 是 Sprint 状态、任务清单、多仓承接与卡正文的唯一机器真源。
    status 兼容中文旧值并归一为 planned / closed。
    """
    text = read_text(path)
    if text is None:
        return None, f"无法读取 {path.name}"
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"{path.name} 不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）"
    if not isinstance(data, dict):
        return None, f"{path.name} 顶层必须是 JSON 对象"
    if data.get("schema") != SPRINT_MANIFEST_SCHEMA:
        return None, f"{path.name} 的 schema 必须是 {SPRINT_MANIFEST_SCHEMA}，当前是 {data.get('schema')!r}"
    stem = data.get("stem")
    if not isinstance(stem, str) or stem != path.stem:
        return None, f"{path.name} 的 stem（{stem!r}）必须等于文件主名「{path.stem}」"
    status_norm = normalize_sprint_status_value(str(data.get("status") or ""))
    if not status_norm:
        return None, f"{path.name} 的 status「{data.get('status')}」不合法（{SPRINT_STATUS_HELP}）"
    data["status"] = status_norm

    items = data.get("items")
    if not isinstance(items, list) or not items:
        return None, f"{path.name} 的 items 必须是非空数组"
    clean_items: list[dict] = []
    for idx, it in enumerate(items, start=1):
        if not isinstance(it, dict) or not is_item_id(it.get("id")):
            return None, f"{path.name} 的 items[{idx}] 缺少合法条目 id（T-/F-/C-/B- + 3~4 位数字）"
        size = it.get("size")
        if size is not None and size not in SIZES:
            return None, f"{path.name} 的 {it.get('id')} size「{size}」不合法（S/M/L）"
        clean_items.append({"id": it["id"], "size": size, "title": str(it.get("title") or "")})
    data["items"] = clean_items

    blocks = data.get("blocks")
    if not isinstance(blocks, dict) or not blocks or any(
        not isinstance(k, str) or not isinstance(v, str) or not v.strip() for k, v in blocks.items()
    ):
        return None, f"{path.name} 的 blocks 必须是非空的对象（单元名 → 卡正文 Markdown）"

    assignments = data.get("assignments") or []
    if not isinstance(assignments, list):
        return None, f"{path.name} 的 assignments 必须是数组"
    clean_assign: list[dict] = []
    for entry in assignments:
        if not isinstance(entry, dict) or not is_repo_id(entry.get("repo")):
            return None, f"{path.name} 的 assignments 含非法仓库项 {entry!r}"
        raw_ids = entry.get("items")
        if not isinstance(raw_ids, list) or any(not is_item_id(x) for x in raw_ids):
            return None, f"{path.name} 中仓库 {entry.get('repo')} 的 items 必须是合法条目 ID 数组"
        unit_val = str(entry.get("unit") or entry["repo"]).strip() or entry["repo"]
        clean_assign.append(
            {
                "repo": entry["repo"],
                "unit": unit_val,
                "items": list(dict.fromkeys(raw_ids)),
                "dep": str(entry.get("dep") or "—"),
                "receipt": str(entry.get("receipt") or ""),
            }
        )
    data["assignments"] = clean_assign
    data["is_multi"] = bool(data.get("is_multi", len(clean_assign) >= 2))
    return data, ""


def manifest_brief(manifest: dict) -> dict[str, dict]:
    """从 manifest.assignments 生成 close 覆盖核对用的简表结构（同仓多行合并 items，不覆盖）。"""
    brief: dict[str, dict] = {}
    for entry in manifest.get("assignments") or []:
        repo = entry["repo"]
        cur = brief.setdefault(repo, {"items": [], "receipt": ""})
        for ident in entry.get("items") or []:
            if ident not in cur["items"]:
                cur["items"].append(ident)
        if not cur["receipt"] and entry.get("receipt"):
            cur["receipt"] = entry["receipt"]
    return brief


def render_manifest_md(manifest: dict, sprints_rel: str) -> str:
    """由 JSON manifest 生成 Markdown 视图（只给人和下游 Agent 阅读，不作为机器校验输入）。"""
    order_items = manifest["items"]
    size_counts = {"S": 0, "M": 0, "L": 0}
    task_lines: list[str] = []
    for entry in order_items:
        if entry.get("size") in size_counts:
            size_counts[entry["size"]] += 1
        task_lines.append(f"- {entry['id']} {entry.get('title', '')} ({entry.get('size')})".rstrip())
    scale_text = f"共 {len(order_items)} 条（S={size_counts['S']} / M={size_counts['M']} / L={size_counts['L']}）"
    is_multi = bool(manifest.get("is_multi"))
    stem = manifest["stem"]
    lines = [
        f"# Sprint: {manifest.get('theme') or 'Sprint 迭代计划'}",
        "",
        f"- 文件名: {stem}",
        f"- 周期: {manifest.get('period') or ''}",
        f"- 目标: {manifest.get('goal') or '见任务卡'}",
        f"- 规模: {scale_text}",
        '- 来源: agile-docs/backlog.json（status == "todo" 且 confirmed == true）',
        f"- 消费方: {'多仓：分发简表 + 按仓四块任务卡' if is_multi else '单仓：本文件 + 四块任务卡'}",
        "",
        "> 状态、执行结果与多仓承接元数据只维护在同名 `.json` manifest 中；本文件仅展示计划与任务卡内容，不随状态流转改写。",
        "",
        "## 任务清单",
        "",
        *task_lines,
        "",
    ]
    if is_multi:
        lines += [
            "## 多仓分发与回执",
            "",
            "| 仓库 | 涵盖条目 | 前置依赖 / 交接契约 | 回执路径 |",
            "|------|----------|---------------------|----------|",
        ]
        for entry in manifest.get("assignments") or []:
            bids = ", ".join(entry["items"])
            lines.append(f"| {entry['repo']} | {bids} | {entry.get('dep') or '—'} | `{entry.get('receipt') or ''}` |")
        lines.append("")
    lines += ["## 任务卡（每仓/每单元 1 张，四块自包含）", ""]
    for block in manifest["blocks"].values():
        lines.append(block.rstrip("\n"))
        lines.append("")
    if not is_multi:
        lines += [
            "## 回填要求（仅单仓 N = 1 时保留）",
            "",
            f"执行完毕后生成 `{sprints_rel}/{stem}{DONE_SUFFIX}`。",
            "",
        ]
    return "\n".join(lines).rstrip("\n") + "\n"


def write_sprint_manifest_views(manifest: dict, manifest_path: Path, root: Path) -> tuple[Path, list[str]]:
    """原子写 manifest JSON + 派生 MD 视图 + 各单元 prompt 文件（三者同源，天然逐字一致）。"""
    sprints_dir = manifest_path.parent
    try:
        sprints_rel = sprints_dir.relative_to(root).as_posix()
    except ValueError:
        sprints_rel = sprints_dir.as_posix()
    sprint_text = render_manifest_md(manifest, sprints_rel)
    manifest["md_sha256"] = hashlib.sha256(sprint_text.encode("utf-8")).hexdigest()
    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(manifest_path, manifest_json)
    sprint_path = sprints_dir / f"{manifest['stem']}.md"
    atomic_write_text(sprint_path, sprint_text)
    prompts_dir = sprints_dir / "handoffs" / "prompts"
    prompt_paths: list[str] = []
    # 清理本 Sprint 重渲后不再使用的旧 unit prompt，避免目录里新旧卡混杂被误拿
    stale_prefix = f"{manifest['stem']}-"
    if prompts_dir.is_dir():
        for old_file in sorted(prompts_dir.iterdir()):
            if not (old_file.is_file() and old_file.name.startswith(stale_prefix) and old_file.name.endswith(".md")):
                continue
            old_unit = old_file.name[len(stale_prefix):-3]
            if old_unit not in manifest["blocks"]:
                try:
                    old_file.unlink()
                except OSError:
                    pass
    for unit, block in manifest["blocks"].items():
        prompt_path = prompts_dir / f"{manifest['stem']}-{unit}.md"
        atomic_write_text(prompt_path, block)
        prompt_paths.append(str(prompt_path))
    return sprint_path, prompt_paths


def iter_done_files(root: Path):
    """SPRINT_DIRS 下平铺的 *.done.json；`.done.processed.json` 后缀不同，天然不含。"""
    for rel in SPRINT_DIRS:
        directory = root / rel
        if not directory.is_dir():
            continue
        try:
            entries = sorted(directory.iterdir())
        except Exception:
            continue
        for path in entries:
            if path.name.endswith(DONE_SUFFIX):
                yield path


def iter_receipt_files(root: Path):
    """扫描 SPRINT_DIRS 下 `receipts/<seq>/*.receipt.json`，不进 archive/。"""
    for rel in SPRINT_DIRS:
        receipts_root = root / rel / "receipts"
        if not receipts_root.is_dir():
            continue
        try:
            seq_dirs = sorted(receipts_root.iterdir())
        except Exception:
            continue
        for seq_dir in seq_dirs:
            if not seq_dir.is_dir() or seq_dir.name == "archive":
                continue
            try:
                files = sorted(seq_dir.iterdir())
            except Exception:
                continue
            for path in files:
                if path.is_file() and path.name.endswith(RECEIPT_SUFFIX):
                    yield path


def scan_sprints(root: Path):
    """返回 [(Sprint路径, 文件主名, 元信息, 任务清单)]，按序号升序。

    存在同名 `.json` manifest 时，状态与任务清单只读 manifest（JSON），不解析 `.md`；
    只有没有 manifest 的存量 Sprint 才退回读取 `.md` 兼容。
    """
    grouped: dict[tuple[str, str], dict[str, Path]] = {}
    for path in iter_sprint_files(root):
        grouped.setdefault((str(path.parent), path.stem), {})["md"] = path
    for mpath in iter_sprint_manifest_files(root):
        grouped.setdefault((str(mpath.parent), mpath.stem), {})["manifest"] = mpath

    found = []
    for (_dir_key, stem), pair in grouped.items():
        mpath = pair.get("manifest")
        if mpath is not None:
            manifest, err = load_sprint_manifest(mpath)
            if manifest is not None:
                meta = {"状态": manifest["status"]}
                items = [(it["id"], it.get("size")) for it in manifest["items"]]
            else:
                # manifest 损坏：绝不退回解析可能被改过的 MD；按未关闭保守处理，由 check 报错
                meta = {"状态": ""}
                items = []
            found.append((pair.get("md") or (mpath.parent / f"{stem}.md"), stem, meta, items))
            continue
        path = pair["md"]
        text = read_text(path)
        if text is None:
            continue
        found.append((path, path.stem, parse_sprint_meta(text), parse_sprint_items(text)))
    found.sort(key=lambda row: sprint_seq(row[1]))
    return found


def check_manifest_views_problems(
    manifest: dict, mpath: Path, root: Path, check_md: bool = True
) -> list[str]:
    """校验 manifest 与派生 .md（sha256）、prompt 文件以及 assignments 注册仓库是否一致。"""
    problems: list[str] = []
    stem = manifest["stem"]
    sprints_dir = mpath.parent
    if check_md:
        mdp = sprints_dir / f"{stem}.md"
        text = read_text(mdp) if mdp.is_file() else None
        if text is None:
            problems.append(f"{mpath.name}：缺少派生视图 {mdp.name}（请用 sprint-render overwrite:true 重新生成）")
        elif manifest.get("md_sha256"):
            actual_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if actual_sha != manifest["md_sha256"]:
                problems.append(f"{mpath.name}：{mdp.name} 与 manifest 视图摘要不一致（.md 被手改或过期，请重跑 sprint-render）")
    prompts_dir = sprints_dir / "handoffs" / "prompts"
    for unit, block in manifest.get("blocks", {}).items():
        pp = prompts_dir / f"{stem}-{unit}.md"
        ptext = read_text(pp) if pp.is_file() else None
        if ptext is None:
            problems.append(f"{mpath.name}：缺少任务卡 {unit} 的 prompt 文件（{pp}，请重跑 sprint-render）")
        elif ptext != block:
            problems.append(f"{mpath.name}：prompt {pp.name} 与 manifest.blocks[{unit}] 不一致（被手改或过期，请重跑 sprint-render）")
    known_repos = load_repo_ids(root)
    if known_repos is not None:
        for entry in manifest.get("assignments") or []:
            if entry.get("repo") not in known_repos:
                problems.append(f"{mpath.name}：assignments 中仓库「{entry.get('repo')}」未在 repos.json 注册")
    return problems


def check_sprint_headers(root: Path) -> list[str]:
    problems: list[str] = []
    for mpath in iter_sprint_manifest_files(root):
        _manifest, err = load_sprint_manifest(mpath)
        if err:
            problems.append(f"Sprint manifest：{err}")
        elif _manifest is not None:
            problems.extend(check_manifest_views_problems(_manifest, mpath, root))
    for path, stem, meta, _items in scan_sprints(root):
        if (path.parent / f"{stem}.json").exists():
            continue  # 有 manifest 的 Sprint 不检查 Markdown 文件头
        problems.extend(sprint_header_problems(stem + ".md", meta))
    return problems


def check_sprint_consistency(root: Path, data: dict) -> list[str]:
    """Backlog 与 Sprint 的尺码（S/M/L）/存在性对账。"""
    index = {}
    for _, item in iter_items(data):
        if item.get("id"):
            index[item["id"]] = item
    problems: list[str] = []
    for path, _stem, _meta, items in scan_sprints(root):
        for ident, size in items:
            item = index.get(ident)
            if item is None:
                problems.append(f"{path.name} 引用了 {ident}，但 backlog.json 里没有这个条目")
            elif size is not None and size != item.get("size"):
                problems.append(
                    f"{path.name} 写 {ident} = {size}，backlog.json 是 {item.get('size')}"
                )
    return problems


# ── 回填文件（.done.json）──────────────────────────────────────────────────────
def done_stem(name: str) -> str:
    return name[: -len(DONE_SUFFIX)] if name.endswith(DONE_SUFFIX) else name


def legacy_done_files(root: Path):
    """旧格式 YAML 回填（含归档）。脚本不再解析 YAML，只检测出来提示 agent 一次性转写。"""
    for rel in SPRINT_DIRS:
        for sub in ("", "archive"):
            directory = root / rel / sub if sub else root / rel
            if not directory.is_dir():
                continue
            try:
                entries = sorted(directory.iterdir())
            except Exception:
                continue
            for path in entries:
                if path.name.endswith(LEGACY_DONE_SUFFIXES):
                    yield path


def parse_done(text: str) -> dict:
    """回填文件是 JSON 对象：completed / moved_next 为 ID 数组，feedback 为对象数组。"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）") from None
    if not isinstance(data, dict):
        raise ValueError("回填必须是 JSON 对象")
    result: dict = {}
    for key in ("completed", "moved_next", "feedback"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise ValueError(f"{key} 必须是数组")
        result[key] = value
    return result


def inspect_done(path: Path, known: set[str]) -> list[str]:
    text = read_text(path)
    if text is None:
        return [f"{path.name} 读不出来（编码或权限）"]
    try:
        done = parse_done(text)
    except ValueError as exc:
        return [f"{path.name} {exc}"]
    problems: list[str] = []
    if not done["completed"] and not done["moved_next"]:
        problems.append(f"{path.name} 的 completed 与 moved_next 都空，回填至少要有一个非空数组")
    for key in ("completed", "moved_next"):
        seen = set()
        for ident in done[key]:
            if not isinstance(ident, str):
                problems.append(f"{path.name} 的 {key} 含非字符串 ID")
                continue
            if ident in seen:
                problems.append(f"{path.name} 的 {key} 里 {ident} 重复")
            seen.add(ident)
            if ident not in known:
                problems.append(f"{path.name} 的 {key} 引用 {ident}，backlog.json 里没有这个条目")
    completed_ids = {i for i in done["completed"] if isinstance(i, str)}
    moved_ids = {i for i in done["moved_next"] if isinstance(i, str)}
    for ident in sorted(completed_ids & moved_ids):
        problems.append(f"{path.name} 的 {ident} 同时在 completed 与 moved_next（逻辑矛盾）")
    for entry in done["feedback"]:
        if not isinstance(entry, dict):
            problems.append(f"{path.name} 的 feedback 含非对象条目")
            continue
        kind = entry.get("type", "")
        if kind and kind not in FEEDBACK_TYPES:
            problems.append(f"{path.name} 的 feedback type「{kind}」不在 {' / '.join(FEEDBACK_TYPES)} 内")
        ident = entry.get("item", "")
        if ident and ident not in known:
            problems.append(f"{path.name} 的 feedback 关联 {ident}，backlog.json 里没有这个条目")
    return problems


def check_done_files(root: Path, data: dict) -> list[str]:
    known = {item["id"] for _phase, item in iter_items(data) if item.get("id")}
    problems: list[str] = []
    for path in iter_done_files(root):
        problems.extend(inspect_done(path, known))
    return problems


# ── 回执文件（sprints/receipts/{序号}/{unit}.receipt.json）────────────────────
def validate_receipt(payload: object) -> tuple[list[str], list[str]]:
    """校验单份回执结构：必填 6 键 + 可选 3 键，未知键报 warning（不阻断）。"""
    if not isinstance(payload, dict):
        return ["回执必须是 JSON 对象"], []
    errors: list[str] = []
    warnings: list[str] = []

    sprint = payload.get("sprint")
    if not isinstance(sprint, str) or not sprint.strip():
        errors.append("sprint 必须是非空字符串")

    repo = payload.get("repo")
    if not isinstance(repo, str) or not repo.strip():
        errors.append("repo 必须是非空字符串")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        errors.append("items 必须是非空条目 ID 数组")
    else:
        seen_items: set[str] = set()
        for entry in items:
            if not is_item_id(entry):
                errors.append(f"items 含非法条目 ID：{entry!r}（T-/F-/C-/B- + 3~4 位数字）")
            elif entry in seen_items:
                errors.append(f"items 含重复条目 ID：{entry}")
            else:
                seen_items.add(entry)

    result = payload.get("result")
    if result not in RECEIPT_RESULTS:
        errors.append(f"result 必须是 {'/'.join(RECEIPT_RESULTS)}，当前是 {result!r}")

    summary = payload.get("summary")
    if not isinstance(summary, str):
        errors.append("summary 必须是字符串")
    elif not summary.strip():
        warnings.append("summary 为空")

    changed_files = payload.get("changed_files")
    if not isinstance(changed_files, list) or any(not isinstance(entry, str) for entry in changed_files):
        errors.append("changed_files 必须是字符串数组")

    for opt_str in ("checks", "contract_changed"):
        val = payload.get(opt_str)
        if val is not None and not isinstance(val, str):
            errors.append(f"{opt_str} 必须是字符串")

    feedback = payload.get("feedback")
    if feedback is not None:
        if not isinstance(feedback, list):
            errors.append("feedback 必须是对象数组")
        else:
            for idx, entry in enumerate(feedback, start=1):
                if not isinstance(entry, dict):
                    errors.append(f"feedback[{idx}] 必须是对象")
                    continue
                fb_item = entry.get("item")
                if not isinstance(fb_item, str) or not fb_item.strip():
                    errors.append(f"feedback[{idx}] 的 item 必须是非空字符串")
                fb_type = entry.get("type")
                if fb_type not in FEEDBACK_TYPES:
                    errors.append(f"feedback[{idx}] 的 type「{fb_type}」不在 {'/'.join(FEEDBACK_TYPES)}")
                fb_note = entry.get("note")
                if not isinstance(fb_note, str):
                    errors.append(f"feedback[{idx}] 的 note 必须是字符串")

    extra = sorted(key for key in payload if key not in RECEIPT_ALLOWED)
    if extra:
        warnings.append(f"含未识别键：{', '.join(extra)}")
    return errors, warnings


def build_sprint_task_maps(root: Path) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    by_stem: dict[str, set[str]] = {}
    by_seq: dict[str, set[str]] = {}
    for _path, stem, _meta, items in scan_sprints(root):
        ids = {ident for ident, _size in items}
        by_stem[stem] = ids
        seq = sprint_number(stem)
        if seq:
            by_seq[seq] = ids
    return by_stem, by_seq


def _match_sprint_ids(
    path: Path,
    sprint_ref: object,
    by_stem: dict[str, set[str]],
    by_seq: dict[str, set[str]],
) -> set[str] | None:
    if isinstance(sprint_ref, str):
        ref = sprint_ref.strip()
        if ref in by_stem:
            return by_stem[ref]
        if ref in by_seq:
            return by_seq[ref]
        seq = sprint_number(ref)
        if seq and seq in by_seq:
            return by_seq[seq]
    if path.parent.parent.name == "receipts" and path.parent.name in by_seq:
        return by_seq[path.parent.name]
    return None


def inspect_receipt(
    path: Path,
    known_items: set[str] | None,
    by_stem: dict[str, set[str]],
    by_seq: dict[str, set[str]],
    known_repos: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    text = read_text(path)
    if text is None:
        return [f"{path.name} 读不出来（编码或权限）"], []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return [f"{path.name} 不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）"], []

    raw_errors, raw_warnings = validate_receipt(payload)
    errors = [f"{path.name} {line}" for line in raw_errors]
    warnings = [f"{path.name} {line}" for line in raw_warnings]
    if not isinstance(payload, dict):
        return errors, warnings

    items = payload.get("items")
    result = payload.get("result")
    task_ids = _match_sprint_ids(path, payload.get("sprint"), by_stem, by_seq)
    # 回执 sprint 归属严格核对：不允许写错 sprint 字段后静默回退到目录序号计票
    sprint_ref = str(payload.get("sprint") or "").strip()
    in_receipts_dir = path.parent.parent.name == "receipts" and bool(path.parent.name)
    dir_seq = path.parent.name if in_receipts_dir else ""
    ref_matches_dir = True
    if sprint_ref:
        ref_seq = sprint_number(sprint_ref) if not sprint_ref.isdigit() else sprint_ref.zfill(3)
        if sprint_ref in by_stem:
            ref_seq = sprint_number(sprint_ref)
        elif not (sprint_ref.isdigit() and by_seq and sprint_ref.zfill(3) in by_seq):
            errors.append(f"{path.name} 的 sprint 字段「{sprint_ref}」无法匹配任何已知的 Sprint 主名")
            ref_matches_dir = False
        if ref_seq and dir_seq and dir_seq.isdigit() and int(ref_seq) != int(dir_seq):
            errors.append(
                f"{path.name} 的 sprint 字段「{sprint_ref}」（第 {ref_seq} 轮）与所在回执目录 receipts/{dir_seq} 不一致"
            )
            ref_matches_dir = False
    if in_receipts_dir and dir_seq in by_seq and ref_matches_dir:
        task_ids = by_seq[dir_seq]
    elif in_receipts_dir and not ref_matches_dir:
        task_ids = None
    if isinstance(items, list):
        for entry in items:
            if not isinstance(entry, str):
                continue
            if known_items is not None and entry not in known_items:
                errors.append(f"{path.name} 的 items 引用 {entry}，backlog.json 里没有这个条目")
            if task_ids is not None and entry not in task_ids:
                if result == "completed":
                    errors.append(f"{path.name}（completed）的 items 含不在 Sprint 任务清单中的 {entry}")
                else:
                    warnings.append(f"{path.name} 的 items 含不在 Sprint 任务清单中的 {entry}")

    feedback = payload.get("feedback")
    if isinstance(feedback, list) and known_items is not None:
        for entry in feedback:
            if not isinstance(entry, dict):
                continue
            fb_item = entry.get("item")
            if isinstance(fb_item, str) and fb_item and fb_item not in known_items:
                errors.append(f"{path.name} 的 feedback 关联 {fb_item}，backlog.json 里没有这个条目")

    repo = payload.get("repo")
    if known_repos is not None and isinstance(repo, str) and repo.strip() and repo not in known_repos:
        warnings.append(f"{path.name} 的 repo「{repo}」未在 repos.json 注册")

    return errors, warnings


def check_receipt_files(root: Path, data: dict | None) -> tuple[list[str], list[str]]:
    known_items = {item["id"] for _phase, item in iter_items(data) if item.get("id")} if data is not None else None
    by_stem, by_seq = build_sprint_task_maps(root)
    known_repos = load_repo_ids(root)
    errors: list[str] = []
    warnings: list[str] = []
    for path in iter_receipt_files(root):
        rec_errors, rec_warnings = inspect_receipt(path, known_items, by_stem, by_seq, known_repos)
        errors.extend(rec_errors)
        warnings.extend(rec_warnings)
    return errors, warnings


# ── hook 入口 ───────────────────────────────────────────────────────────────
def payload_root(payload: dict) -> Path:
    raw = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        return Path(raw)
    except Exception:
        return Path.cwd()


def hook_post_write() -> None:
    payload = read_stdin_json()
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    raw = tool_input.get("file_path") or tool_input.get("filePath") or tool_input.get("path") or ""
    raw = str(raw)
    if not raw:
        return
    root = payload_root(payload)
    path = Path(raw) if os.path.isabs(raw) else root / raw

    if path.name == BACKLOG_JSON:
        invalidate_age_cache(root_of(path))
        handle_json_write(path)
    elif path.name in SIDE_FILES:
        handle_side_write(path)
    elif path.name.endswith(RECEIPT_SUFFIX):
        handle_receipt_write(path, hub_root_for_file(path, root))
    elif path.name.endswith(DONE_SUFFIX):
        handle_done_write(path, hub_root_for_file(path, root))
    elif path.name.endswith(LEGACY_DONE_SUFFIXES):
        emit_context(
            "PostToolUse",
            f"[agile] {path.name} 是旧格式 YAML 回填：请转写为 .done.json"
            "（completed / moved_next / feedback 等价 JSON，含归档；脚本不再解析 YAML）。",
        )
    elif (
        path.suffix == ".md"
        and path.name.startswith("sprint-")
        and path.parent.name == "prompts"
        and path.parent.parent.name == "handoffs"
    ):
        handle_prompt_write(path)
    elif path.suffix == ".md" and path.name.startswith("sprint-") and path.parent.name == "sprints":
        base = path.parent.parent
        invalidate_age_cache(base.parent if base.name == DOCS_DIR else base)
        handle_sprint_write(path)
    elif is_sprint_manifest_name(path.name) and path.parent.name == "sprints":
        handle_manifest_write(path)


def hub_root_for_file(path: Path, fallback: Path) -> Path:
    """从被写文件路径反推中枢根（向上找含 agile-docs 目录的祖先），找不到退回会话 cwd。

    跨仓执行 Agent 常在子仓 cwd 工作，往中枢绝对路径写回执时不能用会话 cwd 当根。
    """
    try:
        resolved = path.resolve()
    except Exception:
        resolved = path
    for cur in resolved.parents:
        if (cur / DOCS_DIR).is_dir():
            return cur
    parts = list(resolved.parts)
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "sprints":
            return Path(*parts[:idx]) if idx > 0 else Path(parts[0])
    return fallback


def handle_prompt_write(prompt_path: Path) -> None:
    """写/改 prompts/sprint-*.md 后，与对应 manifest.blocks[unit] 核对（不解析正文）。"""
    sprints_dir = prompt_path.parent.parent.parent
    try:
        candidates = sorted(sprints_dir.glob("sprint-*.json"))
    except OSError:
        return
    text = read_text(prompt_path)
    if text is None:
        return
    for mp in candidates:
        if not is_sprint_manifest_name(mp.name):
            continue
        manifest, _err = load_sprint_manifest(mp)
        if not manifest:
            continue
        prefix = f"{manifest['stem']}-"
        if prompt_path.name.startswith(prefix) and prompt_path.name.endswith(".md"):
            unit = prompt_path.name[len(prefix):-3]
            expected = manifest["blocks"].get(unit)
            if expected is None:
                emit_context(
                    "PostToolUse",
                    f"[agile] {prompt_path.name} 不属于 manifest {mp.name} 中任何当前任务卡（可能是重渲前的残留 prompt）。\n"
                    "  请确认下游拿到的是最新卡；重跑 sprint-render（overwrite:true）会自动清理旧 unit 的 prompt。",
                )
            elif text != expected:
                emit_context(
                    "PostToolUse",
                    f"[agile] {prompt_path.name} 与 manifest.blocks[{unit}] 不一致（prompt 被手改或过期）。\n"
                    "  卡正文真源在 manifest；如需改卡请改 spec 后重跑 sprint-render（overwrite:true），下游执行请用重新生成的 prompt。",
                )
            return


def handle_manifest_write(manifest_path: Path) -> None:
    """PostToolUse 对 manifest JSON 本身做结构校验（Write/Edit 直改 manifest 不合法即拦截）。"""
    _manifest, err = load_sprint_manifest(manifest_path)
    if err:
        emit_block(
            f"[agile] Sprint manifest 不合规：{err}\n"
            "  manifest 是 JSON 真源；建议用 sprint-render / sprint-set-status 受控写入，字段见 sprint-schema.yaml 的 manifest 段。"
        )
        return
    root = hub_root_for_file(manifest_path, manifest_path.parent)
    view_problems = check_manifest_views_problems(_manifest, manifest_path, root, check_md=False)
    if view_problems:
        listed = "\n".join("  · " + line for line in view_problems)
        emit_context(
            "PostToolUse",
            f"[agile] manifest 与派生文件存在不一致（{len(view_problems)} 处）：\n{listed}\n"
            "  若修改了卡正文或 items，请用 sprint-render（overwrite:true）重新生成以保持 manifest / .md / prompt 同源。",
        )


def handle_json_write(json_path: Path) -> None:
    text = read_text(json_path)
    if text is None:
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        emit_block(
            "[agile] backlog.json 不是合法 JSON，本文件必须机器可读。\n"
            f"  第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}\n"
            "  常见原因：写了注释、结尾多了逗号、用了中文引号、字符串里没转义换行。"
        )
        return
    if not isinstance(data, dict):
        emit_block("[agile] backlog.json 顶层必须是对象。")
        return

    errors, warnings = validate(data)
    if errors:
        listed = "\n".join("  · " + line for line in errors)
        emit_block(
            f"[agile] backlog.json 结构不合规（{len(errors)} 处）：\n{listed}\n"
            "  字段说明见 agile-backlog/references/backlog-rules.md。"
        )
        return

    proj_root = root_of(json_path)
    notes = list(warnings)
    notes.extend(check_sprint_consistency(proj_root, data))
    notes.extend(check_backlog_cross_refs(proj_root, data))
    notes.extend(check_backlog_repos(proj_root, data))
    if notes:
        listed = "\n".join("  · " + line for line in notes)
        emit_context(
            "PostToolUse",
            f"[agile] backlog.json 已通过结构校验，另有 {len(notes)} 处待处理：\n{listed}",
        )


def handle_side_write(side_path: Path) -> None:
    """risks / releases / decisions / repos 写后校验：结构错 block，引用/废弃提示。"""
    label = side_path.name
    text = read_text(side_path)
    if text is None:
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        emit_block(
            f"[agile] {label} 不是合法 JSON，本文件必须机器可读。\n"
            f"  第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}\n"
            "  常见原因：写了注释、结尾多了逗号、用了中文引号、字符串里没转义换行。"
        )
        return
    if not isinstance(data, dict):
        emit_block(f"[agile] {label} 顶层必须是对象。")
        return
    errors, warnings = SIDE_VALIDATORS[label](data, date.today())
    if errors:
        listed = "\n".join("  · " + line for line in errors)
        emit_block(
            f"[agile] {label} 结构不合规（{len(errors)} 处）：\n{listed}\n"
            "  字段说明见 agile-backlog/references/ 下对应 rules 文件。"
        )
        return
    proj_root = root_of(side_path)
    notes = list(warnings)
    backlog = load_json(proj_root / DOCS_DIR / BACKLOG_JSON)
    notes.extend(check_side_refs(proj_root, backlog, label))
    if notes:
        listed = "\n".join("  · " + line for line in notes)
        emit_context(
            "PostToolUse",
            f"[agile] {label} 已通过结构校验，另有 {len(notes)} 处待处理：\n{listed}",
        )


def handle_receipt_write(receipt_path: Path, root: Path) -> None:
    """回执允许分次写，只用 additionalContext 提示，永不 block。"""
    backlog = load_json(root / DOCS_DIR / BACKLOG_JSON)
    known_items = {item["id"] for _phase, item in iter_items(backlog) if item.get("id")} if backlog is not None else None
    by_stem, by_seq = build_sprint_task_maps(root)
    known_repos = load_repo_ids(root)
    errors, warnings = inspect_receipt(receipt_path, known_items, by_stem, by_seq, known_repos)
    notes = errors + warnings
    if not notes:
        return
    listed = "\n".join("  · " + line for line in notes)
    emit_context(
        "PostToolUse",
        f"[agile] 回执文件 {receipt_path.name} 有 {len(notes)} 处待处理：\n{listed}",
    )


def handle_done_write(done_path: Path, root: Path) -> None:
    """回填写完立刻校验内容（additionalContext 提示，不 block）。"""
    json_path = root / DOCS_DIR / BACKLOG_JSON
    if not json_path.exists():
        return
    data = load_json(json_path)
    if data is None:
        return
    known = {item["id"] for _phase, item in iter_items(data) if item.get("id")}
    problems = inspect_done(done_path, known)
    if not problems:
        return
    listed = "\n".join("  · " + line for line in problems)
    emit_context(
        "PostToolUse",
        f"[agile] 回填文件 {done_path.name} 有 {len(problems)} 处问题：\n{listed}\n"
        "  口径见 sprint-schema.yaml 的 done_file 段。",
    )


def handle_sprint_write(sprint_path: Path) -> None:
    text = read_text(sprint_path)
    if text is None:
        return
    manifest_path = sprint_path.parent / f"{sprint_path.stem}.json"
    if manifest_path.exists():
        # 有 manifest 的 Sprint：MD 只是视图，不解析其头部做校验，只在偏离真源时给提醒
        manifest, err = load_sprint_manifest(manifest_path)
        if err:
            emit_context("PostToolUse", f"[agile] 对应 manifest 有问题（状态与校验以 JSON 为准）：{err}")
            return
        actual_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if manifest.get("md_sha256") and actual_sha != manifest["md_sha256"]:
            emit_context(
                "PostToolUse",
                f"[agile] {sprint_path.name} 与真源 {manifest_path.name} 渲染结果不一致。\n"
                f"  状态、任务清单与跨仓承接只读 manifest（JSON），直接改 .md 不会生效也不影响校验；"
                f"如需改状态请跑 agile.py sprint-set-status <序号或主名> <planned|closed>，改卡内容请重跑 sprint-render。",
            )
        return
    problems = sprint_header_problems(sprint_path.name, parse_sprint_meta(text))
    if not problems:
        return
    listed = "\n".join("  · " + line for line in problems)
    emit_context(
        "PostToolUse",
        f"[agile] Sprint 文件头状态行有问题：\n{listed}\n"
        f"  合法值：{SPRINT_STATUS_HELP}，见 sprint-schema.yaml 的 sprint_file.status。",
    )


def pending_backfills(root: Path) -> list[str]:
    return [done_stem(p.name) for p in iter_done_files(root)]


def active_sprints(root: Path) -> list[tuple[str, dict]]:
    return [
        (stem, meta)
        for _p, stem, meta, _items in scan_sprints(root)
        if sprint_status(meta) != "closed"
    ]


def detect_stage(root: Path) -> str:
    """当前处在流程的哪一步。顺序即优先级。"""
    docs = root / DOCS_DIR
    if not docs.is_dir():
        return ""
    if (docs / STRATEGY_CONFLICT).exists():
        return "conflict"
    if pending_backfills(root):
        return "backfill"

    has_vision = (docs / "VISION.md").exists()
    has_arch = (docs / "ARCHITECTURE.md").exists()
    has_adr = (docs / ADR_MD).exists()
    json_path = docs / BACKLOG_JSON
    data = load_json(json_path) if json_path.exists() else None
    has_todo = data is not None and any(
        item.get("status") == TODO_STATUS for _phase, item in iter_items(data)
    )

    if active_sprints(root):
        return "active"
    if has_todo:
        return "sprint"
    if not has_vision:
        return "init"
    if not (has_arch and has_adr):
        return "architecture"
    return "backlog"


def parse_briefs(text: str) -> dict[str, str]:
    """解析 `[agile-brief:阶段]` 块。用 startswith 行扫描，不用正则。"""
    briefs: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[agile-brief:") and line.endswith("]"):
            current = line[len("[agile-brief:") : -1].strip()
            buffer = []
        elif line.startswith("[/agile-brief:"):
            if current:
                body = "\n".join(buffer).strip()
                if body:
                    briefs[current] = body
            current = None
            buffer = []
        elif current is not None:
            buffer.append(raw.rstrip())
    return briefs


def load_briefs() -> dict[str, str]:
    text = read_text(PLUGIN_ROOT / BRIEF_REL)
    return parse_briefs(text) if text else {}


# ── 长期待办当日快照（日缓存，只省重复计算、不改任何口径） ──────────────────────
def age_cache_path(root: Path) -> Path:
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"agile-age-{digest}.json"


def age_fingerprint(root: Path) -> list[list] | None:
    files: list[list] = []
    json_path = root / DOCS_DIR / BACKLOG_JSON
    try:
        stat = json_path.stat()
    except OSError:
        return None
    files.append([BACKLOG_JSON, stat.st_mtime_ns, stat.st_size])
    for path in iter_sprint_files(root):
        try:
            stat = path.stat()
        except OSError:
            continue
        files.append([path.relative_to(root).as_posix(), stat.st_mtime_ns, stat.st_size])
    return files


def load_age_cache(root: Path, today: date, fingerprint: list) -> dict | None:
    try:
        raw = json.loads(age_cache_path(root).read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict) or raw.get("version") != AGE_CACHE_VERSION:
        return None
    if raw.get("day") != today.isoformat() or raw.get("fingerprint") != fingerprint:
        return None
    summary = raw.get("summary")
    items = raw.get("notice_items")
    due_count = raw.get("due_count")
    if not isinstance(summary, list) or not all(isinstance(line, str) for line in summary):
        return None
    if not isinstance(items, list) or not all(isinstance(line, str) for line in items):
        return None
    if not is_int(due_count) or due_count < 0:
        return None
    return {"summary": summary, "due_count": due_count, "notice_items": items}


def save_age_cache(root: Path, today: date, fingerprint: list, payload: dict) -> None:
    target = age_cache_path(root)
    scratch = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        body = {"version": AGE_CACHE_VERSION, "day": today.isoformat(),
                "fingerprint": fingerprint, **payload}
        scratch.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        os.replace(scratch, target)
    except Exception:
        try:
            scratch.unlink()
        except OSError:
            pass


def invalidate_age_cache(root: Path) -> None:
    try:
        age_cache_path(root).unlink()
    except OSError:
        pass


def render_notice_items(due: list[dict]) -> list[str]:
    lines = []
    for row in due[:3]:
        history = "曾纳入 Sprint" if row["ever_planned"] else "从未纳入 Sprint"
        lines.append(f"- {row['id']} {row['title']}｜{row['priority']}｜立项 {row['age']} 天｜{history}")
    return lines


def age_snapshot(root: Path, today: date) -> dict | None:
    fingerprint = age_fingerprint(root)
    if fingerprint is None:
        return None
    cached = load_age_cache(root, today, fingerprint)
    if cached is not None:
        return cached
    data = load_json(root / DOCS_DIR / BACKLOG_JSON)
    if data is None:
        return None
    report = collect_backlog_age(data, scan_sprints(root), today)
    payload = {
        "summary": backlog_age_summary(report),
        "due_count": len(report["due"]),
        "notice_items": render_notice_items(report["due"]),
    }
    save_age_cache(root, today, fingerprint, payload)
    return payload


def build_state_block(root: Path, notify_review: bool = False) -> str:
    snapshot = age_snapshot(root, date.today())
    parts = describe_state(root, snapshot)
    body = "｜".join(parts) if parts else "agile-docs/ 已存在"
    stage = detect_stage(root)
    briefs = load_briefs()
    brief = briefs.get(stage, "") if stage else ""
    if not brief:
        brief = f"阶段说明缺失（{BRIEF_REL} 里没有 [{stage or '?'}] 块），按 `using-agile` 自行判断该走哪一步。"
    lines = ["<agile-state>", body, brief]
    if notify_review:
        notice = claim_review_notice(root, briefs, snapshot)
        if notice:
            lines.append(notice)
    lines.extend([ROUTING_LINE, "</agile-state>"])
    return "\n".join(lines)


def describe_state(root: Path, snapshot: dict | None = None) -> list[str]:
    """Sprint / 回填 / Backlog / ADR / 仓库 / 风险 / 发布 / 决策的一行式摘要。"""
    docs = root / DOCS_DIR
    json_path = docs / BACKLOG_JSON
    parts: list[str] = []

    sprints = scan_sprints(root)
    if sprints:
        _path, stem, meta, _items = sprints[-1]
        seq = sprint_number(stem) or stem
        bits = [f"Sprint {seq}", SPRINT_LABELS[sprint_status(meta)]]
        if meta.get("周期"):
            bits.append("(" + meta["周期"] + ")")
        parts.append(" ".join(bits))

    pending = pending_backfills(root)
    if pending:
        names = sorted(pending)
        shown = "、".join(names[:3]) + (" 等" if len(names) > 3 else "")
        parts.append(f"待回填 {len(pending)} 个（{shown}）")

    legacy = list(legacy_done_files(root))
    if legacy:
        parts.append(f"旧格式回填 {len(legacy)} 个待转写 .done.json")

    data = load_json(json_path) if json_path.exists() else None
    if data is not None:
        stats = compute_stats(data)
        parts.append(
            f"Backlog {stats['total']} 条（待开发 {stats['todo']}，阻塞 {stats['blocked']}，"
            f"已后置 {stats['deferred']}，已确认 {stats['confirmed']}）"
        )
        if snapshot:
            parts.extend(snapshot["summary"])

    adr_text = read_text(docs / ADR_MD)
    if adr_text:
        counts = adr_counts(parse_adr_entries(adr_text))
        if counts["total"]:
            parts.append(
                f"ADR {counts['total']} 条（Accepted {counts['Accepted']} / "
                f"Superseded {counts['Superseded']} / Proposed {counts['Proposed']}）"
            )

    repos = load_json(docs / REPOS_JSON) if (docs / REPOS_JSON).exists() else None
    if isinstance(repos, dict):
        rows = [row for row in (repos.get("repos") or []) if isinstance(row, dict)]
        parts.append(f"仓库 {len(rows)} 个")

    risks = load_json(docs / RISKS_JSON) if (docs / RISKS_JSON).exists() else None
    if isinstance(risks, dict):
        rows = [row for row in (risks.get("risks") or []) if isinstance(row, dict)]
        active = sum(1 for row in rows if row.get("status") == RISK_STATUSES[0])
        parts.append(f"风险 {active} 活跃 / 共 {len(rows)}")
    releases = load_json(docs / RELEASES_JSON) if (docs / RELEASES_JSON).exists() else None
    if isinstance(releases, dict):
        rows = [row for row in (releases.get("releases") or []) if isinstance(row, dict)]
        planned = sum(1 for row in rows if row.get("status") == RELEASE_STATUSES[0])
        parts.append(f"发布 {planned} 规划中 / 共 {len(rows)}")
    decisions = load_json(docs / DECISIONS_JSON) if (docs / DECISIONS_JSON).exists() else None
    if isinstance(decisions, dict):
        parts.append(f"决策 {len(decisions.get('decisions') or [])} 条")

    return parts


def hook_session() -> None:
    payload = read_stdin_json()
    root = payload_root(payload)
    if not (root / DOCS_DIR).is_dir():
        return
    emit_context("SessionStart", build_state_block(root))


# ── 本轮 triage（UserPromptSubmit） ─────────────────────────────────────────
SKIP_KEYWORD = "no-agile"

PLANNING_SIGNALS = (
    "规划", "路线图", "roadmap", "backlog", "sprint", "迭代", "待办",
    "用户故事", "优先级", "拆解", "里程碑", "mvp", "敏捷", "adr",
)

ROUTING_LINE = "纯执行任务（写码 / 修 bug / 查日志）直接做；动规划先读上面点到的那个技能。"


def hint_marker(root: Path, session: str) -> Path:
    key = session or (str(root) + time.strftime("%Y-%m-%d"))
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"agile-hint-{digest}.marker"


def review_marker(root: Path) -> Path:
    key = str(root) + time.strftime("%Y-%m-%d")
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"agile-review-{digest}.marker"


def claim_day_marker(marker: Path) -> bool:
    """原子领取当日额度：O_CREAT|O_EXCL 由系统保证唯一，并发会话只有一个成功。"""
    try:
        fd = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except OSError:
        return False
    try:
        os.write(fd, b"1")
    except OSError:
        pass
    finally:
        os.close(fd)
    return True


def claim_review_notice(root: Path, briefs: dict[str, str], snapshot: dict | None) -> str:
    if not snapshot or not snapshot["due_count"]:
        return ""
    if not claim_day_marker(review_marker(root)):
        return ""

    brief = briefs.get("review", "")
    if not brief:
        brief = f"长期待办提醒说明缺失（{BRIEF_REL} 里没有 [review] 块），按 agile-backlog 的长期待办复核流程处理。"
    lines = ["<agile-review>", brief, "待复核条目（至多 3 条）："]
    lines.extend(snapshot["notice_items"])
    rest = snapshot["due_count"] - len(snapshot["notice_items"])
    if rest > 0:
        lines.append(f"其余 {rest} 条见 `agile.py review`")
    lines.append("</agile-review>")
    return "\n".join(lines)


def hook_prompt() -> None:
    payload = read_stdin_json()
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return
    lowered = prompt.lower()
    if SKIP_KEYWORD in lowered:
        return

    root = payload_root(payload)
    if (root / DOCS_DIR).is_dir():
        emit_context("UserPromptSubmit", build_state_block(root, notify_review=True))
        return

    hits = [word for word in PLANNING_SIGNALS if word in lowered]
    if not hits:
        return
    marker = hint_marker(root, str(payload.get("session_id") or ""))
    if marker.exists():
        return
    try:
        marker.write_text("1", encoding="utf-8")
    except Exception:
        return
    emit_context(
        "UserPromptSubmit",
        "<agile-hint>\n"
        f"这轮命中「{'/'.join(hits)}」。命中规划词 ≠ 要建套件：小体量（单需求、一次性拆解、"
        "小改动）直接答，不提本套件；体量到了（单轮 ≥3 个需求点，或多轮迭代/排期/里程碑，"
        "或存量项目要长期规划）只推荐一次「要不要初始化敏捷套件」、等用户拍板；明示要建才读 "
        "`using-agile` §4 走初始化（先问项目画像，不写任何文件）。\n"
        "</agile-hint>",
    )


# ── Sprint 历史与趋势（trend / report 的数据层） ─────────────────────────────
def iter_history_sprint_files(root: Path):
    """flat + archive/ 两层的 sprint-*.md，只给 trend / report 用。"""
    for rel in SPRINT_DIRS:
        for directory in (root / rel, root / rel / "archive"):
            if not directory.is_dir():
                continue
            try:
                entries = sorted(directory.iterdir())
            except Exception:
                continue
            for path in entries:
                if path.name.startswith("sprint-") and path.name.endswith(".md"):
                    yield path


def parse_status_suggestions(text: str) -> tuple[list[str], list[str]]:
    completed: list[str] = []
    moved: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue
        head, sep, tail = split_kv(stripped[2:].strip())
        if not sep or not is_item_id(head):
            continue
        if tail.startswith("已完成") or tail.startswith("completed"):
            completed.append(head)
        elif tail.startswith("移至"):
            moved.append(head)
    return completed, moved


def find_done_for(sprint_path: Path) -> Path | None:
    for suffix in (DONE_PROCESSED_SUFFIX, DONE_SUFFIX):
        candidate = sprint_path.with_name(sprint_path.stem + suffix)
        if candidate.exists():
            return candidate
    return None


def sprint_history(root: Path) -> list[dict]:
    rows: list[dict] = []
    for path in iter_history_sprint_files(root):
        text = read_text(path)
        if text is None:
            continue
        if sprint_status(parse_sprint_meta(text)) != "closed":
            continue
        done_path = find_done_for(path)
        done = None
        if done_path is not None:
            try:
                done = parse_done(read_text(done_path) or "")
            except ValueError:
                done = None
        if done is not None:
            completed, moved = list(done["completed"]), list(done["moved_next"])
            source = "done"
        else:
            completed, moved = parse_status_suggestions(text)
            source = "manual"
        rows.append({
            "stem": path.stem,
            "items": parse_sprint_items(text),
            "completed": completed,
            "moved_next": moved,
            "source": source,
        })
    rows.sort(key=lambda row: sprint_seq(row["stem"]))
    return rows


def render_trend_lines(root: Path, compact: bool = False) -> list[str]:
    """Sprint 趋势：承诺/完成条数（含 S/M/L 分布）、顺延与反复顺延。"""
    rows = sprint_history(root)
    if not rows:
        return ["没有已关闭的 Sprint，暂无趋势。"]
    lines: list[str] = [] if compact else [f"Sprint 趋势（已关闭 {len(rows)} 个）："]
    done_counts: list[int] = []
    moved_counts: dict[str, int] = {}
    for row in rows:
        committed = {ident: size for ident, size in row["items"]}
        done_ids = [ident for ident in row["completed"] if ident in committed]
        moved_ids = [ident for ident in row["moved_next"] if ident in committed]
        for ident in moved_ids:
            moved_counts[ident] = moved_counts.get(ident, 0) + 1
        done_counts.append(len(done_ids))
        size_counts: dict[str, int] = {size: 0 for size in SIZES}
        unmarked = 0
        for ident in done_ids:
            sz = committed[ident]
            if sz in SIZES:
                size_counts[sz] += 1
            else:
                unmarked += 1
        if unmarked:
            size_counts["未标"] = unmarked
        if not compact:
            lines.append(
                f"- {row['stem']}：承诺 {len(committed)} 条 / 完成 {len(done_ids)} 条"
                f"（{format_size_counts(size_counts)}），{len(moved_ids)} 顺延（{row['source']}）"
            )
    if done_counts:
        recent = done_counts[-3:]
        avg = sum(recent) / len(recent)
        lines.append(f"近 {len(recent)} 个 Sprint 平均完成 {avg:.1f} 条")
    repeated = sorted(ident for ident, count in moved_counts.items() if count >= 2)
    if repeated:
        lines.append(f"反复顺延（≥2 次，拆解/范围信号）：{'、'.join(repeated)}")
    return lines


def render_report_lines(root: Path) -> list[str]:
    """一页纸状态（stdout，不落文件）：战略/Backlog/风险/发布/决策/仓库/趋势。"""
    docs = root / DOCS_DIR
    parts: list[str] = ["agile 状态一页纸"]

    bits = [
        f"VISION {'✅' if (docs / 'VISION.md').exists() else '❌'}",
        f"ARCHITECTURE {'✅' if (docs / 'ARCHITECTURE.md').exists() else '❌'}",
    ]
    adr_text = read_text(docs / ADR_MD)
    if adr_text:
        counts = adr_counts(parse_adr_entries(adr_text))
        bits.append(
            f"ADR {counts['total']} 条（Accepted {counts['Accepted']} / "
            f"Superseded {counts['Superseded']} / Proposed {counts['Proposed']}）"
        )
    else:
        bits.append("ADR ❌")
    parts.append("- 战略：" + " / ".join(bits))

    vision_text = read_text(docs / "VISION.md")
    if vision_text:
        positioning = ""
        fallback = ""
        for line in vision_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("|"):
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if len(cells) >= 2 and cells[0] == "一句话定位" and cells[1]:
                    positioning = cells[1]
                    break
                continue
            if stripped.startswith(">"):
                meta_body = stripped[1:].strip()
                if meta_body.startswith((BASELINE_DATE_KEY, "基线来源")):
                    continue
                if not fallback:
                    fallback = meta_body
                continue
            if not fallback:
                fallback = stripped
        chosen = positioning or fallback
        if chosen:
            parts.append("- 定位：" + chosen[:40] + ("…" if len(chosen) > 40 else ""))

    sprints = scan_sprints(root)
    if sprints:
        _path, stem, meta, _items = sprints[-1]
        parts.append(f"- Sprint：{stem} {SPRINT_LABELS[sprint_status(meta)]}")
    pending = pending_backfills(root)
    if pending:
        parts.append(f"- 待回填：{len(pending)} 个")

    data, problem = read_backlog(docs / BACKLOG_JSON)
    if data is not None:
        stats = compute_stats(data)
        parts.append(
            f"- Backlog：{stats['total']} 条（{format_size_counts(stats['by_size'])}；"
            f"待开发 {stats['todo']}，阻塞 {stats['blocked']}，已后置 {stats['deferred']}，已确认 {stats['confirmed']}）"
        )
        for line in backlog_age_summary(collect_backlog_age(data, sprints, date.today())):
            parts.append("  " + line)
    else:
        parts.append(f"- Backlog：{problem}")

    for line in render_side_lines(root):
        parts.append(line)
    decisions = load_json(docs / DECISIONS_JSON) if (docs / DECISIONS_JSON).exists() else None
    if isinstance(decisions, dict):
        recent = [row for row in (decisions.get("decisions") or []) if isinstance(row, dict)][-3:]
        for row in recent:
            parts.append(f"  最近：{row.get('id')} {row.get('decision')}（{row.get('outcome')}）")

    for line in render_trend_lines(root, compact=True):
        parts.append("- " + line)
    return parts


# ── Git 助手（仅 drift 与 close 调用，argv 列表、无 shell） ────────────────────
def resolve_repo_path(root: Path, raw_path: str) -> Path:
    return Path(raw_path) if os.path.isabs(raw_path) else (root / raw_path)


def run_git(repo_path: Path, git_args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_path), *git_args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def _git_repo_accessible(repo_path: Path) -> bool:
    if not repo_path.is_dir():
        return False
    try:
        res = run_git(repo_path, ["rev-parse", "--git-dir"])
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ── 受控写入子命令（先校验后落盘，Python 直写不走 shell 转义）────────────────────
OFFICIAL_WRITE_CMDS = ("sprint-render", "sprint-set-status", "backlog-patch")


def _load_json_input(args: list[str]) -> tuple[dict | None, Path, str]:
    """解析 `--input <path>` / `--root <dir>`；未给 `--input` 时从 stdin 读 JSON。"""
    root_arg: str | None = None
    input_path: str | None = None
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg in ("--input", "--root"):
            if idx + 1 >= len(args):
                return None, Path.cwd(), f"{arg} 需要参数"
            if arg == "--input":
                input_path = args[idx + 1]
            else:
                root_arg = args[idx + 1]
            idx += 2
            continue
        return None, Path.cwd(), f"未知参数 {arg}（支持 --input <JSON文件> --root <中枢根>）"
    root = Path(root_arg).resolve() if root_arg else Path.cwd().resolve()
    if input_path:
        raw = read_text(Path(input_path))
        if raw is None:
            return None, root, f"读不出输入文件 {input_path}"
    else:
        try:
            raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        except Exception as exc:
            return None, root, f"读取 stdin 失败：{exc}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, root, f"输入不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）"
    if not isinstance(data, dict):
        return None, root, "输入 JSON 顶层必须是对象"
    return data, root, ""


def _emit_json_result(ok: bool, **fields) -> int:
    payload: dict = {"ok": ok}
    payload.update(fields)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def _as_lines(value) -> list[str]:
    """字符串或字符串数组 → 非空行数组。"""
    if value is None:
        return []
    raw = value if isinstance(value, list) else [value]
    out: list[str] = []
    for entry in raw:
        for line in str(entry).splitlines():
            line = line.strip()
            while line.startswith("- "):
                line = line[2:].strip()
            if line:
                out.append(line)
    return out


def _has_item_id_list_line(text: str) -> list[str]:
    """找出 strip 后以 `- <条目ID>` 起行的违规行（卡正文禁用）。"""
    bad: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue
        parts = stripped[2:].strip().split(None, 1)
        if parts and is_item_id(parts[0]):
            bad.append(stripped[:80])
    return bad


def _normalize_block(text: str) -> str:
    """卡块末尾恰好一个换行；提示词文件与 Sprint 切片共用此口径，保证逐字相等。"""
    return text.strip("\n") + "\n"


def slice_sprint_card_prompts(sprint_text: str) -> dict[str, str]:
    """按 `### 任务卡：{unit}（...）` 切出各卡正文（末尾恰好一个 \\n），与 prompt 文件逐字一致。"""
    lines = sprint_text.splitlines(keepends=True)
    starts: list[tuple[str, int]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("### 任务卡："):
            rest = stripped[len("### 任务卡："):]
            unit = rest.split("（", 1)[0].split("(", 1)[0].strip()
            starts.append((unit, idx))
    result: dict[str, str] = {}
    for pos, (unit, begin) in enumerate(starts):
        end = starts[pos + 1][1] if pos + 1 < len(starts) else len(lines)
        chunk = lines[begin:end]
        for offset, line in enumerate(chunk[1:], start=1):
            s = line.strip()
            if s.startswith("## ") and not s.startswith("###"):
                end = begin + offset
                break
        result[unit] = _normalize_block("".join(lines[begin:end]))
    return result


def _render_card_block(unit: str, card: dict, receipt_abs: Path) -> str:
    ids = card.get("items") or []
    goal_lines = _as_lines(card.get("goal")) or ["（待补充目标）"]
    acc_lines = _as_lines(card.get("acceptance")) or ["（待补充验收）"]
    non_lines = _as_lines(card.get("non_goals")) or ["无"]
    extra_contract = _as_lines(card.get("contract"))
    lines = [
        f"### 任务卡：{unit}（涵盖：{', '.join(ids)}）",
        "",
        "1. **目标**：" + goal_lines[0],
    ]
    for line in goal_lines[1:]:
        lines.append(f"   - {line}")
    lines.append("2. **验收**：")
    for line in acc_lines:
        lines.append(f"   - {line}")
    lines.append("3. **不做**：")
    for line in non_lines:
        lines.append(f"   - {line}")
    lines.append("4. **契约与红线**（以下路径均位于**规划中枢**，不是当前执行代码仓）：")
    lines.append(f"   - 回执路径：`{receipt_abs}`（多仓写入此路径；**禁止写进执行代码仓**）")
    lines.append(
        "   - 回执口径：顶层 `result` 作用于 `items` 内每个 ID。部分完成时：`items` 只列已完成 ID + `result: \"completed\"` "
        "并由 close `--move` 顺延其余项，或按 `{repo}-1`/`{repo}-2` 拆卡各交回执（勿用 `partial` 只列未完成项，否则已完成项会被一并顺延）"
    )
    for line in extra_contract:
        lines.append(f"   - {line}")
    lines.append(
        "   - **升级回问条款**：执行中发现必须改跨仓契约、宏观架构边界或产品口径 → "
        "立即停下回问 `agile` 侧裁决，禁止私自加中间阶段。"
    )
    return _normalize_block("\n".join(lines))


def _choose_sprints_dir(root: Path, raw_override: object) -> Path:
    if isinstance(raw_override, str) and raw_override.strip():
        p = Path(raw_override.strip())
        return p if p.is_absolute() else (root / p)
    plain_sprints = root / "sprints"
    docs_sprints = root / DOCS_DIR / "sprints"
    if plain_sprints.is_dir():
        return plain_sprints
    # 兼容存量已建在 agile-docs/sprints 的项目；两者都不存在时默认建标准 <root>/sprints
    if docs_sprints.is_dir():
        return docs_sprints
    return plain_sprints


def cli_sprint_render(args: list[str]) -> int:
    spec, root, err = _load_json_input(args)
    if spec is None:
        return _emit_json_result(False, errors=[err])
    docs = root / DOCS_DIR
    backlog_path = docs / BACKLOG_JSON
    backlog = load_json(backlog_path) if backlog_path.exists() else None
    if not isinstance(backlog, dict):
        return _emit_json_result(False, errors=[f"找不到或无法解析 {backlog_path}，请先用受控流程准备 backlog.json"])
    b_index = {item["id"]: item for _p, item in iter_items(backlog) if item.get("id")}
    errors: list[str] = []

    seq_raw = spec.get("seq")
    stem_raw = spec.get("stem")
    date_raw = str(spec.get("date") or date.today().strftime("%Y%m%d")).replace("-", "").strip()
    if isinstance(stem_raw, str) and stem_raw.strip():
        stem = stem_raw.strip()
        seq = sprint_number(stem)
        if not seq:
            return _emit_json_result(False, errors=[f"stem「{stem}」无法提取序号（应为 sprint-NNN-...）"])
    else:
        if seq_raw is None:
            return _emit_json_result(False, errors=["缺少 seq（序号，如 18 或 \"018\"）或 stem"])
        seq_str = str(seq_raw).strip()
        if not seq_str.isdigit():
            return _emit_json_result(False, errors=[f"seq「{seq_str}」必须是数字"])
        seq = seq_str.zfill(3)
        stem = f"sprint-{seq}-{date_raw}"

    status_norm = normalize_sprint_status_value(str(spec.get("status") or "planned"))
    if not status_norm:
        return _emit_json_result(False, errors=[f"status「{spec.get('status')}」不合法（{SPRINT_STATUS_HELP}）"])

    cards = spec.get("cards")
    if not isinstance(cards, list) or not cards:
        return _emit_json_result(False, errors=["cards 必须是非空任务卡数组（每仓/单元一张）"])

    order: list[str] = []
    seen_order: set[str] = set()
    card_ids_seen: set[str] = set()
    units_seen: set[str] = set()
    rendered_cards: list[tuple[str, str, dict]] = []
    known_repos = load_repo_ids(root)
    is_multi_cards = len(cards) >= 2
    for index, card in enumerate(cards, start=1):
        if not isinstance(card, dict):
            errors.append(f"cards[{index}] 不是对象")
            continue
        unit = str(card.get("unit") or "").strip()
        if not unit or "/" in unit or "\\" in unit or ".." in unit or not unit.isascii():
            errors.append(f"cards[{index}] 的 unit「{unit}」不合规（应为非空 ASCII 文件名安全单元名，不能含路径分隔符）")
            continue
        if unit in units_seen:
            errors.append(f"unit「{unit}」重复")
        units_seen.add(unit)
        raw_repo = str(card.get("repo") or "").strip()
        repo_id = raw_repo or unit
        if raw_repo and not is_repo_id(raw_repo):
            errors.append(f"卡 {unit} 的 repo「{raw_repo}」格式不合规")
        elif known_repos is not None and raw_repo and raw_repo not in known_repos:
            errors.append(f"卡 {unit} 的 repo「{raw_repo}」未在 repos.json 注册（已注册：{', '.join(sorted(known_repos))}）")
        elif known_repos is not None and not raw_repo and is_multi_cards and repo_id not in known_repos:
            errors.append(
                f"多仓卡 {unit} 未显式传 repo 且 unit 不是 repos.json 注册的仓库 ID；"
                f"请在 card 中传 \"repo\"（已注册：{', '.join(sorted(known_repos))}）"
            )
        raw_ids = card.get("items")
        if not isinstance(raw_ids, list) or not raw_ids or any(not is_item_id(x) for x in raw_ids):
            errors.append(f"卡 {unit} 的 items 必须是合法条目 ID 的非空数组")
            continue
        for ident in raw_ids:
            if ident not in b_index:
                errors.append(f"卡 {unit} 的 items 引用了 backlog.json 中不存在的条目 {ident}")
            if ident not in seen_order:
                order.append(ident)
                seen_order.add(ident)
            card_ids_seen.add(ident)
        rendered_cards.append((unit, repo_id, card))

    explicit_order = spec.get("order")
    if isinstance(explicit_order, list) and explicit_order:
        clean_order = [str(x) for x in explicit_order]
        if set(clean_order) != seen_order:
            errors.append("order 与所有卡 items 的并集不一致（不能漏项或多项）")
        else:
            order = clean_order

    if errors:
        return _emit_json_result(False, errors=errors)

    sprints_dir = _choose_sprints_dir(root, spec.get("sprints_dir"))
    sprint_path = sprints_dir / f"{stem}.md"
    manifest_path = sprints_dir / f"{stem}.json"
    if (sprint_path.exists() or manifest_path.exists()) and spec.get("overwrite") is not True:
        return _emit_json_result(
            False,
            errors=[f"Sprint 文件已存在：{sprint_path}（确认覆盖请显式传 \"overwrite\": true）"],
        )
    if spec.get("status") is None and manifest_path.exists():
        existing_manifest, _e = load_sprint_manifest(manifest_path)
        if existing_manifest is not None:
            status_norm = existing_manifest["status"]

    try:
        sprints_rel = sprints_dir.relative_to(root).as_posix()
    except ValueError:
        sprints_rel = sprints_dir.as_posix()
    receipt_dir = sprints_dir / "receipts" / seq
    receipt_rel_prefix = f"{sprints_rel}/receipts/{seq}/"

    # 多仓承接关系（>=2 张卡时生成，或显式传 brief_rows）。
    # 不变量：每张卡（unit）在 assignments 中必有对应条目，且 assignment.receipt 与卡正文写的回执路径指向同一文件。
    is_multi = len(cards) >= 2 or bool(spec.get("brief_rows"))
    assignments: list[dict] = []
    # 每卡最终回执路径（绝对路径用于卡正文，相对 root 的 posix 路径用于 manifest.receipt）
    unit_rc_abs: dict[str, Path] = {unit: receipt_dir / f"{unit}.receipt.json" for unit, _r, _c in rendered_cards}
    unit_rc_rel: dict[str, str] = {unit: f"{receipt_rel_prefix}{unit}.receipt.json" for unit, _r, _c in rendered_cards}
    card_by_unit = {unit: (repo_id, card) for unit, repo_id, card in rendered_cards}

    def _to_rel_rc(abs_or_raw: str, default_name: str) -> tuple[Path, str]:
        if abs_or_raw:
            rp = Path(abs_or_raw)
            full = rp if rp.is_absolute() else (root / rp)
            try:
                rel = full.relative_to(root).as_posix()
            except ValueError:
                rel = full.as_posix()
            return full, rel
        return receipt_dir / default_name, f"{receipt_rel_prefix}{default_name}"

    # 无论单卡还是多卡都按卡写入 assignments（保证 close 归属/覆盖核对与 receipt 定位同源一致）；
    # .md 是否渲染「多仓分发与回执」简表仍由 is_multi 控制，单卡 .md 版式不变。
    raw_brief = spec.get("brief_rows")
    if isinstance(raw_brief, list) and raw_brief:
        used_brief_rows: set[int] = set()
        # 校验 brief_rows 行合法性 + 预先登记自定义 receipt 到对应 unit（若有显式 unit 字段）
        parsed_brief: list[tuple[int, str, list, str, str, str]] = []
        for b_idx, entry in enumerate(raw_brief):
            if not isinstance(entry, dict):
                continue
            brepo = str(entry.get("repo") or "").strip()
            raw_bids = entry.get("items")
            if isinstance(raw_bids, str):
                raw_bids = [tok for tok in raw_bids.replace("，", ",").split(",") if tok.strip()]
            bids = [str(x).strip() for x in (raw_bids or []) if str(x).strip()]
            bdep = str(entry.get("dep") or "—")
            breceipt = str(entry.get("receipt") or "").strip()
            bunit = str(entry.get("unit") or "").strip()
            if not is_repo_id(brepo):
                errors.append(f"brief_rows 仓库 ID「{brepo}」不合规")
            elif known_repos is not None and brepo not in known_repos:
                errors.append(f"brief_rows 仓库「{brepo}」未在 repos.json 注册")
            if any(not is_item_id(x) for x in bids):
                errors.append(f"brief_rows 仓库 {brepo} 的 items 含非法条目 ID：{bids}")
            parsed_brief.append((b_idx, brepo, bids, bdep, breceipt, bunit))
        for b_idx, brepo, bids, bdep, breceipt, bunit in parsed_brief:
            if errors:
                break
            matched_unit = ""
            if bunit and bunit in card_by_unit:
                matched_unit = bunit
            else:
                same_repo_units = [u for u, r, _c in rendered_cards if r == brepo]
                if len(same_repo_units) == 1 and (not bunit or bunit == brepo):
                    matched_unit = same_repo_units[0]
                elif bunit and bunit not in card_by_unit:
                    errors.append(f"brief_rows 指定的 unit「{bunit}」在 cards 中不存在")
            if breceipt and matched_unit:
                full_rc, rel_rc = _to_rel_rc(breceipt, Path(breceipt).name)
                unit_rc_abs[matched_unit] = full_rc
                unit_rc_rel[matched_unit] = rel_rc
                used_brief_rows.add(b_idx)
        if errors:
            return _emit_json_result(False, errors=errors)
        # 每张卡生成一条 assignment；items 若被 brief_rows 精简到该卡对应子集则使用之
        for unit, repo_id, card in rendered_cards:
            c_items = list(card["items"])
            for b_idx, brepo, bids, _bdep, _breceipt, bunit in parsed_brief:
                if b_idx in used_brief_rows and bunit == unit:
                    subset = [x for x in bids if x in card["items"]] or bids
                    c_items = subset
            dep_val = str(card.get("dep") or "—")
            for _b_idx, brepo, _bids, bdep, _breceipt, bunit in parsed_brief:
                if (bunit == unit) or (not bunit and brepo == repo_id):
                    dep_val = bdep
                    break
            assignments.append(
                {"repo": repo_id, "unit": unit, "items": c_items, "dep": dep_val, "receipt": unit_rc_rel[unit]}
            )
    else:
        for unit, repo_id, card in rendered_cards:
            assignments.append(
                {
                    "repo": repo_id,
                    "unit": unit,
                    "items": list(card["items"]),
                    "dep": str(card.get("dep") or "—"),
                    "receipt": unit_rc_rel[unit],
                }
            )
    if errors:
        return _emit_json_result(False, errors=errors)

    blocks_map: dict[str, str] = {}
    for unit, _repo_id, card in rendered_cards:
        # 卡正文回执路径与 assignments[unit].receipt 严格同源，保证 close 定位到的正是下游写的文件
        block = _render_card_block(unit, card, unit_rc_abs[unit])
        bad_lines = _has_item_id_list_line(block)
        if bad_lines:
            errors.append(f"卡 {unit} 含 `- <条目ID>` 起行行，会被误判为任务清单：{bad_lines}")
        blocks_map[unit] = block
    if errors:
        return _emit_json_result(False, errors=errors)

    manifest = {
        "schema": SPRINT_MANIFEST_SCHEMA,
        "stem": stem,
        "status": status_norm,
        "theme": str(spec.get("theme") or "Sprint 迭代计划").strip(),
        "period": str(spec.get("period") or f"{date.today().isoformat()} 起"),
        "goal": str(spec.get("goal") or spec.get("theme") or "见任务卡").strip(),
        "is_multi": is_multi,
        "items": [
            {"id": ident, "size": b_index[ident].get("size"), "title": str(b_index[ident].get("title") or "")}
            for ident in order
        ],
        "assignments": assignments,
        "blocks": blocks_map,
    }
    sprint_text = render_manifest_md(manifest, sprints_rel)
    sliced = slice_sprint_card_prompts(sprint_text)
    if sliced != blocks_map:
        return _emit_json_result(False, errors=["渲染器内部自检失败：MD 视图切片与卡正文不一致"])

    write_sprint_manifest_views(manifest, manifest_path, root)

    b_errors, _b_warn = validate(backlog)
    core_problems = ["backlog 结构：" + x for x in b_errors]
    core_problems += ["Sprint 头：" + x for x in check_sprint_headers(root)]
    core_problems += ["Sprint 对账：" + x for x in check_sprint_consistency(root, backlog)]
    return _emit_json_result(
        not core_problems,
        manifest=str(manifest_path),
        sprint=str(sprint_path),
        stem=stem,
        status=status_norm,
        items=order,
        prompt_rule="prompt 文件与 manifest.blocks[unit] 逐字一致；状态/清单/承接以 manifest JSON 为准",
        problems=core_problems,
    )


def cli_sprint_set_status(args: list[str]) -> int:
    """sprint-set-status <序号或主名> <planned|closed> [--root 中枢根] [--result 执行结果说明]"""
    root_arg: str | None = None
    result_text: str | None = None
    positionals: list[str] = []
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg in ("--root", "--result"):
            if idx + 1 >= len(args):
                return _emit_json_result(False, errors=[f"{arg} 需要参数"])
            if arg == "--root":
                root_arg = args[idx + 1]
            else:
                result_text = args[idx + 1]
            idx += 2
        elif arg.startswith("-"):
            return _emit_json_result(False, errors=[f"未知选项 {arg}"])
        else:
            positionals.append(arg)
            idx += 1
    if len(positionals) < 2:
        return _emit_json_result(False, errors=["用法：sprint-set-status <序号或主名> <planned|closed> [--root 中枢根] [--result 说明]"])
    root = Path(root_arg) if root_arg else Path.cwd()
    target_ref = positionals[0].strip()
    raw_status = positionals[1]
    status_norm = normalize_sprint_status_value(raw_status)
    if not status_norm:
        return _emit_json_result(False, errors=[f"status「{raw_status}」不合法（{SPRINT_STATUS_HELP}）"])

    if target_ref.endswith(".json") or target_ref.endswith(".md"):
        target_ref = target_ref[:-5] if target_ref.endswith(".json") else target_ref[:-3]
    target_seq = target_ref.split("-")[1] if target_ref.startswith("sprint-") and "-" in target_ref else target_ref
    matches: list[Path] = []
    for mpath in iter_sprint_manifest_files(root):
        seq = sprint_number(mpath.stem)
        if mpath.stem == target_ref or (target_seq.isdigit() and seq and int(seq) == int(target_seq)):
            matches.append(mpath)
    if not matches:
        return _emit_json_result(
            False,
            errors=[
                f"找不到匹配「{target_ref}」的 Sprint manifest（.json）；"
                f"存量纯 .md Sprint 请先运行 `sprint-migrate {target_ref} --root \"{root}\"` 迁移生成 manifest（保留原 .md）后再改状态"
            ],
        )
    if len(matches) > 1:
        return _emit_json_result(False, errors=[f"匹配到多个 Sprint manifest：{', '.join(m.name for m in matches)}，请传完整 stem"])

    mpath = matches[0]
    manifest, err = load_sprint_manifest(mpath)
    if manifest is None:
        return _emit_json_result(False, errors=[err])
    manifest["status"] = status_norm
    if result_text is not None:
        manifest["execution_result"] = result_text
    # 状态只在 JSON 维护：仅原子重写 manifest，不动 .md 视图与 prompt 文件
    atomic_write_text(mpath, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return _emit_json_result(True, manifest=str(mpath), stem=manifest["stem"], status=status_norm, md_untouched=True)


def cli_sprint_migrate(args: list[str]) -> int:
    """sprint-migrate [序号或主名或.md路径] [--root 中枢根]

    把存量纯 .md Sprint 迁移为 manifest JSON 真源：
    - 原 .md 字节保持不变（md_sha256 直接记录原文件摘要，避免迁移触发视图误报）；
    - blocks 直接取原 .md 卡块切片，卡正文一字不改；prompt 缺失或与切片不一致的按 blocks 补齐/对齐；
    - 迁移后可用 sprint-set-status 只改 JSON 状态，无需重渲。
    """
    root_arg: str | None = None
    positionals: list[str] = []
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg == "--root":
            if idx + 1 >= len(args):
                return _emit_json_result(False, errors=["--root 需要参数"])
            root_arg = args[idx + 1]
            idx += 2
        elif arg.startswith("-"):
            return _emit_json_result(False, errors=[f"未知选项 {arg}"])
        else:
            positionals.append(arg)
            idx += 1
    root = Path(root_arg) if root_arg else Path.cwd()

    candidates: list[tuple[Path, str, dict, list]] = []
    for path, stem, meta, items in scan_sprints(root):
        if (path.parent / f"{stem}.json").exists():
            continue  # 已有 manifest 的跳过
        candidates.append((path, stem, meta, items))

    if positionals:
        ref = positionals[0].strip()
        ref_stem = ref[:-5] if ref.endswith(".json") else (ref[:-3] if ref.endswith(".md") else ref)
        ref_seq = ref_stem.split("-")[1] if ref_stem.startswith("sprint-") and "-" in ref_stem else ref_stem
        matched = [
            row for row in candidates
            if row[1] == ref_stem or (ref_seq.isdigit() and sprint_number(row[1]) and int(sprint_number(row[1])) == int(ref_seq))
        ]
    else:
        matched = [row for row in candidates if sprint_status(row[2]) != "closed"]
    if not matched:
        return _emit_json_result(False, errors=["找不到待迁移的存量纯 .md Sprint（可能不存在，或已有 manifest）"])
    if len(matched) > 1:
        return _emit_json_result(
            False,
            errors=[f"匹配到多个待迁移 Sprint：{'、'.join(r[1] for r in matched)}，请传完整主名或序号"],
        )

    md_path, stem, meta, parsed_items = matched[0]
    text = read_text(md_path)
    if text is None:
        return _emit_json_result(False, errors=[f"读取 {md_path} 失败"])
    blocks = slice_sprint_card_prompts(text)
    if not blocks:
        return _emit_json_result(
            False,
            errors=[f"{md_path.name} 中未解析到 `### 任务卡：<unit>` 格式的任务卡，无法安全切分卡正文迁移；请检查文档结构"],
        )

    backlog = load_json(root / DOCS_DIR / BACKLOG_JSON)
    b_index = {it["id"]: it for _p, it in iter_items(backlog) if it.get("id")} if backlog else {}
    manifest_items = []
    for ident, size in parsed_items:
        manifest_items.append({
            "id": ident,
            "size": size or b_index.get(ident, {}).get("size"),
            "title": str(b_index.get(ident, {}).get("title") or ""),
        })
    known_item_ids = {it["id"] for it in manifest_items}

    seq = sprint_number(stem) or ""
    try:
        sprints_rel = md_path.parent.relative_to(root).as_posix()
    except ValueError:
        sprints_rel = md_path.parent.as_posix()

    brief = parse_multi_repo_brief(text)
    assignments: list[dict] = []
    known_r = load_repo_ids(root)
    mig_errors: list[str] = []
    if brief:
        for repo, info in brief.items():
            if known_r is not None and repo not in known_r:
                mig_errors.append(f"原 .md 分发简表中的仓库「{repo}」未在 repos.json 注册，请先修正简表后再迁移")
                continue
            rids = [x for x in info.get("items", []) if x in known_item_ids]
            assignments.append({
                "repo": repo,
                "unit": repo,
                "items": rids,
                "dep": "—",
                "receipt": info.get("receipt") or f"{sprints_rel}/receipts/{seq}/{repo}.receipt.json",
            })
        is_multi = len(assignments) >= 2 or len(brief) >= 2
    else:
        is_multi = len(blocks) >= 2
        for unit, block in blocks.items():
            first_line = block.splitlines()[0] if block.splitlines() else ""
            bids: list[str] = []
            if "涵盖：" in first_line or "涵盖:" in first_line:
                tail = first_line.split("涵盖：", 1)[-1] if "涵盖：" in first_line else first_line.split("涵盖:", 1)[-1]
                tail = tail.rsplit("）", 1)[0] if "）" in tail else tail.rsplit(")", 1)[0]
                for tok in tail.replace("，", ",").replace("、", ",").split(","):
                    tok = tok.strip()
                    if is_item_id(tok) and tok in known_item_ids and tok not in bids:
                        bids.append(tok)
            if not bids:
                bids = [it["id"] for it in manifest_items if len(blocks) == 1]
            repo_val = unit
            if known_r is not None and unit not in known_r:
                # 用 backlog 条目自身声明的 repos 推断该卡归属仓（所有条目共同归属且唯一时采用）
                candidate_sets = []
                for ident in bids:
                    rlist = b_index.get(ident, {}).get("repos")
                    if isinstance(rlist, list) and rlist:
                        candidate_sets.append(set(x for x in rlist if x in known_r))
                inferred = set.intersection(*candidate_sets) if candidate_sets else set()
                if len(inferred) == 1:
                    repo_val = next(iter(inferred))
                elif len(known_r) == 1:
                    repo_val = next(iter(known_r))
                else:
                    mig_errors.append(
                        f"任务卡 unit「{unit}」无法唯一映射到 repos.json 已注册仓库（已注册：{', '.join(sorted(known_r))}）；"
                        "请先将卡名或卡内条目归属对齐到已注册仓库 ID 后重试"
                    )
                    continue
            if repo_val and is_repo_id(repo_val):
                assignments.append({
                    "repo": repo_val,
                    "unit": unit,
                    "items": bids,
                    "dep": "—",
                    "receipt": f"{sprints_rel}/receipts/{seq}/{unit}.receipt.json",
                })
    if mig_errors:
        return _emit_json_result(False, errors=mig_errors)

    st = sprint_status(meta)
    status_norm = st if st in SPRINT_STATUSES else "planned"
    theme = stem
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# Sprint"):
            theme = s.split(":", 1)[-1].split("：", 1)[-1].strip() or stem
            break
    goal_text = theme
    for line in text.splitlines():
        k, found, v = split_kv(line.strip().lstrip("-").strip())
        if found and k == "目标":
            goal_text = v.strip()
            break

    manifest = {
        "schema": SPRINT_MANIFEST_SCHEMA,
        "stem": stem,
        "status": status_norm,
        "theme": theme,
        "period": meta.get("周期") or "",
        "goal": goal_text,
        "is_multi": bool(is_multi and assignments),
        "items": manifest_items,
        "assignments": assignments,
        "blocks": blocks,
        "md_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "migrated_from_md": True,
    }
    mpath = md_path.parent / f"{stem}.json"
    atomic_write_text(mpath, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    prompts_dir = md_path.parent / "handoffs" / "prompts"
    synced_prompts = 0
    for unit, block in blocks.items():
        pp = prompts_dir / f"{stem}-{unit}.md"
        if read_text(pp) != block:
            atomic_write_text(pp, block)
            synced_prompts += 1
    return _emit_json_result(
        True,
        manifest=str(mpath),
        sprint=str(md_path),
        stem=stem,
        status=status_norm,
        md_untouched=True,
        prompts_synced=synced_prompts,
        hint=f"迁移完成；后续改状态直接运行 sprint-set-status {stem} <planned|closed>",
    )


# backlog-patch：detail 代码标识符检测（零正则、只作用于本次改动的条目）
CODE_FILE_EXTS = {
    "py", "ts", "tsx", "js", "jsx", "vue", "java", "go", "rs", "sql",
    "xml", "html", "css", "sh", "ps1", "bat", "cpp", "h",
}
# 业务/台账文档文件名不应被当成代码实现文件名拦截
DOC_FILE_WHITELIST = {
    "backlog.json", "decisions.json", "risks.json", "releases.json", "repos.json",
    "package.json", "manifest.json", "sprint-schema.yaml", "schema.json",
}
CODE_CLASS_SUFFIXES = (
    "Service", "Controller", "Repository", "Manager", "Handler",
    "Impl", "Entity", "Mapper", "DTO", "VO", "Component",
)
SQL_MARKERS = ("CREATE TABLE", "ALTER TABLE", "DROP TABLE", "INSERT INTO", "DELETE FROM")


def _detail_code_issues(text: str) -> list[str]:
    issues: list[str] = []
    upper = text.upper()
    for marker in SQL_MARKERS:
        if marker in upper:
            issues.append(f"含 SQL/DDL 片段（{marker}）")
            break
    if "SELECT " in upper and " FROM " in upper:
        issues.append("含 SQL 查询片段（SELECT ... FROM）")
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch in "_-./"):
            buf += ch
        else:
            if buf:
                tokens.append(buf)
            buf = ""
    if buf:
        tokens.append(buf)
    for tok in tokens:
        clean = tok.strip(".")
        if "." in clean:
            ext = clean.rsplit(".", 1)[-1].lower()
            if clean.lower() in DOC_FILE_WHITELIST:
                continue
            if ext in CODE_FILE_EXTS and any(part.isalpha() for part in clean.split(".")):
                issues.append(f"疑似文件名/路径 `{tok}`")
                continue
        bare = clean.strip("-_")
        if "(" not in tok and bare.endswith(CODE_CLASS_SUFFIXES):
            issues.append(f"疑似类名 `{tok}`")
        elif "_" in bare and bare.islower() and bare.replace("_", "").isalpha() and len(bare) >= 4:
            issues.append(f"疑似代码标识符 `{tok}`")
    return issues


def _extract_ref_ids_in_text(text: str) -> set[str]:
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch == "-"):
            buf += ch
        else:
            if buf:
                tokens.append(buf)
            buf = ""
    if buf:
        tokens.append(buf)
    return {t for t in tokens if is_ref_id(t)}


def cli_backlog_patch(args: list[str]) -> int:
    spec, root, err = _load_json_input(args)
    if spec is None:
        return _emit_json_result(False, errors=[err])
    target = str(spec.get("target") or "backlog").strip()
    if target not in ("backlog", "decisions"):
        return _emit_json_result(False, errors=[f"target 仅支持 backlog / decisions，当前是 {target!r}"])
    docs = root / DOCS_DIR
    target_name = BACKLOG_JSON if target == "backlog" else DECISIONS_JSON
    target_path = docs / target_name
    current = load_json(target_path) if target_path.exists() else None
    if not isinstance(current, dict):
        return _emit_json_result(False, errors=[f"找不到或无法解析 {target_path}（backlog-patch 只改已有文件）"])

    new_data = json.loads(json.dumps(current, ensure_ascii=False))
    errors: list[str] = []
    warnings_extra: list[str] = []
    touched_ids: list[str] = []
    changed_fields: dict[str, set[str]] = {}
    appended_detail_lines: dict[str, list[str]] = {}

    def mark_touched(ident: str, *fields: str) -> None:
        if ident not in touched_ids:
            touched_ids.append(ident)
        changed_fields.setdefault(ident, set()).update(fields)

    upserts = spec.get("upsert") or []
    patches = spec.get("patch") or []
    removes = spec.get("remove") or []
    for field_name, val in (("upsert", upserts), ("patch", patches), ("remove", removes)):
        if not isinstance(val, list):
            return _emit_json_result(False, errors=[f"{field_name} 必须是数组"])

    if target == "backlog":
        phases = new_data.setdefault("phases", [])
        if not isinstance(phases, list):
            return _emit_json_result(False, errors=["现有 backlog.json 的 phases 不是数组"])
        index_map: dict[str, dict] = {}
        for phase in phases:
            if isinstance(phase, dict):
                for item in phase.get("items") or []:
                    if isinstance(item, dict) and item.get("id"):
                        index_map[item["id"]] = item

        phase_id_raw = spec.get("phase_id")
        default_phase = None
        if is_int(phase_id_raw):
            default_phase = next((p for p in phases if isinstance(p, dict) and p.get("id") == phase_id_raw), None)
        if default_phase is None and phases and isinstance(phases[0], dict):
            default_phase = phases[0]

        for entry in upserts:
            if not isinstance(entry, dict) or not entry.get("id"):
                errors.append("upsert 每项必须是含 id 的对象")
                continue
            ident = entry["id"]
            if not is_item_id(ident):
                errors.append(f"非法条目 ID：{ident!r}")
                continue
            if ident in index_map:
                index_map[ident].update(entry)
                mark_touched(ident, *(f for f in ("detail", "refs") if f in entry))
            else:
                if default_phase is None:
                    errors.append(f"新增 {ident} 时找不到目标 phase，请用 phase_id 指定或先建阶段")
                    continue
                default_phase.setdefault("items", []).append(dict(entry))
                index_map[ident] = default_phase["items"][-1]
                # 新建条目对 detail/refs 全量执行约束（默认空数组同样通过校验）
                mark_touched(ident, "detail", "refs")

        for entry in patches:
            if not isinstance(entry, dict) or not entry.get("id"):
                errors.append("patch 每项必须是含 id 的对象")
                continue
            ident = entry["id"]
            item = index_map.get(ident)
            if item is None:
                errors.append(f"patch 目标 {ident} 在 backlog.json 中不存在")
                continue
            changes = entry.get("set") if isinstance(entry.get("set"), dict) else {
                k: v for k, v in entry.items() if k not in ("id", "append_detail")
            }
            item.update(changes)
            patch_fields = {f for f in ("detail", "refs") if f in changes}
            if "append_detail" in entry:
                old_detail = item.get("detail") if isinstance(item.get("detail"), list) else []
                appended = list(entry.get("append_detail") or [])
                item["detail"] = list(old_detail) + appended
                if appended and "detail" not in patch_fields:
                    # 仅追加摘要时只校验本次新增行，不重验历史旧 detail（旧账不连坐收尾）
                    appended_detail_lines.setdefault(ident, []).extend(appended)
            mark_touched(ident, *patch_fields)

        for ident in removes:
            if not isinstance(ident, str):
                continue
            for phase in phases:
                if isinstance(phase, dict) and isinstance(phase.get("items"), list):
                    phase["items"] = [it for it in phase["items"] if not (isinstance(it, dict) and it.get("id") == ident)]
            mark_touched(ident)
            index_map.pop(ident, None)

        if errors:
            return _emit_json_result(False, errors=errors)
        struct_errors, struct_warnings = validate(new_data)
        errors.extend(struct_errors)
        if errors:
            return _emit_json_result(False, errors=errors)

        decision_map = load_decision_map(root) or {}
        adr_map = load_adr_map(root) or {}
        # 只对本次实际改动的 detail / refs 字段做严格业务约束，避免只改 status 时被历史旧账连坐；
        # 未触碰字段的旧问题与跨文件旧账放入 check_problems / warnings 返回提示，不阻断受控落盘。
        cross_problems = check_backlog_cross_refs(root, new_data) + check_backlog_repos(root, new_data)
        touched_set = set(touched_ids)
        for _p, item in iter_items(new_data):
            ident = item.get("id")
            if ident not in touched_set:
                continue
            fields = changed_fields.get(ident, set())
            refs = item.get("refs") if isinstance(item.get("refs"), list) else []
            for ref in refs:
                is_stale_ref = (
                    is_seq_id(ref, "D-") and decision_map.get(ref, {}).get("status") == "superseded"
                ) or (
                    is_seq_id(ref, "ADR-") and item.get("status") in ACTIVE_ITEM_STATUSES
                    and adr_map.get(ref, {}).get("state") == "Superseded"
                )
                if is_stale_ref:
                    msg = (
                        f"{ident} 的 refs 指向已废弃/替代（superseded）的 {ref}"
                        + (f"（{status_label(item.get('status'))} 状态引用作废 ADR）" if is_seq_id(ref, "ADR-") else "")
                        + "，请择机更新引用"
                    )
                    if "refs" in fields:
                        errors.append(msg + "（本次修改了 refs）")
                    else:
                        warnings_extra.append(msg + "（本次未改 refs，仅提示不阻断）")
            detail_to_check = None
            if "detail" in fields:
                detail_to_check = item.get("detail") if isinstance(item.get("detail"), list) else []
            elif ident in appended_detail_lines:
                detail_to_check = appended_detail_lines[ident]
            if detail_to_check is not None:
                detail_refs: set[str] = set()
                for line in detail_to_check:
                    if not isinstance(line, str):
                        continue
                    for issue in _detail_code_issues(line):
                        errors.append(f"{ident} 的 detail 含代码实现内容：{issue}（请改写为业务结果/可观察验收）")
                    detail_refs |= _extract_ref_ids_in_text(line)
                for rid in sorted(detail_refs):
                    if rid not in refs:
                        errors.append(f"{ident} 的 detail 提及 {rid} 但未回显到 refs[]")
        # 跨文件旧账提示统一放进 check_problems 返回（不阻断本次状态流转）
        if errors:
            return _emit_json_result(False, errors=errors)
        atomic_write_text(target_path, json.dumps(new_data, ensure_ascii=False, indent=2) + "\n")
        return _emit_json_result(
            True,
            target=str(target_path),
            updated_ids=touched_ids,
            warnings=list(struct_warnings) + warnings_extra,
            check_problems=cross_problems,
        )

    # target == "decisions"：注意 decisions 之间允许 refs 引用 superseded 决策（如替代链 D-002 → D-001），
    # 因此「refs 不指向 superseded」只约束 backlog 条目，这里只跑结构、跨文件存在性与 superseded_by 规则。
    decisions = new_data.setdefault("decisions", [])
    if not isinstance(decisions, list):
        return _emit_json_result(False, errors=["现有 decisions.json 的 decisions 不是数组"])
    dec_index = {d["id"]: d for d in decisions if isinstance(d, dict) and d.get("id")}
    for entry in upserts:
        if not isinstance(entry, dict) or not entry.get("id"):
            errors.append("upsert 每项必须是含 id 的对象")
            continue
        ident = entry["id"]
        if ident in dec_index:
            dec_index[ident].update(entry)
        else:
            decisions.append(dict(entry))
            dec_index[ident] = decisions[-1]
        mark_touched(ident)
    for entry in patches:
        if not isinstance(entry, dict) or not entry.get("id"):
            errors.append("patch 每项必须是含 id 的对象")
            continue
        ident = entry["id"]
        item = dec_index.get(ident)
        if item is None:
            errors.append(f"patch 目标 {ident} 在 decisions.json 中不存在")
            continue
        changes = entry.get("set") if isinstance(entry.get("set"), dict) else {
            k: v for k, v in entry.items() if k not in ("id", "append_detail")
        }
        item.update(changes)
        mark_touched(ident)
    for ident in removes:
        if isinstance(ident, str):
            new_data["decisions"] = [d for d in new_data["decisions"] if not (isinstance(d, dict) and d.get("id") == ident)]
            dec_index.pop(ident, None)
            mark_touched(ident)
    if errors:
        return _emit_json_result(False, errors=errors)
    dec_errors, dec_warnings = validate_decisions(new_data, date.today())
    if dec_errors:
        return _emit_json_result(False, errors=dec_errors)
    atomic_write_text(target_path, json.dumps(new_data, ensure_ascii=False, indent=2) + "\n")
    backlog = load_json(docs / BACKLOG_JSON)
    side_problems = check_side_refs(root, backlog, DECISIONS_JSON)
    return _emit_json_result(
        True,
        target=str(target_path),
        updated_ids=touched_ids,
        warnings=dec_warnings,
        check_problems=side_problems,
    )


# ── PreToolUse Bash 拦截：堵住绕过 Write/Edit 直接改受保护文件的后门 ─────────────
PROTECTED_BASENAMES = (BACKLOG_JSON, DECISIONS_JSON)
OFFICIAL_BASH_ALLOW_CMDS = (
    "sprint-render", "sprint-set-status", "sprint-migrate", "backlog-patch", "close", "check", "stats",
    "review", "trend", "report", "brief", "adr-active", "drift",
    "hook-session", "hook-prompt", "hook-post-write", "hook-pre-bash",
)
BASH_WRITE_VERBS = (
    "set-content", "out-file", "add-content", "new-item", "copy-item",
    "move-item", "remove-item", "sed -i", "perl -i", "write_text",
    "write_bytes", ".write(", "json.dump",
)


def _is_protected_basename(name: str) -> bool:
    if name in PROTECTED_BASENAMES:
        return True
    if name.endswith(RECEIPT_SUFFIX):
        return True
    if is_sprint_manifest_name(name):
        return True
    return name.startswith("sprint-") and name.endswith(".md")


def _mentions_protected_filename(text: str) -> bool:
    for token in _tokenize_loose(text):
        clean = token.strip("\"'`').,;:")
        base = clean.replace("\\", "/").rsplit("/", 1)[-1]
        if _is_protected_basename(base):
            return True
    return False


def _tokenize_loose(text: str) -> list[str]:
    """按引号/空白/括号/管道重定向切分 token，保留路径里的 `~`、`%`、`-`、`.` 等字符（含 8.3 短路径）。"""
    cleaned = text
    for ch in ("\"", "'", "`", "(", ")", "|", ";", "<", ">"):
        cleaned = cleaned.replace(ch, " ")
    tokens: list[str] = []
    for raw in cleaned.split():
        tok = raw.strip(",")
        if tok:
            tokens.append(tok)
    return tokens


def _segment_is_official_agile(seg: str) -> bool:
    if "agile.py" not in seg:
        return False
    tokens = seg.replace('"', " ").replace("'", " ").split()
    for idx, tok in enumerate(tokens):
        if tok.endswith("agile.py") and idx + 1 < len(tokens):
            return tokens[idx + 1] in OFFICIAL_BASH_ALLOW_CMDS
    return False


def _find_inline_script_paths(seg: str) -> list[str]:
    """找出命令段里解释器调用的脚本文件（.py/.sh/.ps1），用于读取脚本内容检测间接写入。"""
    tokens = _tokenize_loose(seg)
    has_interp = any(
        t.rsplit("/", 1)[-1].lower() in ("python", "python3", "py", "bash", "sh", "pwsh", "powershell", "node")
        or t.rsplit("/", 1)[-1].lower().startswith("python3.")
        for t in tokens
    )
    if not has_interp:
        return []
    out: list[str] = []
    for tok in tokens:
        clean = tok.strip("\"'`")
        low = clean.lower()
        if low.endswith((".py", ".sh", ".ps1")) and clean not in out:
            out.append(clean)
    return out


SHELL_WRITE_VERBS = (
    "set-content", "out-file", "add-content", "new-item", "remove-item",
    "sed -i", "perl -i",
)
CODE_WRITE_FUNCS = ("write_text(", "write_bytes(", ".write(", "json.dump(")


def _strip_quoted_strings(text: str) -> str:
    """把单/双引号内的内容替换为空格（保留引号外 shell 运算符如 > 的位置），避免 grep 'a > b' 被当成重定向。"""
    out: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in text:
        if escaped:
            out.append(" " if quote else ch)
            escaped = False
            continue
        if ch == "\\" and quote is not None:
            out.append(" ")
            escaped = True
            continue
        if quote is not None:
            out.append(" ")
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def _find_hub_root_for_path(rp: Path) -> Path | None:
    """向上找磁盘上真实存在 agile-docs 目录的中枢根。"""
    for cur in rp.parents:
        if (cur / DOCS_DIR).is_dir():
            return cur
    return None


def _is_active_protected_target(target: str, cwd: Path) -> bool:
    """目标路径本身是否指向某个敏捷中枢下的活跃受保护文件（不依赖会话 cwd 所在位置）。

    - 支持 cwd 在外部代码仓或中枢子目录时通过绝对/相对路径写中枢保护文件的识别；
    - 指向 /tmp、backup 或 archive 的同名备份/归档文件不算活跃目标；
    - 非敏捷目录（磁盘向上找不到 agile-docs）里的普通同名文件不误拦。
    """
    if not target:
        return False
    clean_t = target.strip("\"'`")
    if len(clean_t) > 2 and clean_t[0] in ("r", "u") and clean_t[1] in ("'", '"'):
        clean_t = clean_t[2:].strip("'\"")
    if not clean_t:
        return False
    p = Path(clean_t).expanduser()
    if not p.is_absolute():
        p = cwd / p
    try:
        rp = p.resolve()
    except Exception:
        rp = p
    if "archive" in rp.parts:
        return False
    has_wildcard = "*" in rp.name or "?" in rp.name
    if not has_wildcard and not _is_protected_basename(rp.name):
        return False

    # 1) 直接位于 agile-docs/ 目录下的保护文件（路径段本身即强信号）
    if rp.parent.name == DOCS_DIR and not has_wildcard:
        return True
    # 2) 位于磁盘真实敏捷中枢 sprints/ 子树下的保护文件
    hub = _find_hub_root_for_path(rp)
    if hub is not None:
        for sprint_base in (hub / "sprints", hub / DOCS_DIR / "sprints"):
            try:
                rp.relative_to(sprint_base)
                return True
            except ValueError:
                continue
    # 3) 裸保护文件名重定向（cwd 为中枢根或 agile-docs 目录时）
    try:
        if rp.parent == cwd.resolve() and rp.name in PROTECTED_BASENAMES:
            return (cwd / DOCS_DIR).is_dir() or cwd.name == DOCS_DIR
    except Exception:
        pass
    return False


def _find_redirection_targets(seg: str) -> list[str]:
    """解析 shell 命令里引号外的 > / >> 文件重定向目标（忽略引号内 > 与 2>&1 等描述符重定向）。"""
    targets: list[str] = []
    quote: str | None = None
    escaped = False
    i = 0
    n = len(seg)
    while i < n:
        ch = seg[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if ch == "\\" and quote != "'":
            escaped = True
            i += 1
            continue
        if quote is not None:
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == ">":
            j = i + 1
            while j < n and seg[j] == ">":
                j += 1
            while j < n and seg[j] in (" ", "\t"):
                j += 1
            # 2>&1 / >&2 属于文件描述符复制，不是文件目标
            if j < n and seg[j] == "&":
                i = j + 1
                continue
            if j < n and seg[j] in ("'", '"'):
                q = seg[j]
                k = j + 1
                while k < n and seg[k] != q:
                    k += 1
                targets.append(seg[j + 1 : k])
                i = k + 1
            else:
                k = j
                while k < n and seg[k] not in (" ", "\t", "&", "|", ";", "<", "\n"):
                    k += 1
                if k > j:
                    targets.append(seg[j:k])
                i = k
            continue
        i += 1
    return targets


def _tee_protected_target(seg: str, cwd: Path) -> str | None:
    try:
        toks = [a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'" else a for a in shlex.split(seg, posix=False)]
    except ValueError:
        toks = seg.split()
    for idx, tok in enumerate(toks):
        if tok.lower() == "tee" or tok.lower().endswith("/tee"):
            for nxt in toks[idx + 1 :]:
                if not nxt.startswith("-"):
                    if _is_active_protected_target(nxt, cwd):
                        return nxt
    return None


def _mentions_agile_protected_path(seg: str, cwd: Path) -> bool:
    for tok in _tokenize_loose(seg):
        if _is_active_protected_target(tok, cwd):
            return True
    return False


def _has_code_write_call(text: str) -> bool:
    """判断代码片段是否含真实写文件调用（只读 open(...).read() 不算写入）。"""
    low = text.lower()
    if any(f in low for f in CODE_WRITE_FUNCS) or any(v in low for v in SHELL_WRITE_VERBS):
        return True
    return "open(" in low and any(m in low for m in ("'w", '"w', "'a", '"a', "'x", '"x', "'r+", '"r+'))


def _script_line_writes_protected(line: str) -> bool:
    """单行级判定 shell 脚本是否在写受保护文件（排除 `->` 类型注解与纯文本提及）。"""
    if not _mentions_protected_filename(line):
        return False
    if _has_code_write_call(line):
        return True
    unq = _strip_quoted_strings(line).replace("->", "").replace("2>&1", "")
    return ">" in unq


def _unquote_token(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        return tok[1:-1]
    return tok


def _extract_python_c_codes(seg: str) -> list[str]:
    """提取命令段里 python/py -c 的内联 Python 源码（引号内分号不被拆断）。"""
    try:
        raw_toks = shlex.split(seg, posix=False)
    except ValueError:
        return []
    toks = [_unquote_token(t) for t in raw_toks]
    codes: list[str] = []
    for i, tok in enumerate(toks):
        base = tok.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base.endswith(".exe"):
            base = base[:-4]
        is_py = base in ("python", "python3", "py") or base.startswith("python3.")
        if not is_py:
            continue
        for j in range(i + 1, len(toks) - 1):
            if toks[j] == "-c":
                codes.append(toks[j + 1])
                break
    return codes


def _is_archive_path_str(raw: str | None) -> bool:
    return bool(raw) and "archive" in Path(raw).parts  # type: ignore[arg-type]


def _py_resolved_name(node, aliases: dict) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = _py_resolved_name(node.value, aliases)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def _py_path_expr(node, env: dict, aliases: dict, cwd: Path) -> str | None:
    """尽力静态求值路径表达式（字符串常量、变量、Path(...)、'/' 或 '+' 拼接、os.getcwd()）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return env.get(node.id)
    if isinstance(node, ast.BinOp):
        left = _py_path_expr(node.left, env, aliases, cwd)
        right = _py_path_expr(node.right, env, aliases, cwd)
        if isinstance(node.op, ast.Add) and left is not None and right is not None:
            return left + right
        if isinstance(node.op, ast.Div) and left and right:
            return left.rstrip("/\\") + "/" + right.lstrip("/\\")
        return None
    if isinstance(node, ast.Call):
        dname = _py_resolved_name(node.func, aliases)
        if dname in ("os.getcwd", "Path.cwd", "pathlib.Path.cwd"):
            return str(cwd)
        last = dname.rsplit(".", 1)[-1]
        if last in ("Path", "PurePath", "PosixPath", "WindowsPath", "PurePosixPath", "PureWindowsPath") and node.args:
            parts = [_py_path_expr(a, env, aliases, cwd) for a in node.args]
            if any(p is None for p in parts):
                return None
            joined = parts[0]
            for nxt in parts[1:]:
                joined = joined.rstrip("/\\") + "/" + nxt.lstrip("/\\")  # type: ignore[union-attr]
            return joined
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("resolve", "absolute") and not node.args:
            return _py_path_expr(node.func.value, env, aliases, cwd)
    return None


def _py_open_info(node, env: dict, aliases: dict, cwd: Path) -> tuple[str | None, str | None] | None:
    """若节点是 open(...) 或 Path(...).open(...)，返回 (目标路径字符串, mode字符串或None未知)；非 open 返回 None。"""
    if not isinstance(node, ast.Call):
        return None
    path_node = None
    mode_node = None
    if isinstance(node.func, ast.Name) and _py_resolved_name(node.func, aliases) in ("open", "io.open", "builtins.open"):
        if node.args:
            path_node = node.args[0]
        if len(node.args) >= 2:
            mode_node = node.args[1]
        for kw in node.keywords:
            if kw.arg == "file":
                path_node = kw.value
            elif kw.arg == "mode":
                mode_node = kw.value
    elif isinstance(node.func, ast.Attribute) and node.func.attr == "open":
        path_node = node.func.value
        if node.args:
            mode_node = node.args[0]
        for kw in node.keywords:
            if kw.arg == "mode":
                mode_node = kw.value
    else:
        return None
    path_str = _py_path_expr(path_node, env, aliases, cwd) if path_node is not None else None
    mode_str = _py_path_expr(mode_node, env, aliases, cwd) if mode_node is not None else "r"
    return path_str, mode_str


def _python_fallback_protected_write(code: str, cwd: Path) -> str | None:
    """AST 解析失败（非纯 Python 语法等）时的保守兜底。"""
    if not _mentions_protected_filename(code) and not _mentions_agile_protected_path(code, cwd):
        return None
    unq_low = _strip_quoted_strings(code).lower().replace("->", "").replace("2>&1", "")
    has_write = (
        _has_code_write_call(code)
        or any(tok in code for tok in ("os.remove", "os.unlink", "shutil.move", "shutil.rmtree", "os.rename", "os.replace"))
        or ">" in unq_low
    )
    if has_write:
        return "代码片段含写入/删除受保护文件特征"
    return None


def _detect_python_protected_write(code: str, cwd: Path) -> str | None:
    """用标准库 ast 精确识别 Python 代码对受保护文件的写入/删除/移走（只读读取与普通文本提及不误伤）。"""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return _python_fallback_protected_write(code, cwd)

    aliases: dict[str, str] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                local = a.asname or a.name.split(".")[0]
                aliases[local] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom):
            mod = n.module or ""
            for a in n.names:
                local = a.asname or a.name
                aliases[local] = f"{mod}.{a.name}" if mod else a.name

    env: dict[str, str] = {}
    assign_nodes = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
    ]
    for _pass in range(2):
        for n in assign_nodes:
            val = _py_path_expr(n.value, env, aliases, cwd)  # type: ignore[attr-defined]
            if val is not None:
                env[n.targets[0].id] = val  # type: ignore[index,assignment]

    write_handles: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            info = _py_open_info(n.value, env, aliases, cwd)
            if info and info[0] and info[1] and _is_active_protected_target(info[0], cwd) and any(c in info[1] for c in ("w", "a", "x", "+")):
                write_handles.add(n.targets[0].id)  # type: ignore[union-attr]
        elif isinstance(n, ast.With):
            for item in n.items:
                info = _py_open_info(item.context_expr, env, aliases, cwd)
                if info and info[0] and info[1] and _is_active_protected_target(info[0], cwd) and any(c in info[1] for c in ("w", "a", "x", "+")):
                    if isinstance(item.optional_vars, ast.Name):
                        write_handles.add(item.optional_vars.id)

    def path_protected(raw: str | None) -> bool:
        return bool(raw) and _is_active_protected_target(raw, cwd)  # type: ignore[arg-type]

    def arg_path(node, idx: int) -> str | None:
        if len(node.args) > idx:
            return _py_path_expr(node.args[idx], env, aliases, cwd)
        return None

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        info = _py_open_info(node, env, aliases, cwd)
        if info is not None and info[1] and path_protected(info[0]) and any(c in info[1] for c in ("w", "a", "x", "+")):
            return f"open(..., {info[1]!r}) 写入 {info[0]}"

        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in ("write_text", "write_bytes", "unlink"):
                rp = _py_path_expr(node.func.value, env, aliases, cwd)
                if path_protected(rp):
                    return f"{rp} 调用 .{attr}()"
            elif attr == "rename":
                rp = _py_path_expr(node.func.value, env, aliases, cwd)
                dst_s = arg_path(node, 0)
                if path_protected(rp) and not _is_archive_path_str(dst_s):
                    return f"Path.rename 移走 {rp}"
                if path_protected(dst_s):
                    return f"Path.rename 覆盖 {dst_s}"
            elif attr in ("write", "writelines"):
                if isinstance(node.func.value, ast.Name) and node.func.value.id in write_handles:
                    return "向受保护文件的写句柄写入内容"

        dname = _py_resolved_name(node.func, aliases)
        if dname in ("os.remove", "os.unlink", "os.truncate"):
            if path_protected(arg_path(node, 0)):
                return f"{dname} 删除 {arg_path(node, 0)}"
        elif dname in ("os.rename", "os.replace", "shutil.move"):
            src_s = arg_path(node, 0)
            dst_s = arg_path(node, 1)
            if path_protected(dst_s):
                return f"{dname} 覆盖 {dst_s}"
            if path_protected(src_s) and not _is_archive_path_str(dst_s):
                return f"{dname} 移走 {src_s}"
        elif dname in ("shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.copytree"):
            if path_protected(arg_path(node, 1)):
                return f"{dname} 覆盖 {arg_path(node, 1)}"
        elif dname == "shutil.rmtree":
            if path_protected(arg_path(node, 0)):
                return f"shutil.rmtree 删除 {arg_path(node, 0)}"
        elif dname in ("os.system", "os.popen", "subprocess.run", "subprocess.call", "subprocess.Popen"):
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                for rt in _find_redirection_targets(node.args[0].value):
                    if _is_active_protected_target(rt, cwd):
                        return f"子进程 shell 重定向覆盖 {rt}"
    return None


def _find_ancestor_hub_root(start: Path) -> Path | None:
    try:
        base = start.resolve()
    except Exception:
        base = start
    for cur in (base, *base.parents):
        if (cur / DOCS_DIR).is_dir():
            return cur
    return None


def _segment_bash_block_reason(seg: str, cwd: Path) -> str | None:
    seg_unq = _strip_quoted_strings(seg)
    seg_unq_low = seg_unq.lower()

    # 0) git checkout / git restore 直接覆盖受保护文件工作区改动（--staged 放行；官方白名单不豁免）
    git_toks = _tokenize_loose(seg)
    cmd_head = git_toks[0].rsplit("/", 1)[-1].lower() if git_toks else ""
    if cmd_head == "git" and len(git_toks) >= 2 and git_toks[1] in ("checkout", "restore"):
        is_staged_only = git_toks[1] == "restore" and "--staged" in git_toks and "--worktree" not in git_toks
        if not is_staged_only:
            for tok in git_toks[2:]:
                if tok.startswith("-"):
                    continue
                clean_t = tok.strip("\"'`").rstrip("/\\")
                base_t = clean_t.replace("\\", "/").rsplit("/", 1)[-1]
                dir_p = Path(clean_t) if os.path.isabs(clean_t) else (cwd / clean_t)
                is_hub_dir = base_t in ("sprints", DOCS_DIR) and (dir_p.parent / DOCS_DIR).is_dir()
                is_wide_sweep = False
                if clean_t in (".", "*"):
                    is_wide_sweep = _find_ancestor_hub_root(cwd) is not None
                else:
                    try:
                        rp_t = dir_p.resolve()
                    except Exception:
                        rp_t = dir_p
                    hub_t = _find_ancestor_hub_root(dir_p)
                    if hub_t is not None and rp_t in (hub_t, hub_t / DOCS_DIR, hub_t / "sprints", hub_t / DOCS_DIR / "sprints"):
                        is_wide_sweep = True
                if _is_active_protected_target(clean_t, cwd) or is_hub_dir or is_wide_sweep:
                    return f"git {git_toks[1]} 会直接覆盖受保护文件/目录「{clean_t}」的工作区内容"

    # 1) 真实 shell 重定向 / tee 目标是受保护文件：即便前面是官方子命令也绝不放行
    for rt in _find_redirection_targets(seg):
        if _is_active_protected_target(rt, cwd):
            return f"重定向将直接覆盖受保护文件 {rt}"
    tee_t = _tee_protected_target(seg, cwd)
    if tee_t:
        return f"tee 将直接覆盖受保护文件 {tee_t}"

    # 2) 官方受控子命令本身：豁免内部文件写入与外部脚本扫描（上面两类直接覆盖已拦截）
    if _segment_is_official_agile(seg):
        return None

    # 3) 非官方命令的内联 Python 写入/删除（AST 精确判定）与 shell 写入动词
    for code in _extract_python_c_codes(seg):
        ev = _detect_python_protected_write(code, cwd)
        if ev:
            return f"内联 Python 代码写入/删除受保护文件（{ev}）"
    if _mentions_agile_protected_path(seg, cwd) or (_mentions_protected_filename(seg) and ((cwd / DOCS_DIR).is_dir() or cwd.name == DOCS_DIR)):
        has_shell_verb = any(v in seg_unq_low for v in SHELL_WRITE_VERBS)
        if has_shell_verb:
            return "命令直接写入受保护文件"

    # cp / mv / rm 按源与目标路径精确区分（posix=False 保留 Windows 反斜杠，再剥外层引号）
    try:
        argv_seg = [a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'" else a for a in shlex.split(seg, posix=False)]
    except ValueError:
        argv_seg = seg.split()
    if argv_seg:
        cmd0 = argv_seg[0].rsplit("/", 1)[-1].lower()
        if cmd0 == "sudo" and len(argv_seg) > 1:
            cmd0 = argv_seg[1].rsplit("/", 1)[-1].lower()
            argv_seg = argv_seg[1:]
        pos_args = [a for a in argv_seg[1:] if not a.startswith("-")]
        if cmd0 in ("cp", "copy-item") and len(pos_args) >= 2:
            dst = pos_args[-1]
            if _is_active_protected_target(dst, cwd):
                return f"cp 将覆盖活跃受保护文件 {dst}（只读备份到其他目录不受限）"
        elif cmd0 in ("mv", "move-item") and len(pos_args) >= 2:
            dst = pos_args[-1]
            dst_parts = Path(dst).parts
            is_archive_move = "archive" in dst_parts or "archive" in Path(dst).parent.name
            src_name = Path(pos_args[0]).name
            is_done_processed_rename = (
                src_name.startswith("sprint-")
                and src_name.endswith(DONE_SUFFIX)
                and dst.endswith(DONE_PROCESSED_SUFFIX)
            )
            if is_archive_move or is_done_processed_rename:
                pass  # 归档搬移或官方 .done.json -> .done.processed.json 改名放行
            elif _is_active_protected_target(dst, cwd):
                return f"mv 将覆盖活跃受保护文件 {dst}"
            elif _is_active_protected_target(pos_args[0], cwd):
                return f"mv 将移走活跃受保护文件 {pos_args[0]}（归档请移入 archive/ 目录）"
        elif cmd0 in ("rm", "del", "remove-item"):
            for a in pos_args:
                if _is_active_protected_target(a, cwd):
                    return f"删除命令将移除受保护文件 {a}"

    # 间接脚本写入：.py 用 AST 精确判定写入目标（支持跨行与变量引用、不误伤纯文本提及），.sh/.ps1 逐行检查
    for script_rel in _find_inline_script_paths(seg):
        sp = Path(script_rel)
        path = sp if sp.is_absolute() else (cwd / sp)
        try:
            if path.is_file() and path.stat().st_size <= 262144:
                content = path.read_text(encoding="utf-8", errors="replace")
                if script_rel.lower().endswith(".py"):
                    ev = _detect_python_protected_write(content, cwd)
                    if ev:
                        return f"脚本 {script_rel} 内含写入/删除受保护文件的逻辑（{ev}）"
                else:
                    for line in content.splitlines():
                        if _script_line_writes_protected(line):
                            return f"脚本 {script_rel} 内含直接写入受保护文件的逻辑（{line.strip()[:80]}）"
        except OSError:
            continue
    return None


def _split_shell_segments(command: str) -> list[str]:
    """仅在引号外按 && / || / ; / 换行 / 管道切分 shell 子句。

    避免把 python -c "step1(); write_text(...)" 引号内的分号切断后丢失解释器前缀而漏检。
    """
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    i = 0
    while i < len(command):
        ch = command[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\" and quote != "'":
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "&" and i + 1 < len(command) and command[i + 1] == "&":
            segments.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch == "|":
            # || 或 | 均切分子句（防止 x | tee 受保护文件 绕过）
            step = 2 if (i + 1 < len(command) and command[i + 1] == "|") else 1
            segments.append("".join(buf))
            buf = []
            i += step
            continue
        if ch in (";", "\n"):
            segments.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    segments.append("".join(buf))
    return segments


def hook_pre_bash() -> None:
    payload = read_stdin_json()
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    command = str(tool_input.get("command") or tool_input.get("cmd") or "")
    if not command.strip():
        return
    cwd = payload_root(payload)
    # 不再要求会话 cwd 下直接存在 agile-docs（跨仓执行 cwd 在外部代码仓/中枢子目录时同样要防直写中枢文件）；
    # 非敏捷项目的普通同名文件由 _is_active_protected_target 精确排除。
    hub_root = hub_root_for_file(cwd / "sprints", cwd) if not (cwd / DOCS_DIR).is_dir() else cwd
    if not (hub_root / DOCS_DIR).is_dir():
        hub_root = cwd
    for seg in _split_shell_segments(command):
        seg = seg.strip()
        if not seg:
            continue
        reason = _segment_bash_block_reason(seg, cwd)
        if reason:
            plugin_scripts = PLUGIN_ROOT / "scripts" / "agile.py"
            emit_block(
                f"[agile] {reason}（Bash 直写会绕过 Write/Edit 后的校验）。\n"
                f"请改用受控方式：\n"
                f"  · 改 Backlog / decisions：py -3 \"{plugin_scripts}\" backlog-patch --input <ops.json> --root \"{hub_root}\"\n"
                f"  · 生成 Sprint 与任务卡：py -3 \"{plugin_scripts}\" sprint-render --input <spec.json> --root \"{hub_root}\"\n"
                f"  · 写回执（*.receipt.json）请用 Write 工具直写以触发写后校验；只读检查请用 `check` 或 Read 工具。"
            )
            return


# ── 命令行 ──────────────────────────────────────────────────────────────────
USAGE = """agile.py —— Backlog 校验、统计、ADR 视图、漂移检测与关轮聚合（标准库 only，零正则）

  stats      [中枢根]                                  打印统计（每次全量重算，已撤回不计入）
  review     [中枢根]                                  只读列出长期未完成（待开发）、Sprint 历史与复核状态
  check      [中枢根]                                  结构校验 + Sprint 对账 + 回填/回执 + ADR/仓库/跨文件引用与新鲜度，有问题返回 1
  trend      [中枢根]                                  已关闭 Sprint 趋势：承诺/完成条数（含 S/M/L）、顺延与反复顺延
  report     [中枢根]                                  一页纸状态：战略/Backlog/风险/发布/决策/仓库/趋势
  brief      [中枢根]                                  打印当前阶段与每轮基础注入原文（排查 hook 用）
  adr-active [中枢根] [--stdout]                       从 ADR.md 生成只读生效视图 agile-docs/ADR-ACTIVE.md
  drift      [中枢根] [--fetch] [--base <ref>]         查看各注册仓库自 last_sha 起的增量提交（不修改任何文件）
             [--mark <repo> <sha>]                     原子更新 repos.json 中指定仓库的 last_sha 游标
  close      [Sprint主名] [中枢根] [--move ID]...      聚合回执生成 .done.json 并按条件推进 repos.json 的 last_sha
             [--no-advance-sha]                        仅生成 .done.json，不自动推进 last_sha
             （有「多仓分发与回执」简表时：跨仓条目须所有应承接仓回执 items 覆盖，否则拒绝 close，--move 可顺延）
  sprint-render --input <spec.json> [--root 中枢根]      受控生成 Sprint manifest(.json) + MD 视图 + prompts（同源逐字一致）
  sprint-set-status <序号或主名> <planned|closed> [--root 中枢根] [--result 说明]
                                                       只改 manifest JSON 的 status/execution_result（完全不改写 .md）
  sprint-migrate [序号或主名] [--root 中枢根]          把存量纯 .md Sprint 迁移生成 manifest（保留原 .md 字节，对齐 prompt）
  backlog-patch --input <ops.json> [--root 中枢根]      受控增改 backlog.json / decisions.json（校验 refs/detail/ID 回显，先校验后落盘）

  hook-post-write                                      hook 入口：写完文件后校验（decision:block = 需要模型处理）
  hook-pre-bash                                        hook 入口：Bash 写受保护文件前拦截（引导改用受控子命令）
  hook-session                                         hook 入口：会话开始注入敏捷状态
  hook-prompt                                          hook 入口：每轮判断本轮要不要走敏捷流程
"""


def resolve(root_arg: str | None) -> tuple[Path, Path, Path]:
    root = Path(root_arg) if root_arg else Path.cwd()
    docs = root / DOCS_DIR
    return root, docs / BACKLOG_JSON, docs / BACKLOG_MD


def read_backlog(json_path: Path) -> tuple[dict | None, str]:
    if not json_path.exists():
        return None, f"找不到 {json_path}"
    data = load_json(json_path)
    return (data, "") if data is not None else (None, f"{json_path} 不是合法 JSON")


def cli_stats(root_arg: str | None) -> int:
    root, json_path, _md_path = resolve(root_arg)
    data, problem = read_backlog(json_path)
    if data is None:
        print(problem)
        print("  请检查 agile-docs/backlog.json（口径见 agile-backlog/references/backlog-rules.md）")
        return 1
    print("\n".join(render_stats_lines(compute_stats(data))))
    report = collect_backlog_age(data, scan_sprints(root), date.today())
    for line in backlog_age_summary(report):
        print("- " + line)
    for line in render_side_lines(root):
        print(line)
    return 0


def cli_review(root_arg: str | None) -> int:
    root, json_path, _md_path = resolve(root_arg)
    data, problem = read_backlog(json_path)
    if data is None:
        print(problem)
        print("  请检查 agile-docs/backlog.json（口径见 agile-backlog/references/backlog-rules.md）")
        return 1
    report = collect_backlog_age(data, scan_sprints(root), date.today())
    print("\n".join(render_review_lines(report)))
    return 0


def cli_check(root_arg: str | None) -> int:
    root, json_path, md_path = resolve(root_arg)
    problems: list[str] = ["Sprint 头：" + line for line in check_sprint_headers(root)]

    data, problem = read_backlog(json_path)
    if data is None:
        problems.append("结构：" + problem)
    else:
        errors, warnings = validate(data)
        problems.extend("结构：" + line for line in errors)
        problems.extend("规范：" + line for line in warnings)
        problems.extend("跨文件：" + line for line in check_sprint_consistency(root, data))
        problems.extend("跨文件：" + line for line in check_backlog_cross_refs(root, data))
        problems.extend("回填：" + line for line in check_done_files(root, data))

    rec_errors, rec_warnings = check_receipt_files(root, data)
    problems.extend("回执：" + line for line in rec_errors)
    problems.extend("规范[回执]：" + line for line in rec_warnings)

    for name in SIDE_FILES:
        path = root / DOCS_DIR / name
        if not path.exists():
            continue
        payload = load_json(path)
        if payload is None:
            problems.append(f"结构[{name}]：不是合法 JSON")
            continue
        errors, warnings = SIDE_VALIDATORS[name](payload, date.today())
        problems.extend(f"结构[{name}]：" + line for line in errors)
        problems.extend(f"规范[{name}]：" + line for line in warnings)
        problems.extend(f"跨文件[{name}]：" + line for line in check_side_refs(root, data, name))

    problems.extend(check_adr_files(root))
    problems.extend("新鲜度：" + line for line in check_doc_freshness(root))

    problems.extend(
        "回填：" + f"{p.name} 是旧格式 YAML，需转写为 .done.json（agent 一次性，含归档；脚本不提供 migrate）"
        for p in legacy_done_files(root)
    )

    if md_path.exists():
        print(f"提示：{md_path.name} 已不再生成（遗留产物，确认无自定义内容后可删除）")

    if not problems:
        stats = compute_stats(data)
        print(
            f"通过：{stats['total']} 条（{format_size_counts(stats['by_size'])}），"
            "结构 / 对账 / 回填 / 回执 / Sprint 头 / ADR / 仓库 / 小文件全过"
        )
        for line in render_side_lines(root):
            print(line)
        return 0
    print(f"发现 {len(problems)} 处问题：")
    for line in problems:
        print("  · " + line)
    return 1


def cli_trend(root_arg: str | None) -> int:
    root = Path(root_arg) if root_arg else Path.cwd()
    print("\n".join(render_trend_lines(root)))
    return 0


def cli_report(root_arg: str | None) -> int:
    root = Path(root_arg) if root_arg else Path.cwd()
    if not (root / DOCS_DIR).is_dir():
        print("没有 agile-docs/：项目未启用敏捷套件。")
        return 1
    print("\n".join(render_report_lines(root)))
    return 0


def cli_brief(root_arg: str | None) -> int:
    root = Path(root_arg) if root_arg else Path.cwd()
    if not (root / DOCS_DIR).is_dir():
        print("没有 agile-docs/：视为新项目，只在提问命中规划类词时提示一次入口（同会话一次）")
        return 0
    stage = detect_stage(root)
    brief = load_briefs().get(stage, "")
    print(f"阶段：{stage or '（未识别）'}")
    if not brief:
        print(f"⚠ {BRIEF_REL} 里没有 [{stage}] 块，注入会退化为「阶段说明缺失」")
    print()
    print(build_state_block(root))
    return 0


def cli_adr_active(args: list[str]) -> int:
    to_stdout = False
    positionals: list[str] = []
    for arg in args:
        if arg == "--stdout":
            to_stdout = True
        elif arg.startswith("-"):
            print(f"adr-active: 未知选项 {arg}")
            return 1
        else:
            positionals.append(arg)
    if len(positionals) > 1:
        print("用法：agile.py adr-active [中枢根] [--stdout]")
        return 1
    root = Path(positionals[0]) if positionals else Path.cwd()
    adr_path = root / DOCS_DIR / ADR_MD
    adr_text = read_text(adr_path) if adr_path.exists() else None
    if adr_text is None:
        print(f"找不到 {adr_path}")
        return 1
    rendered = render_adr_active(adr_text)
    if to_stdout:
        sys.stdout.write(rendered)
        return 0
    out_path = root / DOCS_DIR / ADR_ACTIVE_MD
    atomic_write_text(out_path, rendered)
    entries = parse_adr_entries(adr_text)
    active_count = sum(1 for entry in entries if entry["state"] == "Accepted")
    digest = adr_source_digest(adr_text)
    print(f"已生成 {out_path}（生效 {active_count} 条 / 共 {len(entries)} 条，摘要 {digest}）")
    return 0


def cli_drift(args: list[str]) -> int:
    fetch = False
    base_opt: str | None = None
    mark: tuple[str, str] | None = None
    positionals: list[str] = []
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg == "--fetch":
            fetch = True
            idx += 1
        elif arg == "--base":
            if idx + 1 >= len(args):
                print("drift: --base 需要参数 <ref>")
                return 1
            base_opt = args[idx + 1]
            idx += 2
        elif arg == "--mark":
            if idx + 2 >= len(args):
                print("drift: --mark 需要两个参数 <repo> <sha>")
                return 1
            mark = (args[idx + 1], args[idx + 2])
            idx += 3
        elif arg.startswith("-"):
            print(f"drift: 未知选项 {arg}")
            return 1
        else:
            positionals.append(arg)
            idx += 1
    if len(positionals) > 1:
        print("用法：agile.py drift [项目根] [--fetch] [--base <ref>] [--mark <repo> <sha>]")
        return 1

    root = Path(positionals[0]) if positionals else Path.cwd()
    repos_path = root / DOCS_DIR / REPOS_JSON
    if not repos_path.exists():
        print(f"找不到 {repos_path}：请先配置仓库注册表（repos.json, schema: 2）。")
        return 1
    payload = load_json(repos_path)
    if payload is None:
        print(f"{repos_path} 不是合法 JSON")
        return 1
    errors, _warnings = validate_repos(payload, date.today())
    if errors:
        print("repos.json 结构不合规：")
        for line in errors:
            print("  · " + line)
        return 1

    repos = payload["repos"]
    if mark is not None:
        mark_repo, mark_sha = mark
        mark_sha = mark_sha.strip()
        if not mark_sha:
            print("drift: --mark 的 sha 不能为空")
            return 1
        target_entry = next((entry for entry in repos if entry.get("id") == mark_repo), None)
        if target_entry is None:
            print(f"drift: repos.json 中找不到仓库「{mark_repo}」")
            return 1
        old_sha = target_entry.get("last_sha") or ""
        target_entry["last_sha"] = mark_sha
        atomic_write_text(repos_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        print(f"[{mark_repo}] last_sha 已更新：{old_sha or '（未设）'} -> {mark_sha}")
        return 0

    if not repos:
        print("repos.json 未登记任何仓库。")
        return 0

    for entry in repos:
        repo_id = entry["id"]
        raw_path = (entry.get("path") or "").strip()
        if not raw_path:
            print(f"[{repo_id}] 无本地路径/不可访问，请人工粘贴 git log --stat 摘要。")
            continue
        repo_path = resolve_repo_path(root, raw_path)
        if not _git_repo_accessible(repo_path):
            print(f"[{repo_id}] 无本地路径/不可访问，请人工粘贴 git log --stat 摘要。")
            continue
        if fetch:
            try:
                fres = run_git(repo_path, ["fetch"])
                if fres.returncode != 0:
                    print(f"[{repo_id}] 警告：git fetch 失败：{fres.stderr.strip()}")
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"[{repo_id}] 警告：git fetch 异常：{exc}")
        target = (entry.get("branch") or "").strip() or "HEAD"
        base = base_opt if base_opt is not None else (entry.get("last_sha") or "").strip()
        try:
            head_res = run_git(repo_path, ["rev-parse", "--short", target])
            head_sha = head_res.stdout.strip() if head_res.returncode == 0 else "unknown"
        except (OSError, subprocess.SubprocessError):
            head_sha = "unknown"
        if not base:
            print(
                f"[{repo_id}] 未设 last_sha，当前 HEAD={head_sha}；"
                f"请传 --base HEAD~10 查看或 --mark {repo_id} {head_sha} 初始化游标。"
            )
            continue
        try:
            check_res = run_git(repo_path, ["cat-file", "-e", f"{base}^{{commit}}"])
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"[{repo_id}] 无法检查基准提交 {base}：{exc}")
            continue
        if check_res.returncode != 0:
            print(
                f"[{repo_id}] 基准提交 {base} 不可达（可能已 rebase/force-push）；"
                f"请传 --base HEAD~10 查看或 --mark {repo_id} {head_sha} 重设游标。"
            )
            continue
        try:
            log_res = run_git(repo_path, ["log", "--no-merges", "--stat", f"{base}..{target}"])
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"[{repo_id}] git log 异常：{exc}")
            continue
        if log_res.returncode != 0:
            print(f"[{repo_id}] git log 失败：{log_res.stderr.strip()}")
            continue
        if not log_res.stdout.strip():
            print(f"[{repo_id}] 无增量变动（{base}..{target}）")
        else:
            print(f"[{repo_id}] {base}..{target}（HEAD={head_sha}）")
            print(log_res.stdout.rstrip())
    return 0


def cli_close(args: list[str]) -> int:
    forced_moves: list[str] = []
    advance_sha = True
    positionals: list[str] = []
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg == "--move":
            if idx + 1 >= len(args):
                print("close: --move 需要参数 <ID>")
                return 1
            move_id = args[idx + 1]
            if not is_item_id(move_id):
                print(f"close: --move 的 ID「{move_id}」不合规（T-/F-/C-/B- + 3~4 位数字）")
                return 1
            forced_moves.append(move_id)
            idx += 2
        elif arg == "--no-advance-sha":
            advance_sha = False
            idx += 1
        elif arg.startswith("-"):
            print(f"close: 未知选项 {arg}")
            return 1
        else:
            positionals.append(arg)
            idx += 1

    if len(positionals) == 0:
        sprint_stem = None
        root = Path.cwd()
    elif len(positionals) == 1:
        if Path(positionals[0]).is_dir():
            sprint_stem = None
            root = Path(positionals[0])
        else:
            sprint_stem = positionals[0]
            root = Path.cwd()
    elif len(positionals) == 2:
        sprint_stem = positionals[0]
        root = Path(positionals[1])
    else:
        print("用法：agile.py close [Sprint主名] [中枢根] [--move ID]... [--no-advance-sha]")
        return 1

    sprints = scan_sprints(root)
    if sprint_stem is not None:
        normalized_stem = sprint_stem[:-5] if sprint_stem.endswith(".json") else (
            sprint_stem[:-3] if sprint_stem.endswith(".md") else sprint_stem
        )
        matches = [row for row in sprints if row[1] == normalized_stem]
        if not matches:
            print(f"close: 找不到 Sprint「{normalized_stem}」")
            return 1
        if len(matches) > 1:
            print(f"close: 找到多个同名 Sprint「{normalized_stem}」，请先清理重复文件")
            return 1
        selected = matches[0]
    else:
        active = [row for row in sprints if sprint_status(row[2]) != "closed"]
        if len(active) == 0:
            print("close: 找不到活跃 Sprint，请显式指定 Sprint 主名。")
            return 1
        if len(active) > 1:
            stems = "、".join(row[1] for row in active)
            print(f"close: 存在多个活跃 Sprint，请显式指定 Sprint 主名：{stems}")
            return 1
        selected = active[0]

    sprint_path, stem, _meta, task_items = selected
    task_ids: list[str] = []
    seen_task: set[str] = set()
    for ident, _size in task_items:
        if ident not in seen_task:
            task_ids.append(ident)
            seen_task.add(ident)

    unknown_moves = [ident for ident in forced_moves if ident not in seen_task]
    if unknown_moves:
        print(f"close: --move 包含不在 {stem} 任务清单中的 ID：{'、'.join(unknown_moves)}")
        return 1

    seq = sprint_number(stem)
    if not seq:
        print(f"close: 无法从 Sprint 主名「{stem}」提取序号")
        return 1

    receipt_dir = sprint_path.parent / "receipts" / seq
    manifest_path = sprint_path.parent / f"{stem}.json"
    manifest_obj = None
    if manifest_path.exists():
        manifest_obj, m_err = load_sprint_manifest(manifest_path)
        if manifest_obj is None:
            print(f"close: Sprint manifest 校验失败：{m_err}")
            return 1

    def _resolve_declared_receipt(rel_receipt: str, fallback_name: str) -> Path:
        if rel_receipt:
            rp = Path(rel_receipt)
            if rp.is_absolute():
                return rp
            cand_root = root / rp
            if cand_root.is_file():
                return cand_root
            cand_local = sprint_path.parent / rp
            if cand_local.is_file():
                return cand_local
            return cand_root
        return receipt_dir / fallback_name

    receipt_paths: list[Path] = []
    expected_repo_by_path: dict[str, str] = {}
    if manifest_obj is not None and manifest_obj.get("assignments"):
        declared: list[tuple[Path, str]] = []
        for entry in manifest_obj["assignments"]:
            rrepo = entry["repo"]
            rp = _resolve_declared_receipt(str(entry.get("receipt") or ""), f"{rrepo}{RECEIPT_SUFFIX}")
            declared.append((rp, rrepo))
        seen_rp: set[str] = set()
        for rp, rrepo in declared:
            key = str(rp.resolve())
            if key in seen_rp:
                continue
            seen_rp.add(key)
            expected_repo_by_path[key] = rrepo
            if rp.is_file():
                receipt_paths.append(rp)
            else:
                print(f"提示：manifest 声明的回执尚未提交：{rp}（仓 {rrepo}）")
        # 目录里其余未声明的残留/测试回执不参与计票
        if receipt_dir.is_dir():
            for extra in sorted(receipt_dir.iterdir()):
                if not (extra.is_file() and extra.name.endswith(RECEIPT_SUFFIX)):
                    continue
                if str(extra.resolve()) not in seen_rp:
                    print(f"警告：忽略未在 manifest 回执清单中的文件（不参与计票）：{extra.name}")
    elif receipt_dir.is_dir():
        receipt_paths = sorted(
            path for path in receipt_dir.iterdir() if path.is_file() and path.name.endswith(RECEIPT_SUFFIX)
        )
    if not receipt_paths:
        print(f"找不到回执文件（{receipt_dir}/*{RECEIPT_SUFFIX}）。单仓模式请直接编写 {stem}{DONE_SUFFIX}。")
        return 1

    backlog_path = root / DOCS_DIR / BACKLOG_JSON
    backlog = load_json(backlog_path) if backlog_path.exists() else None
    known_items = {item["id"] for _p, item in iter_items(backlog) if item.get("id")} if backlog is not None else None
    by_stem, by_seq = build_sprint_task_maps(root)
    known_repos = load_repo_ids(root)

    receipts: list[tuple[Path, dict]] = []
    fatal_errors: list[str] = []
    nonfatal_warnings: list[str] = []
    for path in receipt_paths:
        rec_errors, rec_warnings = inspect_receipt(path, known_items, by_stem, by_seq, known_repos)
        fatal_errors.extend(rec_errors)
        nonfatal_warnings.extend(rec_warnings)
        loaded_once = load_json(path)
        exp_repo = expected_repo_by_path.get(str(path.resolve()))
        if exp_repo and loaded_once and loaded_once.get("repo") != exp_repo:
            fatal_errors.append(f"{path.name} 的 repo「{loaded_once.get('repo')}」与 manifest 声明的承接仓「{exp_repo}」不一致")
        if not rec_errors:
            loaded = load_json(path)
            if loaded is None:
                fatal_errors.append(f"{path.name} 不是合法 JSON")
                continue
            for entry in loaded.get("items") or []:
                if loaded.get("result") == "completed" and entry not in seen_task:
                    fatal_errors.append(f"{path.name}（completed）包含不在 {stem} 任务清单中的 {entry}")
            receipts.append((path, loaded))

    if fatal_errors:
        print(f"close: 回执校验失败（{len(fatal_errors)} 处）：")
        for line in fatal_errors:
            print("  · " + line)
        return 1

    for line in nonfatal_warnings:
        print(f"警告：{line}")

    print(f"回执汇总（{stem}，共 {len(receipts)} 份）：")
    item_results: dict[str, list[str]] = {ident: [] for ident in task_ids}
    merged_feedback: list[dict] = []
    seen_feedback: set[str] = set()
    by_repo: dict[str, list[dict]] = {}

    for path, rec in receipts:
        unit = path.name[: -len(RECEIPT_SUFFIX)]
        repo_id = rec["repo"]
        items_str = "、".join(rec["items"])
        checks_str = (rec.get("checks") or "").strip() or "（无）"
        changed_str = "、".join(rec.get("changed_files") or []) or "（无）"
        contract_str = (rec.get("contract_changed") or "").strip() or "无"
        print(
            f"- {unit}｜repo={repo_id}｜result={rec['result']}｜items={items_str}｜"
            f"checks={checks_str}｜changed_files={changed_str}｜contract_changed={contract_str}"
        )
        for ident in rec["items"]:
            if ident in item_results:
                item_results[ident].append(rec["result"])
        for entry in rec.get("feedback") or []:
            key = json.dumps(entry, ensure_ascii=False, sort_keys=True)
            if key not in seen_feedback:
                seen_feedback.add(key)
                merged_feedback.append(entry)
        by_repo.setdefault(repo_id, []).append(rec)

    forced_move_set = set(forced_moves)
    brief = manifest_brief(manifest_obj) if manifest_obj is not None else parse_multi_repo_brief(read_text(sprint_path) or "")
    expected: dict[str, list[str]] = {}
    covered: dict[str, set[str]] = {}
    repos_with_receipt: set[str] = set()
    result_by_repo: dict[str, list[str]] = {}
    if brief:
        for repo_id, info in brief.items():
            for ident in info["items"]:
                if ident in seen_task and repo_id not in expected.setdefault(ident, []):
                    expected[ident].append(repo_id)
        for _path, rec in receipts:
            rrepo = rec["repo"]
            repos_with_receipt.add(rrepo)
            result_by_repo.setdefault(rrepo, []).append(rec["result"])
            covered.setdefault(rrepo, set()).update(rec["items"])

        # 1) 条目归属核对：非应承接仓不得在 items 中代报该条目（含单仓条目被别仓回执代投票）
        ownership_problems: list[str] = []
        for path, rec in receipts:
            rrepo = rec["repo"]
            for ident in rec["items"]:
                if ident in expected and rrepo not in expected[ident]:
                    ownership_problems.append(
                        f"{path.name}（repo={rrepo}）的 items 代报了分配给仓「{'、'.join(expected[ident])}」的条目 {ident}"
                    )
        if ownership_problems:
            print(f"close: 回执条目归属不符，拒绝生成 {stem}{DONE_SUFFIX}（{len(ownership_problems)} 处）：")
            for line in ownership_problems:
                print("  · " + line)
            print("处理：修正对应回执的 items（只列本仓承接的条目）；确需改派归属请先调整 manifest/简表。")
            return 1

        # 2) 覆盖核对：跨仓（≥2 仓）须全部应承接仓覆盖；单仓已交 completed 回执但漏列该条目也拒绝静默顺延
        incomplete: list[str] = []
        for ident in task_ids:
            repos = expected.get(ident, [])
            if not repos or ident in forced_move_set:
                continue
            if len(repos) >= 2:
                missing_repos = [
                    r for r in repos
                    if r not in repos_with_receipt or ident not in covered.get(r, set())
                ]
                if missing_repos:
                    incomplete.append(
                        f"{ident}：缺 {', '.join(missing_repos)} 的回执覆盖（应承接仓库：{'、'.join(repos)}）"
                    )
            else:
                r0 = repos[0]
                # 单仓：该仓已交回执且顶层 result 全为 completed，却漏列本仓承接条目 -> 拒绝静默顺延（防止漏列推 sha）
                if (
                    r0 in repos_with_receipt
                    and all(res == "completed" for res in result_by_repo.get(r0, []))
                    and ident not in covered.get(r0, set())
                ):
                    incomplete.append(f"{ident}：单仓承接仓 {r0} 的回执为 completed，但 items 未列出该条目")
        if incomplete:
            print(
                f"close: 承接覆盖不完整，拒绝生成 {stem}{DONE_SUFFIX}（{len(incomplete)} 个条目未被应承接回执正确覆盖）："
            )
            for line in incomplete:
                print("  · " + line)
            print("处理：补齐对应仓库回执并在 items 中列出该 ID，或显式传 --move <ID> 顺延。")
            return 1
    elif len(task_ids) > 0 and manifest_obj is None:
        print("提示：未解析到「多仓分发与回执」简表（单仓或无简表），按现有回执 items 聚合。")

    completed: list[str] = []
    moved_next: list[str] = []
    for ident in task_ids:
        results = item_results[ident]
        if ident not in forced_move_set and results and all(res == "completed" for res in results):
            completed.append(ident)
        else:
            moved_next.append(ident)

    done_payload = {
        "completed": completed,
        "moved_next": moved_next,
        "feedback": merged_feedback,
    }
    done_path = sprint_path.parent / f"{stem}{DONE_SUFFIX}"
    atomic_write_text(done_path, json.dumps(done_payload, ensure_ascii=False, indent=2) + "\n")
    print(f"已生成回填文件：{done_path}（完成 {len(completed)} 条，顺延 {len(moved_next)} 条，feedback {len(merged_feedback)} 条）")

    if advance_sha:
        repos_path = root / DOCS_DIR / REPOS_JSON
        if repos_path.exists():
            repos_payload = load_json(repos_path)
            if repos_payload is None:
                print(f"警告：{repos_path} 不是合法 JSON，跳过 last_sha 推进。")
            else:
                repo_errors, _rw = validate_repos(repos_payload, date.today())
                if repo_errors:
                    print("警告：repos.json 结构不合规，跳过 last_sha 推进。")
                else:
                    repo_index = {entry["id"]: entry for entry in repos_payload["repos"]}
                    updated = False
                    print("last_sha 推进：")
                    for repo_id, repo_receipts in by_repo.items():
                        reasons: list[str] = []
                        if not all(r["result"] == "completed" for r in repo_receipts):
                            reasons.append("含 partial/blocked")
                        if any(bool((r.get("contract_changed") or "").strip()) for r in repo_receipts):
                            reasons.append("含 contract_changed")
                        # 有 assignments/简表归属时按仓拦截本仓顺延项；无归属信息的存量 Sprint 按各仓回执 result 自行判定
                        moved_for_repo = [
                            ident for ident in moved_next
                            if not expected or ident not in expected or repo_id in expected.get(ident, [])
                        ] if expected else []
                        if moved_for_repo:
                            reasons.append(f"含顺延未完成条目（{'、'.join(moved_for_repo)}）")
                        if reasons:
                            print(
                                f"  {repo_id}: 未自动推进 last_sha（{'、'.join(reasons)}），"
                                f"请人工核对后执行 agile.py drift --mark {repo_id} <sha>"
                            )
                            continue
                        entry = repo_index.get(repo_id)
                        if entry is None:
                            print(f"  {repo_id}: 未在 repos.json 注册，未自动推进 last_sha")
                            continue
                        raw_path = (entry.get("path") or "").strip()
                        if not raw_path:
                            print(
                                f"  {repo_id}: 无本地路径，未自动推进 last_sha，"
                                f"请人工核对后执行 agile.py drift --mark {repo_id} <sha>"
                            )
                            continue
                        repo_path = resolve_repo_path(root, raw_path)
                        if not _git_repo_accessible(repo_path):
                            print(
                                f"  {repo_id}: 本地路径不可访问，未自动推进 last_sha，"
                                f"请人工核对后执行 agile.py drift --mark {repo_id} <sha>"
                            )
                            continue
                        target = (entry.get("branch") or "").strip() or "HEAD"
                        try:
                            rev = run_git(repo_path, ["rev-parse", target])
                        except (OSError, subprocess.SubprocessError) as exc:
                            print(
                                f"  {repo_id}: 读取 {target} 提交失败（{exc}），未自动推进 last_sha，"
                                f"请人工核对后执行 agile.py drift --mark {repo_id} <sha>"
                            )
                            continue
                        if rev.returncode != 0 or not rev.stdout.strip():
                            print(
                                f"  {repo_id}: 无法解析 {target}，未自动推进 last_sha，"
                                f"请人工核对后执行 agile.py drift --mark {repo_id} <sha>"
                            )
                            continue
                        old_sha = entry.get("last_sha") or ""
                        new_sha = rev.stdout.strip()
                        entry["last_sha"] = new_sha
                        updated = True
                        print(f"  {repo_id}: {old_sha or '（未设）'} -> {new_sha}")
                    if updated:
                        atomic_write_text(repos_path, json.dumps(repos_payload, ensure_ascii=False, indent=2) + "\n")
    return 0


COMMANDS = {
    "stats": cli_stats,
    "review": cli_review,
    "check": cli_check,
    "trend": cli_trend,
    "report": cli_report,
    "brief": cli_brief,
}


def log_hook_error() -> None:
    if not os.environ.get("AGILE_DEBUG"):
        return
    try:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with (Path(tempfile.gettempdir()) / "agile-hook.log").open("a", encoding="utf-8") as fh:
            fh.write(f"--- {stamp} {sys.argv[1] if len(sys.argv) > 1 else ''}\n")
            traceback.print_exc(file=fh)
    except BaseException:
        pass


def main(argv: list[str]) -> int:
    _init_io()
    command = argv[1] if len(argv) > 1 else "help"
    if command in ("help", "-h", "--help"):
        print(USAGE)
        return 0
    if command == "hook-post-write":
        hook_post_write()
        return 0
    if command == "hook-pre-bash":
        hook_pre_bash()
        return 0
    if command == "sprint-render":
        return cli_sprint_render(argv[2:])
    if command == "sprint-set-status":
        return cli_sprint_set_status(argv[2:])
    if command == "sprint-migrate":
        return cli_sprint_migrate(argv[2:])
    if command == "backlog-patch":
        return cli_backlog_patch(argv[2:])
    if command == "hook-session":
        hook_session()
        return 0
    if command == "hook-prompt":
        hook_prompt()
        return 0
    if command == "adr-active":
        return cli_adr_active(argv[2:])
    if command == "drift":
        return cli_drift(argv[2:])
    if command == "close":
        return cli_close(argv[2:])
    handler = COMMANDS.get(command)
    if handler is None:
        print(USAGE)
        return 1
    root_arg = argv[2] if len(argv) > 2 and not argv[2].startswith("-") else None
    return handler(root_arg)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "help"
    if mode.startswith("hook-"):
        try:
            main(sys.argv)
        except BaseException:
            log_hook_error()
        sys.exit(0)
    sys.exit(main(sys.argv))
