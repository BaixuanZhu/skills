"""v7.0.0 agile plugin regressions (stdlib unittest, temp hubs and temp git repos)."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[2] / "plugins/agile/scripts/agile.py"
SPRINT = "sprint-001-2026-10-20"


def load_agile_module():
    spec = importlib.util.spec_from_file_location("agile_v7_test_mod", str(CLI))
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


AGILE = load_agile_module()


def make_item(
    ident: str,
    *,
    title: str = "条目标题",
    item_type: str = "技术",
    size: str = "M",
    priority: str = "Must",
    status: str = "待开发",
    confirmed: bool = True,
    **extra,
) -> dict:
    item = {
        "id": ident,
        "title": title,
        "type": item_type,
        "size": size,
        "priority": priority,
        "status": status,
        "confirmed": confirmed,
    }
    item.update(extra)
    return item


class AgileV7Tests(unittest.TestCase):
    maxDiff = 4000

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="agile-v7-")
        self.addCleanup(temporary.cleanup)
        self.sandbox = Path(temporary.name).resolve()
        self.hub = self.sandbox / "hub"
        self.docs = self.hub / "agile-docs"
        self.sprints = self.hub / "sprints"
        self.docs.mkdir(parents=True)
        self.sprints.mkdir(parents=True)

    @staticmethod
    def write_json(path: Path, payload) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    @staticmethod
    def write_text(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_backlog(self, items: list[dict], phase_title: str = "阶段一") -> Path:
        return self.write_json(
            self.docs / "backlog.json",
            {"schema": 1, "phases": [{"id": 1, "title": phase_title, "items": items}]},
        )

    def write_sprint(self, stem: str, task_lines: list[str], status: str = "规划完成") -> Path:
        body = [
            f"# {stem}",
            "",
            f"- 状态: {status}",
            "- 周期: 2026-10-20 ~ 2026-11-02",
            "",
            "## 任务清单",
            *task_lines,
            "",
        ]
        return self.write_text(self.sprints / f"{stem}.md", "\n".join(body))

    def cli(self, *args, stdin_text: str | None = None, ok: bool | None = True, cwd: Path | None = None):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), *(str(arg) for arg in args)],
            cwd=str(cwd or self.sandbox),
            input=stdin_text,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        diagnostic = f"args={args!r}\nexit={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
        if ok is True:
            self.assertEqual(result.returncode, 0, diagnostic)
        elif ok is False:
            self.assertNotEqual(result.returncode, 0, diagnostic)
        return result

    def require_git(self) -> None:
        if not shutil.which("git"):
            self.skipTest("git is not available")

    def git_cmd(self, repo: Path, *args: str) -> str:
        env = dict(
            os.environ,
            GIT_AUTHOR_NAME="Agile Test",
            GIT_AUTHOR_EMAIL="agile-test@example.com",
            GIT_COMMITTER_NAME="Agile Test",
            GIT_COMMITTER_EMAIL="agile-test@example.com",
        )
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertEqual(res.returncode, 0, f"git {args!r} failed: {res.stdout}\n{res.stderr}")
        return res.stdout.strip()

    def init_git_repo(self, name: str) -> tuple[Path, str, str]:
        repo = self.sandbox / name
        repo.mkdir(parents=True, exist_ok=True)
        self.git_cmd(repo, "init")
        self.git_cmd(repo, "config", "user.name", "Agile Test")
        self.git_cmd(repo, "config", "user.email", "agile-test@example.com")
        self.write_text(repo / "README.md", f"{name} v1\n")
        self.git_cmd(repo, "add", "README.md")
        self.git_cmd(repo, "commit", "-m", "chore: initial commit")
        sha1 = self.git_cmd(repo, "rev-parse", "HEAD")

        self.write_text(repo / "app.py", "def handle():\n    return 'ok'\n")
        self.git_cmd(repo, "add", "app.py")
        self.git_cmd(repo, "commit", "-m", "feat: add order check")
        sha2 = self.git_cmd(repo, "rev-parse", "HEAD")
        return repo, sha1, sha2

    # ── 1. C-NNN / size / 5-state status / deprecated fields / detail ───────
    def test_backlog_c_prefix_size_five_states_and_deprecated_fields(self):
        self.assertTrue(AGILE.is_item_id("C-001"))
        self.assertTrue(AGILE.is_item_id("C-1234"))
        self.assertFalse(AGILE.is_item_id("C-12"))

        good_items = [
            make_item("T-001", item_type="技术", size="S", status="待开发", repos=["api"]),
            make_item("F-001", item_type="功能", size="M", status="阻塞中", refs=["T-001"]),
            make_item("C-001", item_type="改进", size="L", status="已后置", repos=["api", "web"]),
            make_item("B-001", item_type="缺陷", size="S", status="已完成", detail=["摘要：已修复并验证"]),
            make_item("C-002", item_type="改进", size="M", status="已撤回"),
        ]
        self.write_backlog(good_items)
        out = self.cli("check", self.hub, ok=True).stdout
        # 4 non-withdrawn items: T-001(S), F-001(M), C-001(L), B-001(S) => S=2 / M=1 / L=1
        self.assertIn("通过：4 条（S=2 / M=1 / L=1）", out)

        for bad_size in (1, 3, True, False, "XL", "", None):
            with self.subTest(bad_size=bad_size):
                errors, _warnings = AGILE.validate(
                    {"schema": 1, "phases": [{"id": 1, "title": "p", "items": [make_item("C-010", size=bad_size)]}]}
                )
                self.assertTrue(any("size 必须是 S/M/L" in line for line in errors), errors)

        # Deprecated fields and empty completed detail emit warnings and cause check exit 1.
        self.write_backlog([
            make_item("C-001", item_type="改进", size="M", status="待办", points=3, repo="api", refs="T-002"),
            make_item("T-002", status="已完成", detail=[]),
            make_item("T-003", status="已完成"),
        ])
        res = self.cli("check", self.hub, ok=False)
        self.assertIn("含已废弃字段 points", res.stdout)
        self.assertIn("含已废弃字段 repo", res.stdout)
        self.assertIn("refs 应为字符串数组", res.stdout)
        self.assertIn("状态「待办」不在 todo/blocked/deferred/completed/withdrawn", res.stdout)
        self.assertIn("T-002 已完成条目 detail 为空", res.stdout)
        self.assertIn("T-003 已完成条目 detail 为空", res.stdout)

        # Invalid repos shapes are rejected as structural errors.
        for bad_repos in ("api", [""], ["api", "api"]):
            with self.subTest(bad_repos=bad_repos):
                errors, _warnings = AGILE.validate(
                    {"schema": 1, "phases": [{"id": 1, "title": "p", "items": [make_item("T-001", repos=bad_repos)]}]}
                )
                self.assertTrue(errors, f"expected error for repos={bad_repos!r}")

    # ── 2. detect_stage(): only 待开发 counts as plannable pool ─────────────
    def test_detect_stage_only_todo_counts_as_plannable_pool(self):
        self.write_text(self.docs / "VISION.md", "# Vision\n")
        self.write_text(self.docs / "ARCHITECTURE.md", "# Architecture\n")
        self.write_text(self.docs / "ADR.md", "# ADR\n")

        self.write_backlog([
            make_item("T-001", status="阻塞中"),
            make_item("C-001", item_type="改进", status="已后置"),
        ])
        self.assertEqual(AGILE.detect_stage(self.hub), "backlog")

        self.write_backlog([
            make_item("T-001", status="阻塞中"),
            make_item("C-001", item_type="改进", status="待开发"),
        ])
        self.assertEqual(AGILE.detect_stage(self.hub), "sprint")

        self.write_backlog([make_item("T-001", status="阻塞中")])
        self.write_sprint(SPRINT, ["- T-001 阻塞项 (M)"])
        self.assertEqual(AGILE.detect_stage(self.hub), "active")

    # ── 3. Sprint parsing & size consistency ────────────────────────────────
    def test_sprint_parsing_and_size_consistency(self):
        parsed = AGILE.parse_sprint_items(
            "- C-001 改进 (M)\n- T-001 旧格式 (3)\n- F-001 全角（L）\n- B-001\n"
        )
        self.assertEqual(
            parsed,
            [("C-001", "M"), ("T-001", None), ("F-001", "L"), ("B-001", None)],
        )
        self.write_backlog([make_item("T-001", size="M")])
        self.write_sprint(SPRINT, ["- T-001 尺码不一致 (L)"])
        res = self.cli("check", self.hub, ok=False)
        self.assertIn("写 T-001 = L，backlog.json 是 M", res.stdout)

    # ── 4. decisions.json ───────────────────────────────────────────────────
    def test_decisions_validation_outcomes_status_superseded_and_refs(self):
        valid_outcomes = ("做", "不做", "后置", "暂停", "替代")
        decisions = [
            {
                "id": f"D-{idx:03d}",
                "decision": f"决策 {outcome}",
                "outcome": outcome,
                "basis": "用户拍板",
                "date": "2026-10-01",
                "status": "active",
                "refs": ["T-001"],
            }
            for idx, outcome in enumerate(valid_outcomes, start=1)
        ]
        decisions[0]["status"] = "superseded"
        decisions[0]["superseded_by"] = "D-002"

        self.write_backlog([make_item("T-001")])
        self.write_json(self.docs / "decisions.json", {"schema": 1, "decisions": decisions})
        self.cli("check", self.hub, ok=True)

        bad_cases = [
            ("outcome", [{"id": "D-001", "decision": "x", "outcome": "延期", "basis": "b", "date": "2026-10-01", "status": "active"}], "不在 做/不做/后置/暂停/替代"),
            ("missing_superseded_by", [{"id": "D-001", "decision": "x", "outcome": "替代", "basis": "b", "date": "2026-10-01", "status": "superseded"}], "superseded_by 必须是合法 D-NNN"),
            ("active_with_superseded_by", [{"id": "D-001", "decision": "x", "outcome": "做", "basis": "b", "date": "2026-10-01", "status": "active", "superseded_by": "D-002"}, {"id": "D-002", "decision": "y", "outcome": "做", "basis": "b", "date": "2026-10-02", "status": "active"}], "不能填写 superseded_by"),
            ("dangling_superseded_by", [{"id": "D-001", "decision": "x", "outcome": "替代", "basis": "b", "date": "2026-10-01", "status": "superseded", "superseded_by": "D-999"}], "指向不存在的 D-999"),
            ("self_superseded_by", [{"id": "D-001", "decision": "x", "outcome": "替代", "basis": "b", "date": "2026-10-01", "status": "superseded", "superseded_by": "D-001"}], "不能指向自身"),
            ("bad_refs_type", [{"id": "D-001", "decision": "x", "outcome": "做", "basis": "b", "date": "2026-10-01", "status": "active", "refs": "T-001"}], "refs 必须是字符串数组"),
            ("bad_refs_elem", [{"id": "D-001", "decision": "x", "outcome": "做", "basis": "b", "date": "2026-10-01", "status": "active", "refs": [123]}], "refs 含非字符串元素"),
        ]
        for label, rows, expected in bad_cases:
            with self.subTest(case=label):
                errors, _warnings = AGILE.validate_decisions({"schema": 1, "decisions": rows}, AGILE.date(2026, 10, 20))
                self.assertTrue(any(expected in line for line in errors), errors)

        # Missing status produces warning (not error).
        errors, warnings = AGILE.validate_decisions(
            {"schema": 1, "decisions": [{"id": "D-001", "decision": "x", "outcome": "做", "basis": "b", "date": "2026-10-01"}]},
            AGILE.date(2026, 10, 20),
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("缺少 status（active/superseded）" in line for line in warnings), warnings)

    # ── 5. repos.json & graceful single-repo degradation ────────────────────
    def test_repos_schema_cross_check_and_missing_graceful_degradation(self):
        # Without repos.json: backlog.repos degrades gracefully; drift exits 1 clearly.
        self.write_backlog([make_item("T-001", repos=["solo-repo"])])
        self.cli("check", self.hub, ok=True)
        drift_missing = self.cli("drift", self.hub, ok=False)
        self.assertIn("找不到", drift_missing.stdout)
        self.assertIn("repos.json", drift_missing.stdout)

        # Schema validation.
        for bad_schema in (1, True, None, "2"):
            with self.subTest(bad_schema=bad_schema):
                errors, _warnings = AGILE.validate_repos({"schema": bad_schema, "repos": []}, AGILE.date(2026, 10, 20))
                self.assertTrue(any("schema 必须是整数 2" in line for line in errors), errors)

        dup_errors, _ = AGILE.validate_repos(
            {"schema": 2, "repos": [{"id": "api"}, {"id": "api"}]},
            AGILE.date(2026, 10, 20),
        )
        self.assertTrue(any("repo api 重复出现" in line for line in dup_errors), dup_errors)

        bad_id_errors, _ = AGILE.validate_repos(
            {"schema": 2, "repos": [{"id": "非法/仓库"}]},
            AGILE.date(2026, 10, 20),
        )
        self.assertTrue(any("不合规" in line for line in bad_id_errors), bad_id_errors)

        # Cross-check backlog.repos against repos.json.
        self.write_json(self.docs / "repos.json", {"schema": 2, "repos": [{"id": "api", "path": ""}]})
        self.write_backlog([make_item("T-001", repos=["api"]), make_item("F-001", repos=["unknown-svc"])])
        res = self.cli("check", self.hub, ok=False)
        self.assertIn("引用未注册仓库「unknown-svc」", res.stdout)

    # ── 6. adr-active & Superseded ratio & digest drift ─────────────────────
    def test_adr_active_generation_stdout_superseded_ratio_and_digest_drift(self):
        adr_text = "\n".join([
            "# 架构决策记录（ADR）",
            "",
            "## 索引",
            "",
            "| 编号 | 标题 | 状态 | 日期 |",
            "| --- | --- | --- | --- |",
            "| ADR-001 | 单体架构 | Accepted | 2026-10-01 |",
            "| ADR-002 | 旧缓存方案 | Superseded | 2026-10-02 |",
            "| ADR-003 | 待定队列 | Proposed | 2026-10-03 |",
            "",
            "## ADR-001 单体架构",
            "",
            "- 状态：Accepted",
            "- 日期：2026-10-01",
            "- 结论：保持单体。",
            "",
            "## ADR-002 旧缓存方案",
            "",
            "- 状态：Superseded (by ADR-001)",
            "- 日期：2026-10-02",
            "- 结论：已作废。",
            "",
            "### ADR-003 待定队列",
            "",
            "- 状态：Proposed",
            "- 日期：2026-10-03",
            "- 结论：草案。",
            "",
        ])
        self.write_backlog([make_item("T-001", refs=["ADR-001"])])
        self.write_text(self.docs / "ADR.md", adr_text)
        active_path = self.docs / "ADR-ACTIVE.md"

        # --stdout does not write file.
        stdout_res = self.cli("adr-active", self.hub, "--stdout", ok=True).stdout
        self.assertFalse(active_path.exists())
        self.assertIn("自动生成只读", stdout_res)
        self.assertIn("ADR-001", stdout_res)
        self.assertNotIn("旧缓存方案", stdout_res)
        self.assertNotIn("待定队列", stdout_res)
        expected_digest = AGILE.adr_source_digest(adr_text)
        self.assertIn(f"源 ADR.md 摘要：{expected_digest}", stdout_res)

        # Write file and verify clean check (1/3 Superseded < 50%).
        gen_res = self.cli("adr-active", self.hub, ok=True).stdout
        self.assertTrue(active_path.exists())
        self.assertIn("生效 1 条 / 共 3 条", gen_res)
        self.assertEqual(active_path.read_text(encoding="utf-8"), stdout_res)
        self.cli("check", self.hub, ok=True)

        # Mutate ADR.md without refreshing ADR-ACTIVE.md -> digest drift warning.
        self.write_text(self.docs / "ADR.md", adr_text + "\n补充说明\n")
        drift_check = self.cli("check", self.hub, ok=False)
        self.assertIn("源 ADR.md 摘要不匹配", drift_check.stdout)
        self.assertNotIn("Superseded 占比 ≥ 50%", drift_check.stdout)

        # Superseded >= 50% (1/2) triggers warning when ADR-ACTIVE.md is missing,
        # and passes cleanly once ADR-ACTIVE.md is freshly generated with matching digest.
        half_superseded = "\n".join([
            "# ADR",
            "",
            "## 索引",
            "| 编号 | 标题 | 状态 | 日期 |",
            "| --- | --- | --- | --- |",
            "| ADR-001 | 现行 | Accepted | 2026-10-01 |",
            "| ADR-002 | 已废 | Superseded | 2026-10-02 |",
            "",
            "## ADR-001 现行",
            "- 状态：Accepted",
            "",
            "## ADR-002 已废",
            "- 状态：Superseded",
            "",
        ])
        active_path.unlink()
        self.write_text(self.docs / "ADR.md", half_superseded)
        ratio_check = self.cli("check", self.hub, ok=False)
        self.assertIn("Superseded 占比 ≥ 50%", ratio_check.stdout)
        self.assertIn("1/2", ratio_check.stdout)
        self.cli("adr-active", self.hub, ok=True)
        self.cli("check", self.hub, ok=True)

    # ── 7. Cross-file refs[] & doc freshness ────────────────────────────────
    def test_cross_file_refs_and_doc_freshness(self):
        self.write_text(
            self.docs / "ADR.md",
            "\n".join([
                "# ADR",
                "## ADR-001 旧规范",
                "- 状态：Superseded",
                "## ADR-002 新规范",
                "- 状态：Accepted",
                "",
            ]),
        )
        self.write_json(
            self.docs / "decisions.json",
            {
                "schema": 1,
                "decisions": [
                    {
                        "id": "D-001",
                        "decision": "旧决定",
                        "outcome": "替代",
                        "basis": "复盘",
                        "date": "2026-01-10",
                        "status": "superseded",
                        "superseded_by": "D-002",
                    },
                    {
                        "id": "D-002",
                        "decision": "新决定",
                        "outcome": "做",
                        "basis": "用户确认",
                        "date": "2026-02-01",
                        "status": "active",
                    },
                ],
            },
        )
        self.write_text(self.docs / "VISION.md", "# Vision\n\n> 基线日期：2026-01-15\n")
        self.write_text(self.docs / "ARCHITECTURE.md", "# Architecture\n\n> 基线日期: 2026-02-01\n")
        self.write_backlog([
            make_item("T-001", status="待开发", refs=["T-999", "F-999", "C-999", "B-999", "ADR-999", "D-999"]),
            make_item("F-001", status="阻塞中", refs=["ADR-001"]),
            make_item("C-001", item_type="改进", status="已后置", refs=["D-001"]),
            make_item("B-001", item_type="缺陷", status="已完成", refs=["ADR-001", "D-001"], detail=["摘要：历史已完成"]),
            make_item("T-002", status="已撤回", refs=["ADR-001", "D-001"]),
        ])
        res = self.cli("check", self.hub, ok=False)
        for missing in ("T-999", "F-999", "C-999", "B-999"):
            self.assertIn(f"引用 {missing}，backlog.json 里没有这个条目", res.stdout)
        self.assertIn("引用 ADR-999，ADR.md 里没有这个条目", res.stdout)
        self.assertIn("引用 D-999，decisions.json 里没有这个条目", res.stdout)
        self.assertIn("F-001（阻塞中）引用已作废的 ADR-001（Superseded）", res.stdout)
        self.assertIn("C-001（已后置）引用已替代的 D-001（superseded）", res.stdout)
        self.assertNotIn("B-001（已完成）", res.stdout)
        self.assertNotIn("T-002（已撤回）", res.stdout)
        self.assertIn("VISION.md 基线日期（2026-01-15）早于最新决策（D-002, 2026-02-01）", res.stdout)
        self.assertNotIn("ARCHITECTURE.md 基线日期", res.stdout)

    # ── 8. Receipts validation & archive isolation ──────────────────────────
    def test_receipt_validation_and_archive_isolation(self):
        self.write_backlog([make_item("T-001"), make_item("T-002")])
        self.write_sprint(SPRINT, ["- T-001 任务一 (M)"])
        self.write_json(self.docs / "repos.json", {"schema": 2, "repos": [{"id": "repo-a", "path": ""}]})

        rec_dir = self.sprints / "receipts" / "001"
        self.write_text(rec_dir / "broken.receipt.json", "{bad json")
        self.write_json(rec_dir / "missing.receipt.json", {"sprint": SPRINT, "repo": "repo-a"})
        self.write_json(
            rec_dir / "extra.receipt.json",
            {
                "sprint": SPRINT,
                "repo": "unregistered-repo",
                "items": ["T-999", "T-002"],
                "result": "completed",
                "summary": "测试回执",
                "changed_files": ["a.py"],
                "unknown_key": True,
            },
        )
        res = self.cli("check", self.hub, ok=False)
        self.assertIn("broken.receipt.json 不是合法 JSON", res.stdout)
        self.assertIn("missing.receipt.json items 必须是非空条目 ID 数组", res.stdout)
        self.assertIn("含未识别键：unknown_key", res.stdout)
        self.assertIn("引用 T-999，backlog.json 里没有这个条目", res.stdout)
        self.assertIn("（completed）的 items 含不在 Sprint 任务清单中的 T-002", res.stdout)
        self.assertIn("repo「unregistered-repo」未在 repos.json 注册", res.stdout)

        # Clean active receipts; place broken receipts under archive paths -> ignored by check.
        shutil.rmtree(rec_dir)
        self.write_text(self.sprints / "archive" / "receipts" / "001" / "old.receipt.json", "{not json")
        self.write_text(self.sprints / "receipts" / "archive" / "old2.receipt.json", "{not json")
        self.cli("check", self.hub, ok=True)

    # ── 9. hook-post-write on repos.json & *.receipt.json ───────────────────
    def test_hook_post_write_repos_block_and_receipt_context_only(self):
        self.write_backlog([make_item("T-001")])
        self.write_sprint(SPRINT, ["- T-001 任务一 (M)"])

        repos_path = self.write_json(self.docs / "repos.json", {"schema": 1, "repos": []})
        repos_payload = json.dumps({"cwd": str(self.hub), "tool_input": {"file_path": str(repos_path)}})
        repos_res = self.cli("hook-post-write", stdin_text=repos_payload, ok=True)
        repos_out = json.loads(repos_res.stdout)
        self.assertEqual(repos_out.get("decision"), "block")
        self.assertIn("schema 必须是整数 2", repos_out.get("reason", ""))

        rec_path = self.write_text(self.sprints / "receipts" / "001" / "a.receipt.json", "{broken")
        rec_payload = json.dumps({"cwd": str(self.hub), "tool_input": {"file_path": str(rec_path)}})
        rec_res = self.cli("hook-post-write", stdin_text=rec_payload, ok=True)
        rec_out = json.loads(rec_res.stdout)
        self.assertNotEqual(rec_out.get("decision"), "block")
        hso = rec_out.get("hookSpecificOutput", {})
        self.assertEqual(hso.get("hookEventName"), "PostToolUse")
        self.assertIn("不是合法 JSON", hso.get("additionalContext", ""))

        # Valid receipt produces no hook output.
        self.write_json(self.docs / "repos.json", {"schema": 2, "repos": [{"id": "repo-a", "path": ""}]})
        self.write_json(
            rec_path,
            {
                "sprint": SPRINT,
                "repo": "repo-a",
                "items": ["T-001"],
                "result": "completed",
                "summary": "ok",
                "changed_files": ["a.py"],
            },
        )
        ok_res = self.cli("hook-post-write", stdin_text=rec_payload, ok=True)
        self.assertEqual(ok_res.stdout.strip(), "")

    # ── 10. close with 2 real temp git repos ────────────────────────────────
    def test_close_with_two_git_repos_contract_changed_and_move(self):
        self.require_git()
        repo_a, sha_a1, sha_a2 = self.init_git_repo("repo-a")
        repo_b, sha_b1, _sha_b2 = self.init_git_repo("repo-b")

        self.write_backlog([
            make_item("T-001", size="M", repos=["repo-a"]),
            make_item("C-001", item_type="改进", size="S", repos=["repo-a"]),
            make_item("F-001", item_type="功能", size="L", repos=["repo-b"]),
        ])
        sprint_path = self.write_sprint(
            SPRINT,
            ["- T-001 接口校验 (M)", "- C-001 日志改进 (S)", "- F-001 退款入口 (L)"],
        )
        repos_path = self.write_json(
            self.docs / "repos.json",
            {
                "schema": 2,
                "repos": [
                    {"id": "repo-a", "path": str(repo_a), "last_sha": sha_a1},
                    {"id": "repo-b", "path": str(repo_b), "last_sha": sha_b1},
                ],
            },
        )
        rec_dir = self.sprints / "receipts" / "001"
        shared_fb = {"item": "T-001", "type": "reason", "note": "共享备注"}
        unique_fb = {"item": "F-001", "type": "issue", "note": "接口联调待确认"}
        rec_a = self.write_json(
            rec_dir / "a.receipt.json",
            {
                "sprint": SPRINT,
                "repo": "repo-a",
                "items": ["T-001", "C-001"],
                "result": "completed",
                "summary": "repo-a 完成",
                "changed_files": ["app.py"],
                "checks": "pytest PASS",
                "contract_changed": "",
                "feedback": [shared_fb],
            },
        )
        rec_b = self.write_json(
            rec_dir / "b.receipt.json",
            {
                "sprint": SPRINT,
                "repo": "repo-b",
                "items": ["F-001"],
                "result": "completed",
                "summary": "repo-b 完成但契约变更",
                "changed_files": ["api.py"],
                "checks": "mvn test PASS",
                "contract_changed": "POST /orders 新增字段",
                "feedback": [shared_fb, unique_fb],
            },
        )

        res = self.cli("close", SPRINT, self.hub, "--move", "C-001", ok=True)
        self.assertIn("contract_changed", res.stdout)

        done_path = self.sprints / f"{SPRINT}.done.json"
        self.assertTrue(done_path.exists())
        done = json.loads(done_path.read_text(encoding="utf-8"))
        self.assertEqual(done["completed"], ["T-001", "F-001"])
        self.assertEqual(done["moved_next"], ["C-001"])
        self.assertEqual(done["feedback"], [shared_fb, unique_fb])

        # Only repo-a advances last_sha; repo-b stays at sha_b1 due to contract_changed.
        repos_after = json.loads(repos_path.read_text(encoding="utf-8"))["repos"]
        by_id = {entry["id"]: entry for entry in repos_after}
        self.assertEqual(by_id["repo-a"]["last_sha"], sha_a2)
        self.assertEqual(by_id["repo-b"]["last_sha"], sha_b1)

        # Sprint and receipts are NOT archived prematurely.
        self.assertTrue(sprint_path.exists())
        self.assertTrue(rec_a.exists())
        self.assertTrue(rec_b.exists())
        self.assertFalse((self.sprints / "archive" / sprint_path.name).exists())

    # ── 11. close partial/blocked, --no-advance-sha, invalid receipt ────────
    def test_close_partial_receipt_and_no_advance_sha_and_invalid_receipt(self):
        self.require_git()
        repo_a, sha_a1, _sha_a2 = self.init_git_repo("repo-partial-a")
        repo_b, sha_b1, sha_b2 = self.init_git_repo("repo-partial-b")

        self.write_backlog([make_item("T-001"), make_item("F-001")])
        self.write_sprint(SPRINT, ["- T-001 任务一 (M)", "- F-001 任务二 (M)"])
        repos_path = self.write_json(
            self.docs / "repos.json",
            {
                "schema": 2,
                "repos": [
                    {"id": "repo-a", "path": str(repo_a), "last_sha": sha_a1},
                    {"id": "repo-b", "path": str(repo_b), "last_sha": sha_b1},
                ],
            },
        )
        rec_dir = self.sprints / "receipts" / "001"
        self.write_json(
            rec_dir / "a.receipt.json",
            {
                "sprint": SPRINT,
                "repo": "repo-a",
                "items": ["T-001"],
                "result": "partial",
                "summary": "未全完成",
                "changed_files": ["a.py"],
                "contract_changed": "",
            },
        )
        self.write_json(
            rec_dir / "b.receipt.json",
            {
                "sprint": SPRINT,
                "repo": "repo-b",
                "items": ["F-001"],
                "result": "completed",
                "summary": "已完成",
                "changed_files": ["b.py"],
                "contract_changed": "",
            },
        )

        # --no-advance-sha skips updating both repos.
        self.cli("close", SPRINT, self.hub, "--no-advance-sha", ok=True)
        done = json.loads((self.sprints / f"{SPRINT}.done.json").read_text(encoding="utf-8"))
        self.assertEqual(done["completed"], ["F-001"])
        self.assertEqual(done["moved_next"], ["T-001"])
        by_id = {r["id"]: r for r in json.loads(repos_path.read_text(encoding="utf-8"))["repos"]}
        self.assertEqual(by_id["repo-a"]["last_sha"], sha_a1)
        self.assertEqual(by_id["repo-b"]["last_sha"], sha_b1)

        # Normal close advances repo-b only; repo-a has partial.
        self.cli("close", SPRINT, self.hub, ok=True)
        by_id = {r["id"]: r for r in json.loads(repos_path.read_text(encoding="utf-8"))["repos"]}
        self.assertEqual(by_id["repo-a"]["last_sha"], sha_a1)
        self.assertEqual(by_id["repo-b"]["last_sha"], sha_b2)

        # Invalid receipt fails close cleanly.
        self.write_text(rec_dir / "bad.receipt.json", "{broken")
        fail_res = self.cli("close", SPRINT, self.hub, ok=False)
        self.assertIn("回执校验失败", fail_res.stdout)

    # ── 12. drift ───────────────────────────────────────────────────────────
    def test_drift_increment_clean_unreachable_empty_path_base_and_mark(self):
        self.require_git()
        repo, sha1, sha2 = self.init_git_repo("drift-repo")
        repos_path = self.write_json(
            self.docs / "repos.json",
            {
                "schema": 2,
                "repos": [
                    {"id": "svc", "path": str(repo), "last_sha": sha1},
                    {"id": "manual", "path": ""},
                ],
            },
        )

        # Shows increment + manual fallback for empty path.
        inc_out = self.cli("drift", self.hub, ok=True).stdout
        self.assertIn("feat: add order check", inc_out)
        self.assertIn("app.py", inc_out)
        self.assertIn("[manual]", inc_out)
        self.assertIn("人工粘贴", inc_out)

        # --mark atomically updates last_sha and subsequent drift reports clean.
        mark_out = self.cli("drift", self.hub, "--mark", "svc", sha2, ok=True).stdout
        self.assertIn("last_sha 已更新", mark_out)
        saved = json.loads(repos_path.read_text(encoding="utf-8"))["repos"]
        self.assertEqual(saved[0]["last_sha"], sha2)

        clean_out = self.cli("drift", self.hub, ok=True).stdout
        self.assertIn("无增量变动", clean_out)

        # --base overrides cursor without mutating repos.json.
        base_out = self.cli("drift", self.hub, "--base", sha1, ok=True).stdout
        self.assertIn("feat: add order check", base_out)
        self.assertEqual(json.loads(repos_path.read_text(encoding="utf-8"))["repos"][0]["last_sha"], sha2)

        # Unknown repo for --mark fails cleanly.
        self.cli("drift", self.hub, "--mark", "ghost", sha2, ok=False)

        # Unreachable/invalid last_sha warns cleanly and suggests --base.
        self.write_json(
            repos_path,
            {"schema": 2, "repos": [{"id": "svc", "path": str(repo), "last_sha": "0" * 40}]},
        )
        unreach_out = self.cli("drift", self.hub, ok=True).stdout
        self.assertIn("不可达", unreach_out)
        self.assertIn("--base", unreach_out)

    # ── 13. trend ───────────────────────────────────────────────────────────
    def test_trend_counts_sizes_three_sprint_avg_and_repeated_carryover(self):
        archive = self.sprints / "archive"
        archive.mkdir(parents=True, exist_ok=True)
        specs = [
            (
                archive,
                "sprint-001-2026-09-01",
                ["- T-001 任务1 (S)", "- T-002 任务2 (M)", "- T-003 任务3 (L)"],
                ["T-001"],
                ["T-003"],
                ".done.processed.json",
            ),
            (
                archive,
                "sprint-002-2026-09-15",
                ["- T-002 任务2 (M)", "- T-003 任务3 (L)", "- C-001 改进1 (S)"],
                ["T-002", "C-001"],
                ["T-003"],
                ".done.processed.json",
            ),
            (
                self.sprints,
                "sprint-003-2026-10-01",
                ["- T-003 任务3 (L)", "- F-001 功能1 (M)", "- F-002 功能2 (S)"],
                ["T-003", "F-001", "F-002"],
                [],
                ".done.processed.json",
            ),
            (
                self.sprints,
                "sprint-004-2026-10-15",
                ["- T-004 任务4 (M)", "- T-005 任务5 (S)"],
                ["T-004"],
                ["T-005"],
                ".done.processed.json",
            ),
        ]
        for folder, stem, tasks, completed, moved_next, suffix in specs:
            self.write_text(
                folder / f"{stem}.md",
                "\n".join(["# " + stem, "- 状态: 已关闭", "## 任务清单", *tasks, ""]),
            )
            self.write_json(
                folder / f"{stem}{suffix}",
                {"completed": completed, "moved_next": moved_next, "feedback": []},
            )

        out = self.cli("trend", self.hub, ok=True).stdout
        self.assertIn("Sprint 趋势（已关闭 4 个）：", out)
        self.assertIn("承诺 3 条 / 完成 1 条（S=1 / M=0 / L=0），1 顺延", out)
        self.assertIn("承诺 3 条 / 完成 2 条（S=1 / M=1 / L=0），1 顺延", out)
        self.assertIn("承诺 3 条 / 完成 3 条（S=1 / M=1 / L=1），0 顺延", out)
        self.assertIn("承诺 2 条 / 完成 1 条（S=0 / M=1 / L=0），1 顺延", out)
        # Trailing 3-Sprint average uses Sprints 2,3,4: (2+3+1)/3 = 2.0 (NOT 4-Sprint avg 1.8).
        self.assertIn("近 3 个 Sprint 平均完成 2.0 条", out)
        self.assertIn("反复顺延（≥2 次，拆解/范围信号）：T-003", out)
        self.assertNotIn("点", out)
        self.assertNotIn("points", out.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
