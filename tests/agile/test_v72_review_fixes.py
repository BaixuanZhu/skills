#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agile 7.2.x 外部消费端审查反馈回归测试（Python 3.9+，仅标准库，跨平台沙盒）。

覆盖：
- close 回执归属严格核对：sprint 字段串轮/乱写拒绝、非应承接仓代报拒绝、未声明残留回执忽略、
  单仓 completed 回执漏列拒绝（--move 显式顺延可豁免且不推进该仓 last_sha）；
- 跨仓执行 cwd 下写回执 PostToolUse 按回执路径反推中枢根做交叉校验；
- backlog-patch 字段级校验：未改 detail/refs 不被历史旧账卡死，改了则仍严格拦截；
- sprint-render repo 注册校验、manifest/md/prompt 一致性 check 与钩子、重渲清理旧 prompt、
  默认落 <root>/sprints、manifest_brief 同仓合并；
- PreToolUse 防误伤（备份 cp、grep '->'、归档 mv、类型注解脚本）与补漏（git checkout/restore、引号内分号 -c）；
- sprint-migrate 迁移存量纯 .md 且保留原 .md 字节，迁移后 sprint-set-status 与 check 闭环。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
AGILE_PY = TESTS_DIR.parent.parent / "plugins" / "agile" / "scripts" / "agile.py"

sys.path.insert(0, str(AGILE_PY.parent))
import agile as agile_mod  # noqa: E402

STEM = "sprint-017-20261228"
SEQ = "017"


def run_cli(args, stdin_obj=None, cwd=None):
    data = None if stdin_obj is None else json.dumps(stdin_obj, ensure_ascii=False).encode("utf-8")
    p = subprocess.run(
        [sys.executable, "-B", str(AGILE_PY)] + [str(a) for a in args],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(cwd) if cwd else None,
    )
    return p.returncode, p.stdout.decode("utf-8", errors="replace"), p.stderr.decode("utf-8", errors="replace")


def hook(cmd_name, payload):
    rc, out, err = run_cli([cmd_name], payload)
    assert rc == 0, f"{cmd_name} rc={rc} stderr={err}"
    return json.loads(out) if out.strip().startswith("{") else {}


class AgileReviewFixesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agile-revfix-"))

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def seed_hub(self, name, sprint_dir_style="root", repos=("api-server", "web-app")):
        root = self.tmp / name
        docs = root / "agile-docs"
        sprints = (root / "sprints") if sprint_dir_style == "root" else (docs / "sprints")
        docs.mkdir(parents=True, exist_ok=True)
        (sprints / "receipts" / SEQ).mkdir(parents=True, exist_ok=True)
        items = [
            {"id": "F-101", "title": "跨仓结算", "type": "功能", "size": "M", "priority": "Must", "status": "todo",
             "confirmed": True, "repos": list(repos), "refs": [], "detail": ["业务目标"], "created_at": "2026-12-01"},
            {"id": "B-041", "title": "Web 单仓修复", "type": "缺陷", "size": "S", "priority": "Should", "status": "todo",
             "confirmed": True, "repos": ["web-app"], "refs": [], "detail": ["页面修正"], "created_at": "2026-12-01"},
        ]
        (docs / "backlog.json").write_text(
            json.dumps({"schema": 2, "phases": [{"id": 1, "title": "P1", "items": items}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (docs / "repos.json").write_text(
            json.dumps({"schema": 2, "repos": [{"id": r, "path": "", "branch": "HEAD", "last_sha": ""} for r in repos]}, ensure_ascii=False),
            encoding="utf-8",
        )
        spec = {
            "seq": 17, "date": "20261228", "theme": "联调轮次", "sprints_dir": "sprints" if sprint_dir_style == "root" else "agile-docs/sprints",
            "cards": [
                {"unit": "api-server", "repo": "api-server", "items": ["F-101"], "goal": "接口", "acceptance": ["200"]},
                {"unit": "web-app", "repo": "web-app", "items": ["F-101", "B-041"], "goal": "页面", "acceptance": ["可见"]},
            ],
        }
        sp = self.tmp / (name + "-spec.json")
        sp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        rc, out, _ = run_cli(["sprint-render", "--input", sp, "--root", root])
        self.assertEqual(rc, 0, out)
        return root, sprints

    def write_rec(self, sprints, unit, sprint_ref, repo, ids, result="completed"):
        p = sprints / "receipts" / SEQ / (unit + ".receipt.json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({
            "sprint": sprint_ref, "repo": repo, "items": ids, "result": result,
            "summary": unit, "changed_files": ["src/a.ts"], "checks": "ok", "contract_changed": "",
        }, ensure_ascii=False), encoding="utf-8")
        return p

    def test_close_rejects_wrong_sprint_ref_and_stale_round(self):
        for bad_ref in ("sprint-016-20261201", "错的描述", "sprint-999-20990101", "016"):
            root, sprints = self.seed_hub("c1a_" + str(abs(hash(bad_ref))))
            self.write_rec(sprints, "api-server", bad_ref, "api-server", ["F-101"])
            self.write_rec(sprints, "web-app", STEM, "web-app", ["F-101", "B-041"])
            rc, out, _ = run_cli(["close", STEM, root, "--no-advance-sha"])
            self.assertEqual(rc, 1, f"sprint={bad_ref} 不应通过 close：{out}")
            self.assertFalse((sprints / (STEM + ".done.json")).exists())

    def test_close_rejects_foreign_item_voting_and_ignores_stray_receipts(self):
        # 1) 单仓 B-041（web-app）被 api-server 代投 completed -> 拒绝
        root, sprints = self.seed_hub("c1b")
        self.write_rec(sprints, "api-server", STEM, "api-server", ["F-101", "B-041"])
        self.write_rec(sprints, "web-app", STEM, "web-app", ["F-101"])
        rc, out, _ = run_cli(["close", STEM, root, "--no-advance-sha"])
        self.assertEqual(rc, 1, out)
        self.assertIn("代报", out)

        # 2) 修正代报与漏列 + 目录放多余残留 partial/blocked 回执（未在 assignments 声明）-> 忽略并正常 close
        self.write_rec(sprints, "api-server", STEM, "api-server", ["F-101"])
        self.write_rec(sprints, "web-app", STEM, "web-app", ["F-101", "B-041"])
        self.write_rec(sprints, "stray-old", STEM, "api-server", ["F-101"], result="blocked")
        rc2, out2, _ = run_cli(["close", STEM, root, "--no-advance-sha"])
        self.assertEqual(rc2, 0, out2)
        self.assertIn("忽略", out2)
        done = json.loads((sprints / (STEM + ".done.json")).read_text(encoding="utf-8"))
        self.assertEqual(done["completed"], ["F-101", "B-041"])

    def test_close_completed_omission_rejected_and_move_keeps_sha_untouched(self):
        root, sprints = self.seed_hub("c1d")
        # 给 web-app 建一个可访问的本地 git 仓用于验证 last_sha 不被误推
        web_git = root / "web-git"
        web_git.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=str(web_git), check=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "--allow-empty", "-q", "-m", "init"],
                       cwd=str(web_git), check=True)
        repos_path = root / "agile-docs" / "repos.json"
        rp = json.loads(repos_path.read_text(encoding="utf-8"))
        rp["repos"][1]["path"] = str(web_git)
        repos_path.write_text(json.dumps(rp, ensure_ascii=False), encoding="utf-8")

        self.write_rec(sprints, "api-server", STEM, "api-server", ["F-101"])
        # web-app 顶层 completed 但漏列 B-041
        self.write_rec(sprints, "web-app", STEM, "web-app", ["F-101"], result="completed")
        rc, out, _ = run_cli(["close", STEM, root])
        self.assertEqual(rc, 1, out)
        self.assertIn("B-041", out)

        # 显式 --move B-041 后允许 close，但 B-041 进 moved_next 且 web-app last_sha 不推进
        rc2, out2, _ = run_cli(["close", STEM, root, "--move", "B-041"])
        self.assertEqual(rc2, 0, out2)
        done = json.loads((sprints / (STEM + ".done.json")).read_text(encoding="utf-8"))
        self.assertEqual(done["moved_next"], ["B-041"])
        rp_after = json.loads(repos_path.read_text(encoding="utf-8"))
        self.assertEqual(rp_after["repos"][1]["last_sha"], "", "有顺延条目时不得自动推进 last_sha")

    def test_post_write_receipt_hook_uses_file_hub_root_not_session_cwd(self):
        root, sprints = self.seed_hub("c2")
        ext_cwd = self.tmp / "external-code-repo"
        ext_cwd.mkdir()
        rp = self.write_rec(sprints, "web-app", STEM, "ghost-repo", ["T-999"])
        res = hook("hook-post-write", {"cwd": str(ext_cwd), "tool_input": {"file_path": str(rp)}})
        text = json.dumps(res, ensure_ascii=False)
        self.assertIn("T-999", text)
        self.assertIn("ghost-repo", text)

    def test_backlog_patch_only_validates_changed_detail_and_refs_fields(self):
        root = self.tmp / "c3"
        docs = root / "agile-docs"
        docs.mkdir(parents=True)
        (docs / "decisions.json").write_text(json.dumps({
            "schema": 2,
            "decisions": [
                {"id": "D-001", "decision": "旧决策", "outcome": "替代", "status": "superseded", "superseded_by": "D-002",
                 "basis": "裁决", "date": "2026-11-01", "refs": []},
                {"id": "D-002", "decision": "新决策", "outcome": "做", "status": "active", "basis": "裁决", "date": "2026-11-20", "refs": ["D-001"]},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        bpath = docs / "backlog.json"
        bpath.write_text(json.dumps({
            "schema": 2,
            "phases": [{"id": 1, "title": "P1", "items": [
                {"id": "B-040", "title": "旧条目", "type": "缺陷", "size": "S", "priority": "Must", "status": "todo",
                 "confirmed": True, "repos": [], "refs": ["D-001"],
                 "detail": ["旧实现 token_version 需同步，参考 decisions.json 与 D-001"], "created_at": "2026-10-01"},
            ]}],
        }, ensure_ascii=False), encoding="utf-8")
        # 基线 refs 指 superseded 时 check 可能报跨文件提醒，但 backlog-patch 只改 status 不应被 detail/refs 旧账卡死
        rc, out, _ = run_cli(["backlog-patch", "--root", root],
                             {"target": "backlog", "patch": [{"id": "B-040", "set": {"status": "deferred"}}]})
        self.assertEqual(rc, 0, out)
        disk = json.loads(bpath.read_text(encoding="utf-8"))["phases"][0]["items"][0]
        self.assertEqual(disk["status"], "deferred")

        # 但本次若改 refs 指向 superseded -> 仍拒绝；本次若改 detail 含代码标识符 -> 仍拒绝
        rc_bad_ref, _, _ = run_cli(["backlog-patch", "--root", root],
                                   {"target": "backlog", "patch": [{"id": "B-040", "set": {"refs": ["D-001"]}}]})
        self.assertEqual(rc_bad_ref, 1)
        rc_bad_det, _, _ = run_cli(["backlog-patch", "--root", root],
                                   {"target": "backlog", "patch": [{"id": "B-040", "append_detail": ["修改 OrderService.java"]}]})
        self.assertEqual(rc_bad_det, 1)

    def test_repo_registration_view_integrity_cleanup_and_sprints_dir_default(self):
        # C4：多仓卡 repo 未注册/未传且 unit 非注册仓 -> 拒绝
        root = self.tmp / "c4"
        (root / "agile-docs").mkdir(parents=True)
        (root / "agile-docs" / "backlog.json").write_text(json.dumps({
            "schema": 2, "phases": [{"id": 1, "title": "P1", "items": [
                {"id": "F-101", "title": "跨仓", "type": "功能", "size": "M", "priority": "Must", "status": "todo",
                 "confirmed": True, "repos": ["api-server", "web-app"], "refs": [], "detail": [], "created_at": "2026-12-01"},
            ]}],
        }, ensure_ascii=False), encoding="utf-8")
        (root / "agile-docs" / "repos.json").write_text(json.dumps({
            "schema": 2, "repos": [{"id": "api-server", "path": "", "branch": "HEAD"}, {"id": "web-app", "path": "", "branch": "HEAD"}],
        }, ensure_ascii=False), encoding="utf-8")
        rc_bad, out_bad, _ = run_cli(["sprint-render", "--root", root], {
            "seq": 1, "date": "20261228", "theme": "T",
            "cards": [{"unit": "server", "items": ["F-101"], "goal": "g"}, {"unit": "client", "items": ["F-101"], "goal": "g"}],
        })
        self.assertEqual(rc_bad, 1, out_bad)

        # C6：未预建任何 sprints 目录 -> 默认生成在 <root>/sprints，而不是 agile-docs/sprints
        self.assertFalse((root / "sprints").exists())
        rc_ok, out_ok, _ = run_cli(["sprint-render", "--root", root], {
            "seq": 1, "date": "20261228", "theme": "T",
            "cards": [{"unit": "a", "repo": "api-server", "items": ["F-101"], "goal": "g"},
                      {"unit": "b", "repo": "web-app", "items": ["F-101"], "goal": "g"}],
        })
        self.assertEqual(rc_ok, 0, out_ok)
        mpath = root / "sprints" / "sprint-001-20261228.json"
        self.assertTrue(mpath.is_file(), f"默认应生成到 {mpath}，实际输出：{out_ok}")
        self.assertFalse((root / "agile-docs" / "sprints" / "sprint-001-20261228.json").exists())

        # C5：篡改 prompt / .md 后 check rc=1；重渲换 unit 后旧 prompt 被清理
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        pp_b = root / "sprints" / "handoffs" / "prompts" / "sprint-001-20261228-b.md"
        pp_b.write_text("被改坏的 prompt", encoding="utf-8")
        rc_chk, out_chk, _ = run_cli(["check", root])
        self.assertEqual(rc_chk, 1, out_chk)
        hook_res = hook("hook-post-write", {"cwd": str(root), "tool_input": {"file_path": str(pp_b)}})
        self.assertIn("manifest.blocks", json.dumps(hook_res, ensure_ascii=False))

        rc_re, out_re, _ = run_cli(["sprint-render", "--root", root], {
            "seq": 1, "date": "20261228", "theme": "T", "overwrite": True,
            "cards": [{"unit": "only", "repo": "api-server", "items": ["F-101"], "goal": "g"}],
        })
        self.assertEqual(rc_re, 0, out_re)
        prompts_now = sorted(p.name for p in (root / "sprints" / "handoffs" / "prompts").glob("*.md"))
        self.assertEqual(prompts_now, ["sprint-001-20261228-only.md"])
        rc_chk2, _, _ = run_cli(["check", root])
        self.assertEqual(rc_chk2, 0)

        # manifest_brief 同仓多行合并而非覆盖
        brief = agile_mod.manifest_brief({"assignments": [{"repo": "r1", "items": ["F-025"]}, {"repo": "r1", "items": ["F-026"]}]})
        self.assertEqual(brief["r1"]["items"], ["F-025", "F-026"])

    def test_pre_bash_precision_matrix(self):
        root = self.tmp / "prebash"
        (root / "agile-docs").mkdir(parents=True)
        sprints = root / "sprints"
        (sprints / "archive").mkdir(parents=True)
        mdp = sprints / (STEM + ".md")
        mdp.write_text("# x\n", encoding="utf-8")
        mjs = sprints / (STEM + ".json")
        mjs.write_text("{}\n", encoding="utf-8")
        (root / "agile-docs" / "backlog.json").write_text("{}\n", encoding="utf-8")

        allow = [
            f'cp "{mdp}" /tmp/s17-bak.md',
            f'grep "a -> b" "{mdp}"',
            f'mv "{mdp}" "{sprints}/archive/"',
            f'mv "{mjs}" "{sprints}/archive/"',
            'git restore --staged agile-docs/backlog.json',
            'git checkout main',
            f'py -c "print(open(r\'{root / "agile-docs" / "backlog.json"}\').read())"',
        ]
        for cmd in allow:
            out = hook("hook-pre-bash", {"cwd": str(root), "tool_input": {"command": cmd}})
            self.assertEqual(out, {}, f"不应拦截只读/备份/归档命令：{cmd} -> {out}")

        # 类型注解含 -> 与受保护文件路径常量、但不写它的脚本放行
        script = self.tmp / "pure_sandbox.py"
        script.write_text(
            f'TARGET = r"{mdp}"\n'
            "def convert(x: int) -> int:\n"
            "    return x + 1\n"
            'print("only reference", TARGET)\n',
            encoding="utf-8",
        )
        self.assertEqual(hook("hook-pre-bash", {"cwd": str(root), "tool_input": {"command": f'py -3 "{script}"'}}), {})

        block = [
            'echo "{}" > agile-docs/backlog.json',
            f'git checkout -- "{mdp}"',
            'git restore agile-docs/backlog.json',
            f'py -c "from pathlib import Path; Path(r\'{root / "agile-docs" / "backlog.json"}\').write_text(\'{{}}\')"',
            f'python -c "import json; p = r\'{root / "agile-docs" / "backlog.json"}\'; open(p, \'w\').write(\'{{}}\')"',
        ]
        for cmd in block:
            out = hook("hook-pre-bash", {"cwd": str(root), "tool_input": {"command": cmd}})
            self.assertEqual(out.get("decision"), "block", f"应拦截但未拦截：{cmd}")

    def test_sprint_migrate_legacy_md_preserves_md_and_enables_set_status(self):
        root = self.tmp / "migrate"
        sprints = root / "sprints"
        sprints.mkdir(parents=True)
        docs = root / "agile-docs"
        docs.mkdir(parents=True)
        (docs / "backlog.json").write_text(json.dumps({
            "schema": 2, "phases": [{"id": 1, "title": "P1", "items": [
                {"id": "T-001", "title": "旧任务", "type": "技术", "size": "M", "priority": "Must", "status": "todo",
                 "confirmed": True, "repos": [], "refs": [], "detail": [], "created_at": "2026-12-01"},
            ]}],
        }, ensure_ascii=False), encoding="utf-8")
        md = sprints / "sprint-016-20261220.md"
        md.write_text(
            "# Sprint: 旧轮次\n\n- 状态: 规划完成\n- 周期: 2026-12-20 ~ 2026-12-27\n\n"
            "## 任务清单\n\n- T-001 旧任务 (M)\n\n## 任务卡\n\n"
            "### 任务卡：web-app（涵盖：T-001）\n\n1. **目标**：旧目标原样保留\n",
            encoding="utf-8",
        )
        md_bytes = md.read_bytes()

        rc_ss, out_ss, _ = run_cli(["sprint-set-status", "16", "closed", "--root", root])
        self.assertEqual(rc_ss, 1)
        self.assertIn("sprint-migrate", out_ss)

        rc_mg, out_mg, _ = run_cli(["sprint-migrate", "16", "--root", root])
        self.assertEqual(rc_mg, 0, out_mg)
        self.assertEqual(md.read_bytes(), md_bytes, "迁移不得改写原 .md")
        self.assertTrue((sprints / "sprint-016-20261220.json").is_file())

        rc_chk, out_chk, _ = run_cli(["check", root])
        self.assertEqual(rc_chk, 0, out_chk)

        rc_ss2, out_ss2, _ = run_cli(["sprint-set-status", "16", "closed", "--root", root, "--result", "人工确认"])
        self.assertEqual(rc_ss2, 0, out_ss2)
        self.assertEqual(md.read_bytes(), md_bytes, "迁移后改状态仍不改写原 .md")
        self.assertEqual(json.loads((sprints / "sprint-016-20261220.json").read_text(encoding="utf-8"))["status"], "closed")
        rc_chk2, out_chk2, _ = run_cli(["check", root])
        self.assertEqual(rc_chk2, 0, out_chk2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
