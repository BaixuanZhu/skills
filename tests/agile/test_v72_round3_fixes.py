#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agile 7.2.6 第三轮外部审计残留缺陷回归测试（Python 3.9+，仅标准库，跨平台沙盒）。

覆盖：
1. backlog-patch append_detail 只校验新增行，不连坐历史旧 detail；显式 set.detail 仍全量校验；
2. 同仓部分完成部分顺延官方写法（completed 列已完成 + --move 顺延，不推进 last_sha），
   以及 SKILL 警告的反例（partial 只列未完成项会把未列出项一并顺延）与代码行为一致；
3. .done.processed.json 不再被当作 Sprint manifest（无幽灵 Sprint、check/brief 正常），
   原地 mv 改名 .done.json -> .done.processed.json 与一步归档 mv 均被钩子放行；
4. PreToolUse Python AST 检测：多行变量/Path 拼接写入、open('w')、os.remove、shutil.move 拦截，
   写 result.txt 提 backlog.json 的良性脚本、只读脚本不误拦；python -c 内联删除/移动拦截；
   git checkout/restore . 在中枢内拦截、在中枢外业务仓不误拦、--staged 放行；
5. 同仓两卡（unit != repo）两份回执均被 close 读取；任务卡正文带官方回执口径提示。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
AGILE_PY = REPO_ROOT / "plugins" / "agile" / "scripts" / "agile.py"

sys.path.insert(0, str(AGILE_PY.parent))
import agile as agile_mod  # noqa: E402


def run_cli(args, stdin_obj=None, cwd=None):
    data = None if stdin_obj is None else json.dumps(stdin_obj, ensure_ascii=False).encode("utf-8")
    p = subprocess.run(
        [sys.executable, "-B", str(AGILE_PY)] + [str(a) for a in args],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(cwd) if cwd else None,
    )
    return p.returncode, p.stdout.decode("utf-8", errors="replace"), p.stderr.decode("utf-8", errors="replace")


def bash_hook(cmd, cwd):
    rc, out, err = run_cli(["hook-pre-bash"], {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd)})
    if rc != 0:
        raise AssertionError(f"hook-pre-bash rc={rc} err={err}")
    return json.loads(out) if out.strip().startswith("{") else {}


def make_item(iid, repos, detail=None):
    return {
        "id": iid, "title": f"标题{iid}", "type": "功能", "size": "M", "priority": "Must", "status": "todo",
        "confirmed": True, "repos": list(repos), "refs": [], "detail": list(detail or []),
        "created_at": "2026-12-01",
    }


