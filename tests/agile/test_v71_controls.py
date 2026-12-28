#!/usr/bin/env python3
"""agile 7.1.0 回归：跨仓 close 承接完整性、状态双兼容、清单分节、sprint-render / backlog-patch 与 PreToolUse Bash 拦截。

运行：python -B tests/agile/test_v71_controls.py（仅标准库，Python 3.9+，跨平台临时目录沙盒）。
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "agile"
AGILE_PY = PLUGIN / "scripts" / "agile.py"
HOOKS_JSON = PLUGIN / "hooks" / "hooks.json"

STEM = "sprint-017-20261228"
SEQ = "017"
REPOS = ["api-server", "web-app", "mobile-app"]


def load_module():
    spec = importlib.util.spec_from_file_location("agile_v71_under_test", AGILE_PY)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class AgileV71ControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agile = load_module()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="agile-v71-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_cli(self, sub, payload=None, extra=None, cwd=None):
        args = [sys.executable, str(AGILE_PY), sub]
        if extra:
            args += extra
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
        p = subprocess.run(args, input=raw, cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out = None
        try:
            out = json.loads(p.stdout.decode("utf-8"))
        except Exception:
            pass
        return p.returncode, out, p.stdout.decode("utf-8", "replace")

    def run_hook(self, sub, payload_obj):
        raw = payload_obj if isinstance(payload_obj, bytes) else json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")
        p = subprocess.run([sys.executable, str(AGILE_PY), sub], input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return p.returncode, p.stdout.decode("utf-8", "replace").strip()

    def item(self, ident, title, size="M", repos=None):
        return {
            "id": ident, "title": title, "type": "功能", "priority": "Must", "status": "待开发", "size": size,
            "confirmed": True, "repos": repos or ["api-server"], "refs": [], "detail": ["业务摘要"], "created_at": "2026-12-01",
        }

    def seed_project(self, name, items, task_lines, brief_rows, status="规划完成"):
        root = self.tmp / name
        sprints = root / "agile-docs" / "sprints"
        (sprints / "receipts" / SEQ).mkdir(parents=True)
        (root / "agile-docs" / "backlog.json").write_text(
            json.dumps({"schema": 2, "phases": [{"id": 1, "title": "阶段一", "items": items}]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        lines = [
            "# Sprint: 跨仓联调", "", f"- 文件名: {STEM}", f"- 状态: {status}", "- 周期: 2026-12-28 ~ 2027-01-04",
            "", "## 任务清单", "", *task_lines, "", "## 多仓分发与回执", "",
            "| 仓库 | 涵盖条目 | 前置依赖 / 交接契约 | 回执路径 |",
            "|------|----------|---------------------|----------|",
        ]
        for repo, covered in brief_rows:
            lines.append(f"| {repo} | {covered} | — | `agile-docs/sprints/receipts/{SEQ}/{repo}.receipt.json` |")
        lines.append("")
        with open(str(sprints / f"{STEM}.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines))
        return root

    def write_receipt(self, root, unit, repo, items, result="completed"):
        payload = {
            "sprint": STEM, "repo": repo, "items": items, "result": result,
            "summary": unit, "changed_files": ["src/a.py"], "checks": "ok", "contract_changed": "",
        }
        p = root / "agile-docs" / "sprints" / "receipts" / SEQ / f"{unit}.receipt.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def std_fixture(self):
        items = [
            self.item("F-101", "跨仓结算状态同步", "M", REPOS),
            self.item("T-201", "服务端接口", "M", ["api-server"]),
            self.item("T-202", "前端联调", "M", ["web-app"]),
            self.item("T-203", "移动端联调", "M", ["mobile-app"]),
        ]
        tasks = [
            "- F-101 跨仓结算状态同步 (M)", "- T-201 服务端接口 (M)",
            "- T-202 前端联调 (M)", "- T-203 移动端联调 (M)",
        ]
        brief = [("api-server", "F-101, T-201"), ("web-app", "F-101, T-202"), ("mobile-app", "F-101, T-203")]
        return items, tasks, brief

    # ── 1. close 跨仓承接完整性 ──
    def test_close_rejects_cross_repo_id_missing_from_other_receipts(self):
        items, tasks, brief = self.std_fixture()
        root = self.seed_project("r1", items, tasks, brief)
        self.write_receipt(root, "api-server", "api-server", ["F-101", "T-201"])
        self.write_receipt(root, "web-app", "web-app", ["T-202"])
        self.write_receipt(root, "mobile-app", "mobile-app", ["T-203"])
        p = subprocess.run([sys.executable, str(AGILE_PY), "close", STEM, str(root), "--no-advance-sha"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("web-app", p.stdout)
        self.assertIn("mobile-app", p.stdout)
        self.assertFalse((root / "agile-docs" / "sprints" / f"{STEM}.done.json").exists())

    def test_close_rejects_when_some_repo_receipt_missing_and_move_exempts(self):
        items, tasks, brief = self.std_fixture()
        root = self.seed_project("r2", items, tasks, brief)
        self.write_receipt(root, "api-server", "api-server", ["F-101", "T-201"])
        args = [sys.executable, str(AGILE_PY), "close", STEM, str(root), "--no-advance-sha"]
        p1 = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p1.returncode, 1)
        p2 = subprocess.run(args + ["--move", "F-101"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p2.returncode, 0, p2.stdout)
        done = json.loads((root / "agile-docs" / "sprints" / f"{STEM}.done.json").read_text(encoding="utf-8"))
        self.assertIn("F-101", done["moved_next"])
        self.assertIn("T-201", done["completed"])

    def test_close_partial_cross_repo_result_still_moves_next_without_blocking(self):
        items, tasks, brief = self.std_fixture()
        root = self.seed_project("partial", items, tasks, brief)
        self.write_receipt(root, "api-server", "api-server", ["F-101", "T-201"])
        self.write_receipt(root, "web-app", "web-app", ["F-101", "T-202"], result="partial")
        self.write_receipt(root, "mobile-app", "mobile-app", ["F-101", "T-203"])
        p = subprocess.run([sys.executable, str(AGILE_PY), "close", STEM, str(root), "--no-advance-sha"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stdout)
        done = json.loads((root / "agile-docs" / "sprints" / f"{STEM}.done.json").read_text(encoding="utf-8"))
        self.assertIn("F-101", done["moved_next"])

    def test_close_legacy_no_brief_falls_back_gracefully(self):
        items = [self.item("T-201", "服务端接口", "M", ["api-server"])]
        root = self.seed_project("legacy", items, ["- T-201 服务端接口 (M)"], [])
        self.write_receipt(root, "api-server", "api-server", ["T-201"])
        p = subprocess.run([sys.executable, str(AGILE_PY), "close", STEM, str(root), "--no-advance-sha"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stdout)

    # ── 2. 状态双兼容与清单分节解析 ──
    def test_sprint_status_bilingual_and_section_isolation(self):
        self.assertEqual(self.agile.sprint_status({"状态": "planned"}), "planned")
        self.assertEqual(self.agile.sprint_status({"状态": "closed（已闭环）"}), "closed")
        self.assertEqual(self.agile.sprint_status({"状态": "规划完成"}), "planned")
        self.assertEqual(self.agile.sprint_status({"状态": "已关闭"}), "closed")
        self.assertEqual(self.agile.sprint_status({"状态": "随便写的"}), "unknown")
        text = (
            "- 状态：planned\n## 任务清单\n- T-201 接口 (M)\n- T-202 全角 （S）\n"
            "```markdown\n- B-042 代码块示例\n```\n## 任务卡\n- B-041 本期不做\n"
        )
        self.assertEqual(self.agile.parse_sprint_items(text), [("T-201", "M"), ("T-202", "S")])
        self.assertEqual(self.agile.sprint_status(self.agile.parse_sprint_meta(text)), "planned")
        self.assertEqual(self.agile.parse_sprint_items("- F-001 旧格式 (M)\n"), [("F-001", "M")])

    # ── 3. sprint-render / backlog-patch ──
    def test_sprint_render_complex_symbols_verbatim_and_generator_guard(self):
        items = [self.item("F-101", "状态同步", "M", ["api-server", "web-app"]), self.item("T-201", "接口", "M", ["api-server"])]
        root = self.seed_project("render", items, ["- F-101 状态同步 (M)", "- T-201 接口 (M)"], [("api-server", "F-101, T-201"), ("web-app", "F-101")])
        spec = {
            "seq": 18, "date": "20261228", "theme": "状态「同步」",
            "goal": "验证 `GET /client-api/state` 与 {accountId} 原样保留",
            "cards": [
                {"unit": "api-server", "items": ["F-101", "T-201"],
                 "goal": "支持 `GET /client-api/state`（参数 {accountId}，占位 {unit}）",
                 "acceptance": ["JSON 返回 {\"state\": \"OK\"} 与 \"双引号\""], "non_goals": ["不动账务逻辑"], "contract": []},
                {"unit": "web-app", "items": ["F-101"], "goal": "展示状态「正常」", "acceptance": ["可见状态"], "non_goals": ["不做缓存"], "contract": []},
            ],
        }
        rc, out, raw = self.run_cli("sprint-render", spec, ["--root", str(root)])
        self.assertEqual(rc, 0, raw)
        sprint_path = root / "agile-docs" / "sprints" / "sprint-018-20261228.md"
        sprint_text = sprint_path.read_text(encoding="utf-8")
        self.assertIn("{accountId}", sprint_text)
        self.assertIn("`GET /client-api/state`", sprint_text)
        manifest = json.loads(sprint_path.with_suffix(".json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "planned")
        self.assertNotIn("- 状态:", sprint_text)
        sliced = self.agile.slice_sprint_card_prompts(sprint_text)
        self.assertEqual(set(sliced), {"api-server", "web-app"})
        for unit, body in sliced.items():
            prompt_file = sprint_path.parent / "handoffs" / "prompts" / f"sprint-018-20261228-{unit}.md"
            self.assertEqual(prompt_file.read_text(encoding="utf-8"), body)
            self.assertTrue(body.endswith("\n") and not body.endswith("\n\n"))
        self.assertEqual(self.agile.parse_sprint_items(sprint_text), [("F-101", "M"), ("T-201", "M")])

        bad_spec = dict(spec, seq=19, cards=[dict(spec["cards"][0], non_goals=["B-099 不做"])])
        rc_bad, out_bad, _ = self.run_cli("sprint-render", bad_spec, ["--root", str(root)])
        self.assertEqual(rc_bad, 1)
        self.assertFalse(out_bad["ok"])
        self.assertFalse((root / "agile-docs" / "sprints" / "sprint-019-20261228.md").exists())

    def test_backlog_patch_guards_and_decisions_chain(self):
        root = self.seed_project("patch", [self.item("F-101", "状态同步")], ["- F-101 状态同步 (M)"], [("api-server", "F-101")])
        decisions = {
            "schema": 1,
            "decisions": [
                {"id": "D-001", "decision": "首版不做分销", "outcome": "不做", "status": "superseded", "superseded_by": "D-002",
                 "basis": "裁决", "date": "2026-11-01", "refs": []},
                {"id": "D-002", "decision": "改做邀请码", "outcome": "替代", "status": "active", "basis": "裁决", "date": "2026-11-20", "refs": ["D-001"]},
            ],
        }
        (root / "agile-docs" / "decisions.json").write_text(json.dumps(decisions, ensure_ascii=False), encoding="utf-8")

        rc1, out1, _ = self.run_cli("backlog-patch", {
            "upsert": [{"id": "F-102", "title": "邀请码入口", "type": "功能", "priority": "Should", "status": "待开发",
                        "size": "S", "confirmed": True, "refs": ["F-101"], "detail": ["复用 F-101 状态展示"]}],
        }, ["--root", str(root)])
        self.assertEqual(rc1, 0, out1)

        target = root / "agile-docs" / "backlog.json"
        before = target.read_text(encoding="utf-8")
        for bad_ops, needle in (
            ({"patch": [{"id": "F-102", "set": {"refs": ["D-001"]}}]}, "superseded"),
            ({"patch": [{"id": "F-102", "append_detail": ["改 UserService.java 里的 account_id"]}]}, "代码"),
            ({"patch": [{"id": "F-102", "append_detail": ["依赖 F-101 之外的 ADR-009 未提？提及 B-099"]}]}, "B-099"),
        ):
            rc, out, _ = self.run_cli("backlog-patch", dict(bad_ops, target="backlog"), ["--root", str(root)])
            self.assertEqual(rc, 1, out)
            self.assertIn(needle, json.dumps(out, ensure_ascii=False))
            self.assertEqual(target.read_text(encoding="utf-8"), before)

        rc_dec_ok, _, _ = self.run_cli("backlog-patch", {
            "target": "decisions",
            "upsert": [{"id": "D-003", "decision": "自营分销", "outcome": "替代", "status": "active",
                        "basis": "裁决", "date": "2026-12-28", "refs": ["D-001"]}],
        }, ["--root", str(root)])
        self.assertEqual(rc_dec_ok, 0)

    # ── 4. PreToolUse Bash 拦截与放行 ──
    def test_pre_bash_blocks_direct_writes_and_allows_official_or_readonly(self):
        root = self.seed_project("hook", [self.item("F-101", "状态同步")], ["- F-101 状态同步 (M)"], [("api-server", "F-101")])
        bp = root / "agile-docs" / "backlog.json"
        indirect = root / "tmp_patch.py"
        indirect.write_text(f"from pathlib import Path\nPath(r'{bp}').write_text('{{}}')\n", encoding="utf-8")

        block_cmds = [
            f'echo {{}} > "{bp}"',
            f'py -c "from pathlib import Path; Path(r\'{bp}\').write_text(\'{{}}\')"',
            f'py "{indirect}"',
            f'Set-Content -Path "{root / "sprints" / "sprint-020-x.md"}" -Value x',
            "echo {} > decisions.json",
            "echo {} > sprints/receipts/020/web-app.receipt.json",
            f'py "{AGILE_PY}" check && echo bad > "{bp}"',
        ]
        for cmd in block_cmds:
            rc, out = self.run_hook("hook-pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(root)})
            self.assertEqual(rc, 0, cmd)
            self.assertTrue(out.startswith("{"), (cmd, out))
            self.assertEqual(json.loads(out)["decision"], "block", cmd)

        allow_cmds = [
            f'py "{AGILE_PY}" backlog-patch --input ops.json --root "{root}"',
            f'py "{AGILE_PY}" sprint-render --input spec.json --root "{root}"',
            "git status",
            f'py -c "print(open(r\'{bp}\').read())"',
        ]
        for cmd in allow_cmds:
            rc, out = self.run_hook("hook-pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(root)})
            self.assertEqual((rc, out), (0, ""), cmd)

        # 未启用 agile-docs 的项目静默放行 + fail-open
        plain = self.tmp / "plain"
        plain.mkdir()
        rc_p, out_p = self.run_hook("hook-pre-bash", {"tool_input": {"command": "echo {} > backlog.json"}, "cwd": str(plain)})
        self.assertEqual((rc_p, out_p), (0, ""))
        self.assertEqual(self.run_hook("hook-pre-bash", b"{broken json")[0], 0)
        self.assertEqual(self.run_hook("hook-pre-bash", b"")[0], 0)

    def test_hooks_json_pre_tool_use_command_end_to_end(self):
        cfg = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        entries = cfg["hooks"]["PreToolUse"]
        self.assertEqual(entries[0]["matcher"], "Bash")
        tpl = entries[0]["hooks"][0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN))
        root = self.seed_project("e2e", [self.item("F-101", "状态同步")], ["- F-101 状态同步 (M)"], [("api-server", "F-101")])
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN), PYTHONIOENCODING="utf-8")
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo bad > backlog.json"}, "cwd": str(root)}, ensure_ascii=False)
        r = subprocess.run(tpl, input=payload.encode("utf-8"), shell=True, cwd=str(root), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        out = r.stdout.decode("utf-8").strip()
        self.assertTrue(out.startswith("{"), out)
        self.assertEqual(json.loads(out)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