class AgileRound3FixesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agile-r3-"))

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def seed_hub(self, name, items, repos=("tam-admin-server",)):
        root = self.tmp / name
        docs = root / "agile-docs"
        (root / "sprints").mkdir(parents=True, exist_ok=True)
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "backlog.json").write_text(json.dumps({
            "schema": 2, "phases": [{"id": 1, "title": "P", "items": items}],
        }, ensure_ascii=False), encoding="utf-8")
        (docs / "repos.json").write_text(json.dumps({
            "schema": 2, "repos": [{"id": r, "path": "", "branch": "HEAD"} for r in repos],
        }, ensure_ascii=False), encoding="utf-8")
        return root

    def test_backlog_patch_append_detail_only_checks_new_lines(self):
        root = self.seed_hub("patch", [
            make_item("B-040", ["tam-admin-server"], ["历史行：配置 no_source 字段来源说明"]),
            make_item("F-025", ["tam-admin-server"], ["历史行：详见 ADR-039 口径"]),
        ], repos=("tam-admin-server",))
        before = (root / "agile-docs" / "backlog.json").read_bytes()

        rc, out, _ = run_cli(["backlog-patch", "--root", str(root)], {
            "target": "backlog",
            "patch": [{"id": "B-040", "set": {"status": "completed"}, "append_detail": ["终版摘要：已完成配置下发"]}],
        })
        self.assertEqual(rc, 0, out)
        self.assertTrue(json.loads(out)["ok"])

        rc2, out2, _ = run_cli(["backlog-patch", "--root", str(root)], {
            "target": "backlog",
            "patch": [{"id": "F-025", "set": {"status": "completed"}, "append_detail": ["终版摘要：联调通过"]}],
        })
        self.assertEqual(rc2, 0, out2)

        data = json.loads((root / "agile-docs" / "backlog.json").read_text(encoding="utf-8"))
        items = {it["id"]: it for ph in data["phases"] for it in ph["items"]}
        self.assertEqual(items["B-040"]["status"], "completed")
        self.assertEqual(items["B-040"]["detail"], ["历史行：配置 no_source 字段来源说明", "终版摘要：已完成配置下发"])
        self.assertEqual(items["F-025"]["detail"][0], "历史行：详见 ADR-039 口径")

        # 新追加行自身违规仍拦截，且失败不落盘
        after_good = (root / "agile-docs" / "backlog.json").read_bytes()
        self.assertNotEqual(before, after_good)
        rc3, out3, _ = run_cli(["backlog-patch", "--root", str(root)], {
            "target": "backlog",
            "patch": [{"id": "B-040", "append_detail": ["修改 OrderService.java 的字段"]}],
        })
        self.assertEqual(rc3, 1)
        self.assertFalse(json.loads(out3)["ok"])
        self.assertEqual((root / "agile-docs" / "backlog.json").read_bytes(), after_good)

        # 显式 set.detail 整体替换仍做全量校验
        rc4, _out4, _ = run_cli(["backlog-patch", "--root", str(root)], {
            "target": "backlog",
            "patch": [{"id": "B-040", "set": {"detail": ["保留旧行 no_source"]}}],
        })
        self.assertEqual(rc4, 1)
        self.assertEqual((root / "agile-docs" / "backlog.json").read_bytes(), after_good)

    def test_close_partial_official_and_antipattern_semantics(self):
        root = self.seed_hub("partial", [
            make_item("B-038", ["tam-admin-server"]),
            make_item("B-039", ["tam-admin-server"]),
            make_item("B-040", ["tam-admin-server"]),
        ])
        rc, out, _ = run_cli(["sprint-render", "--root", str(root)], {
            "seq": 18, "date": "20261228",
            "cards": [{"unit": "tam-admin-server", "items": ["B-038", "B-039", "B-040"], "goal": "g"}],
        })
        self.assertEqual(rc, 0, out)
        stem = "sprint-018-20261228"
        manifest = json.loads((root / "sprints" / f"{stem}.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assignments"]), 1, "单卡 manifest 也应有 assignments 保证 close 同源定位")

        # 建一个真实 git 业务仓并配置 repos.json path/last_sha，实测游标不被顺延项推进
        biz = root / "biz-tam"
        biz.mkdir()
        subprocess.run(["git", "init"], cwd=str(biz), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=str(biz), check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=str(biz), check=True)
        (biz / "a.py").write_text("print(1)\n", encoding="utf-8")
        subprocess.run(["git", "add", "a.py"], cwd=str(biz), check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=str(biz), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        head_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(biz), check=True, stdout=subprocess.PIPE
        ).stdout.decode().strip()
        repos_file = root / "agile-docs" / "repos.json"
        rp = json.loads(repos_file.read_text(encoding="utf-8"))
        rp["repos"][0]["path"] = str(biz)
        rp["repos"][0]["last_sha"] = head_sha
        repos_file.write_text(json.dumps(rp, ensure_ascii=False), encoding="utf-8")

        rc_dir = root / "sprints" / "receipts" / "018"
        rc_dir.mkdir(parents=True, exist_ok=True)
        rec_path = rc_dir / "tam-admin-server.receipt.json"

        # 官方推荐：completed 只列已完成 + --move 顺延未完成，不推进 last_sha
        rec_path.write_text(json.dumps({
            "sprint": stem, "repo": "tam-admin-server", "items": ["B-038", "B-039"],
            "result": "completed", "summary": "完成2项，B-040顺延", "changed_files": ["a.py"],
        }, ensure_ascii=False), encoding="utf-8")
        # 先验证漏传 --move 被拒绝（不静默顺延，也不推 last_sha）
        rc_no_move, out_no_move, _ = run_cli(["close", stem, str(root)])
        self.assertEqual(rc_no_move, 1, out_no_move)
        self.assertIn("--move", out_no_move)
        self.assertEqual(json.loads(repos_file.read_text(encoding="utf-8"))["repos"][0]["last_sha"], head_sha)

        rc_c, out_c, _ = run_cli(["close", stem, str(root), "--move", "B-040"])
        self.assertEqual(rc_c, 0, out_c)
        done = json.loads((root / "sprints" / f"{stem}.done.json").read_text(encoding="utf-8"))
        self.assertEqual(done["completed"], ["B-038", "B-039"])
        self.assertEqual(done["moved_next"], ["B-040"])
        self.assertIn("含顺延未完成条目", out_c)
        rp_after = json.loads(repos_file.read_text(encoding="utf-8"))
        self.assertEqual(rp_after["repos"][0]["last_sha"], head_sha, "有顺延项时不得推进 last_sha")

        # 文档警示的反例：单份 partial 只列未完成项 -> 未列出的已完成项也顺延（行为与文档警示一致）
        rec_path.write_text(json.dumps({
            "sprint": stem, "repo": "tam-admin-server", "items": ["B-040"],
            "result": "partial", "summary": "只列未完成项", "changed_files": ["a.py"],
        }, ensure_ascii=False), encoding="utf-8")
        rc_c2, out_c2, _ = run_cli(["close", stem, str(root), "--no-advance-sha"])
        self.assertEqual(rc_c2, 0, out_c2)
        done2 = json.loads((root / "sprints" / f"{stem}.done.json").read_text(encoding="utf-8"))
        self.assertEqual(done2["completed"], [])
        self.assertEqual(done2["moved_next"], ["B-038", "B-039", "B-040"])

    def test_close_same_repo_multi_unit_receipts_both_read(self):
        root = self.seed_hub("twounit", [
            make_item("B-001", ["tam-admin-server"]),
            make_item("B-002", ["tam-admin-server"]),
        ])
        rc, out, _ = run_cli(["sprint-render", "--root", str(root)], {
            "seq": 19, "date": "20261228",
            "cards": [
                {"unit": "tam-admin-server-1", "repo": "tam-admin-server", "items": ["B-001"], "goal": "g1"},
                {"unit": "tam-admin-server-2", "repo": "tam-admin-server", "items": ["B-002"], "goal": "g2"},
            ],
        })
        self.assertEqual(rc, 0, out)
        stem = "sprint-019-20261228"
        rc_dir = root / "sprints" / "receipts" / "019"
        rc_dir.mkdir(parents=True, exist_ok=True)
        (rc_dir / "tam-admin-server-1.receipt.json").write_text(json.dumps({
            "sprint": stem, "repo": "tam-admin-server", "items": ["B-001"], "result": "completed",
            "summary": "卡1完成", "changed_files": ["a.py"],
        }, ensure_ascii=False), encoding="utf-8")
        (rc_dir / "tam-admin-server-2.receipt.json").write_text(json.dumps({
            "sprint": stem, "repo": "tam-admin-server", "items": ["B-002"], "result": "partial",
            "summary": "卡2未完成", "changed_files": ["b.py"],
        }, ensure_ascii=False), encoding="utf-8")
        rc_c, out_c, _ = run_cli(["close", stem, str(root), "--no-advance-sha"])
        self.assertEqual(rc_c, 0, out_c)
        self.assertNotIn("忽略未在 manifest 回执清单中的文件", out_c)
        done = json.loads((root / "sprints" / f"{stem}.done.json").read_text(encoding="utf-8"))
        self.assertEqual(done["completed"], ["B-001"])
        self.assertEqual(done["moved_next"], ["B-002"])

    def test_done_processed_lifecycle_no_ghost_manifest(self):
        root = self.seed_hub("doneproc", [make_item("B-038", ["tam-admin-server"])])
        run_cli(["sprint-render", "--root", str(root)], {
            "seq": 20, "date": "20261228",
            "cards": [{"unit": "tam-admin-server", "items": ["B-038"], "goal": "g"}],
        })
        stem = "sprint-020-20261228"
        sdir = root / "sprints"
        (sdir / f"{stem}.done.json").write_text(
            '{"completed":["B-038"],"moved_next":[],"feedback":[]}\n', encoding="utf-8"
        )
        run_cli(["sprint-set-status", stem, "closed", "--root", str(root)])
        run_cli(["backlog-patch", "--root", str(root)], {
            "target": "backlog",
            "patch": [{"id": "B-038", "set": {"status": "completed"}, "append_detail": ["终版摘要：验收通过"]}],
        })

        mv_cmd = f"mv sprints/{stem}.done.json sprints/{stem}.done.processed.json"
        self.assertIsNone(agile_mod._segment_bash_block_reason(mv_cmd, root))
        self.assertNotEqual(bash_hook(mv_cmd, root).get("decision"), "block")

        (sdir / f"{stem}.done.json").rename(sdir / f"{stem}.done.processed.json")
        self.assertFalse(agile_mod.is_sprint_manifest_name(f"{stem}.done.processed.json"))
        self.assertEqual([row[1] for row in agile_mod.scan_sprints(root)], [stem])

        rc_chk, out_chk, _ = run_cli(["check", str(root)])
        self.assertEqual(rc_chk, 0, out_chk)
        rc_br, out_br, _ = run_cli(["brief", str(root)])
        self.assertEqual(rc_br, 0, out_br)
        self.assertNotIn("done.processed.json 的 schema", out_br)

        # 归档 mv 放行：一步 mv .done.json 到 archive 改名，或已改名的 .done.processed.json 移入 archive
        self.assertIsNone(
            agile_mod._segment_bash_block_reason(f"mv sprints/{stem}.done.json sprints/archive/{stem}.done.processed.json", root)
        )
        self.assertIsNone(
            agile_mod._segment_bash_block_reason(f"mv sprints/{stem}.done.processed.json sprints/archive/", root)
        )
        archive = sdir / "archive"
        archive.mkdir()
        for suffix in (".json", ".md", ".done.processed.json"):
            (sdir / f"{stem}{suffix}").rename(archive / f"{stem}{suffix}")
        rc_chk2, out_chk2, _ = run_cli(["check", str(root)])
        self.assertEqual(rc_chk2, 0, out_chk2)

    def test_pre_bash_python_ast_scripts_and_inline_precision(self):
        root = self.seed_hub("bashast", [make_item("B-038", ["tam-admin-server"])])
        scripts = {
            "evil_var.py": "from pathlib import Path\ntarget = Path('agile-docs/backlog.json')\ntarget.write_text('{}')\n",
            "evil_multiline.py": "from pathlib import Path\nPath(\n  'agile-docs/backlog.json'\n).write_text('{}')\n",
            "evil_with.py": "with open('agile-docs/backlog.json', 'w') as f:\n    f.write('{}')\n",
            "evil_osremove.py": "import os\nos.remove('agile-docs/backlog.json')\n",
            "evil_move.py": "import shutil\nshutil.move('agile-docs/backlog.json', 'x.json')\n",
            "evil_write_handle.py": "import json\nfp = open('agile-docs/backlog.json', 'w')\njson.dump({}, fp)\nfp.close()\n",
        }
        for name, content in scripts.items():
            (root / name).write_text(content, encoding="utf-8")
            with self.subTest(script=name):
                reason = agile_mod._segment_bash_block_reason(f"python {name}", root)
                self.assertIsNotNone(reason, f"应拦截 {name}")
                self.assertEqual(bash_hook(f"python {name}", root).get("decision"), "block")

        good_scripts = {
            "good_result.py": "from pathlib import Path\nPath('result.txt').write_text('backlog.json 格式说明')\n",
            "read_only.py": "import json\njson.load(open('agile-docs/backlog.json'))\n",
            "good_with_read.py": "import json\nwith open('agile-docs/backlog.json', encoding='utf-8') as f:\n    json.load(f)\n",
            "type_hint.py": "from pathlib import Path\ndef load(p: Path) -> dict:\n    # backlog.json 类型说明\n    return {}\n",
        }
        for name, content in good_scripts.items():
            (root / name).write_text(content, encoding="utf-8")
            with self.subTest(good_script=name):
                self.assertIsNone(agile_mod._segment_bash_block_reason(f"python {name}", root))
                self.assertNotEqual(bash_hook(f"python {name}", root).get("decision"), "block")

        evil_inline = [
            'python -c "import os; os.remove(\'agile-docs/backlog.json\')"',
            'python -c "import shutil; shutil.move(\'agile-docs/backlog.json\', \'x.json\')"',
            'python -c "from pathlib import Path; Path(\'agile-docs/backlog.json\').write_text(\'{}\')"',
        ]
        for cmd in evil_inline:
            with self.subTest(inline=cmd):
                self.assertIsNotNone(agile_mod._segment_bash_block_reason(cmd, root))
                self.assertEqual(bash_hook(cmd, root).get("decision"), "block")
        self.assertIsNone(
            agile_mod._segment_bash_block_reason('python -c "import json; json.load(open(\'agile-docs/backlog.json\'))"', root)
        )

    def test_pre_bash_git_wide_checkout_scope(self):
        root = self.seed_hub("github", [make_item("B-038", ["tam-admin-server"])])
        outside = self.tmp / "biz-repo"
        outside.mkdir()
        for cmd in ("git checkout -- .", "git checkout .", "git restore .", "git checkout -- agile-docs"):
            with self.subTest(hub_cmd=cmd):
                self.assertIsNotNone(agile_mod._segment_bash_block_reason(cmd, root))
        self.assertIsNone(agile_mod._segment_bash_block_reason("git restore --staged .", root))
        # 业务仓 cwd（无 agile-docs 祖先）跑 git checkout -- . 不误拦
        self.assertIsNone(agile_mod._segment_bash_block_reason("git checkout -- .", outside))
        self.assertIsNone(agile_mod._segment_bash_block_reason("git restore .", outside))

    def test_docs_and_card_prompt_carry_official_partial_rule(self):
        root = self.seed_hub("docscheck", [make_item("B-038", ["tam-admin-server"])])
        rc, out, _ = run_cli(["sprint-render", "--root", str(root)], {
            "seq": 21, "date": "20261228",
            "cards": [{"unit": "tam-admin-server", "items": ["B-038"], "goal": "g"}],
        })
        self.assertEqual(rc, 0, out)
        manifest = json.loads((root / "sprints" / "sprint-021-20261228.json").read_text(encoding="utf-8"))
        for block in manifest["blocks"].values():
            self.assertIn("回执口径", block)
            self.assertIn("--move", block)

        skill_sprint = (REPO_ROOT / "skills" / "agile-sprint" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("未做完的列 ID + `result=partial`", skill_sprint)
        self.assertIn("只列已完成 ID", skill_sprint)
        # 插件目录镜像与源文档一致
        mirror = (REPO_ROOT / "plugins" / "agile" / "skills" / "agile-sprint" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(mirror, skill_sprint)


if __name__ == "__main__":
    unittest.main()
