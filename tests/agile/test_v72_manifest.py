#!/usr/bin/env python3
"""agile 7.2.0 回归：Sprint JSON manifest 真源（不解析 Markdown 校验）与状态枚举统一英文规范值。

运行：python -B tests/agile/test_v72_manifest.py（仅标准库，Python 3.9+，跨平台临时目录沙盒）。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "agile"
AGILE_PY = PLUGIN / "scripts" / "agile.py"


def load_module():
    spec = importlib.util.spec_from_file_location("agile_v72_under_test", AGILE_PY)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class AgileV72ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agile = load_module()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="agile-v72-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_py(self, args, stdin_obj=None):
        raw = json.dumps(stdin_obj, ensure_ascii=False).encode("utf-8") if stdin_obj is not None else b""
        p = subprocess.run([sys.executable, str(AGILE_PY)] + args, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def run_json_cli(self, sub, payload=None, extra=None):
        rc, out = self.run_py([sub] + (extra or []), stdin_obj=payload)
        return rc, json.loads(out) if out.strip() else None, out

    def item(self, ident, title, size="M", repos=None, status="待开发"):
        return {
            "id": ident, "title": title, "type": "功能", "priority": "Must", "status": status, "size": size,
            "confirmed": True, "repos": repos or ["api-server"], "refs": [], "detail": ["业务摘要"], "created_at": "2026-12-01",
        }

    def seed_rendered_sprint(self, name="proj"):
        """三仓 Sprint：F-101 三仓共同承接，T-201 仅 api-server；用 sprint-render 生成 manifest + MD。"""
        root = self.tmp / name
        docs = root / "agile-docs"
        docs.mkdir(parents=True)
        items = [
            self.item("F-101", "跨仓结算", "M", ["api-server", "web-app", "mobile-app"]),
            self.item("T-201", "服务端接口", "M", ["api-server"]),
        ]
        (docs / "backlog.json").write_text(
            json.dumps({"schema": 2, "phases": [{"id": 1, "title": "阶段一", "items": items}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (docs / "repos.json").write_text(
            json.dumps(
                {"schema": 2, "repos": [{"id": r, "path": f"../{r}", "branch": "main", "last_sha": ""} for r in ("api-server", "web-app", "mobile-app")]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        spec = {
            "seq": 18,
            "date": "20261228",
            "theme": "v7.2 真源验证",
            "status": "planned",
            "cards": [
                {"unit": "api-server", "items": ["F-101", "T-201"], "goal": "接口与同步", "acceptance": ["200"], "non_goals": ["不做前端"], "contract": []},
                {"unit": "web-app", "items": ["F-101"], "goal": "页面同步", "acceptance": ["可见"], "non_goals": [], "contract": []},
                {"unit": "mobile-app", "items": ["F-101"], "goal": "移动端同步", "acceptance": ["可见"], "non_goals": [], "contract": []},
            ],
        }
        rc, _res, out = self.run_json_cli("sprint-render", spec, ["--root", str(root)])
        self.assertEqual(rc, 0, out)
        # 默认落标准 <root>/sprints（即使 agile-docs/sprints 被预建目录存在与否也不误落 docs 下）
        sprints = root / "sprints"
        return root, sprints, sprints / "sprint-018-20261228.json", sprints / "sprint-018-20261228.md"

    def write_receipt(self, sprints, unit, repo, item_ids, result="completed"):
        rdir = sprints / "receipts" / "018"
        rdir.mkdir(parents=True, exist_ok=True)
        payload = {
            "sprint": "sprint-018-20261228", "repo": repo, "items": item_ids, "result": result,
            "summary": "ok", "changed_files": ["a.py"],
        }
        (rdir / f"{unit}.receipt.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # ── 1. manifest 产出与 prompt 同源 ──────────────────────────────────────
    def test_render_writes_manifest_and_prompts_equal_blocks(self):
        root, sprints, mpath, mdp = self.seed_rendered_sprint()
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "planned")
        self.assertEqual([it["id"] for it in manifest["items"]], ["F-101", "T-201"])
        self.assertEqual(len(manifest["assignments"]), 3)
        self.assertTrue(mdp.exists())
        md_text = mdp.read_text(encoding="utf-8")
        self.assertNotIn("- 状态:", md_text)
        self.assertNotIn("- 执行结果:", md_text)
        for unit, block in manifest["blocks"].items():
            prompt = sprints / "handoffs" / "prompts" / f"sprint-018-20261228-{unit}.md"
            self.assertEqual(prompt.read_text(encoding="utf-8"), block)
        # manifest 存在时重跑默认拒绝覆盖（即使删掉 .md 也不能绕过）
        mdp.unlink()
        rc, _out, _ = self.run_json_cli("sprint-render", {"seq": 18, "date": "20261228", "cards": [{"unit": "x", "items": ["F-101"]}]}, ["--root", str(root)])
        self.assertEqual(rc, 1)

    # ── 2. 篡改 MD/prompt 被 check 明确报出，但绝不驱动状态/清单/阶段判断 ─────
    def test_md_tampering_flagged_by_check_but_never_drives_state(self):
        root, sprints, mpath, mdp = self.seed_rendered_sprint()
        # 把 MD 改得面目全非：状态改已关闭/乱写、清单塞 - B-999、删掉任务清单标题
        mdp.write_text(
            "- 状态: 已关闭\n- 状态：随便写的\n## 别的标题\n- B-099 假条目 (L)\n| 仓库 | 涵盖条目 |\n",
            encoding="utf-8",
        )
        rc, out = self.run_py(["check", str(root)])
        self.assertEqual(rc, 1, out)  # check 明确报告视图与 manifest 不一致（不再是篡改失明）
        self.assertIn("不一致", out)
        # 但状态、任务清单、阶段判断仍严格只读 JSON manifest，假状态/假条目完全不生效
        rows = self.agile.scan_sprints(root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.agile.sprint_status(rows[0][2]), "planned")
        self.assertEqual([i for i, _s in rows[0][3]], ["F-101", "T-201"])
        self.assertEqual(self.agile.detect_stage(root), "active")

        # PostToolUse 对手改 MD 只给视图漂移提醒，不解析它的假状态报错、也不 block
        rc_h, out_h = self.run_py(["hook-post-write"], {"cwd": str(root), "tool_input": {"file_path": str(mdp)}})
        self.assertEqual(rc_h, 0)
        self.assertNotIn('"block"', out_h)
        self.assertIn("manifest", out_h)

        # prompt 被篡改：check 报不一致，PostToolUse 也提醒
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        unit0 = next(iter(manifest["blocks"]))
        pp = sprints / "handoffs" / "prompts" / f"sprint-018-20261228-{unit0}.md"
        pp.write_text("手改 prompt 内容\n", encoding="utf-8")
        rc_p, out_p = self.run_py(["check", str(root)])
        self.assertEqual(rc_p, 1, out_p)
        self.assertIn(unit0, out_p)
        _rchp, out_hp = self.run_py(["hook-post-write"], {"cwd": str(root), "tool_input": {"file_path": str(pp)}})
        self.assertIn("manifest.blocks", out_hp)

        # 极端情况：连 .md 都不存在，check 报缺视图，但状态与阶段照样从 JSON 读出
        mdp.unlink()
        rc, out = self.run_py(["check", str(root)])
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.agile.detect_stage(root), "active")

    # ── 3. close 跨仓覆盖核对只读 manifest.assignments，不读 MD 表格 ─────────
    def test_close_cross_repo_uses_manifest_not_md_table(self):
        root, sprints, mpath, mdp = self.seed_rendered_sprint()
        # 把 MD 简表篡改成「只有 api-server 承接」，真实只有 api-server 回执列了 F-101
        md_text = mdp.read_text(encoding="utf-8")
        lines = [ln for ln in md_text.splitlines() if not ln.startswith("| web-app") and not ln.startswith("| mobile-app")]
        mdp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.write_receipt(sprints, "api-server", "api-server", ["F-101", "T-201"])

        rc, out = self.run_py(["close", "sprint-018-20261228", str(root), "--no-advance-sha"])
        self.assertEqual(rc, 1, out)
        self.assertIn("web-app", out)
        self.assertFalse((sprints / "sprint-018-20261228.done.json").exists())

        # 反向：MD 表格被改得乱七八糟（塞进无关仓），只要 manifest 应承接仓齐了就能过
        mdp.write_text(md_text + "\n| ghost-repo | F-101 | — | `x` |\n", encoding="utf-8")
        self.write_receipt(sprints, "web-app", "web-app", ["F-101"])
        self.write_receipt(sprints, "mobile-app", "mobile-app", ["F-101"])
        rc, out = self.run_py(["close", "sprint-018-20261228", str(root), "--no-advance-sha"])
        self.assertEqual(rc, 0, out)
        done = json.loads((sprints / "sprint-018-20261228.done.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(done["completed"]), ["F-101", "T-201"])

    # ── 4. sprint-set-status 只改 JSON 并重生成视图；坏状态拦截 ─────────────
    def test_sprint_set_status_updates_manifest_and_rerenders_view(self):
        root, _sprints, mpath, mdp = self.seed_rendered_sprint()
        md_before = mdp.read_bytes()
        md_mtime = mdp.stat().st_mtime_ns
        rc, out = self.run_py(["sprint-set-status", "18", "closed", "--root", str(root), "--result", "sprint-018-20261228.done.json"])
        self.assertEqual(rc, 0, out)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "closed")
        self.assertEqual(manifest["execution_result"], "sprint-018-20261228.done.json")
        # 状态只在 JSON 维护：.md 内容与 mtime 完全不变，视图无漂移（PostToolUse 静默）
        self.assertEqual(mdp.read_bytes(), md_before)
        self.assertEqual(mdp.stat().st_mtime_ns, md_mtime)
        _rc_h, out_h = self.run_py(["hook-post-write"], {"cwd": str(root), "tool_input": {"file_path": str(mdp)}})
        self.assertEqual(out_h.strip(), "")
        # detect_stage 在无 backfill 时：无 active Sprint 且 backlog 有 todo → "sprint"
        self.assertEqual(self.agile.detect_stage(root), "sprint")

        # 中文别名兼容输入但落盘仍是英文
        rc, out = self.run_py(["sprint-set-status", "18", "规划完成", "--root", str(root)])
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(mpath.read_text(encoding="utf-8"))["status"], "planned")

        # 非法状态拒绝，manifest 不变
        rc, out = self.run_py(["sprint-set-status", "18", "已完成", "--root", str(root)])
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(mpath.read_text(encoding="utf-8"))["status"], "planned")

        # overwrite 重渲染未显式给 status 时继承当前 closed 状态（防止把已关闭轮次重开）
        self.run_py(["sprint-set-status", "18", "closed", "--root", str(root)])
        rc, _o, raw = self.run_json_cli(
            "sprint-render",
            {"seq": 18, "date": "20261228", "overwrite": True, "cards": [{"unit": "api-server", "items": ["F-101", "T-201"], "goal": "新目标"}]},
            ["--root", str(root)],
        )
        self.assertEqual(rc, 0, raw)
        self.assertEqual(json.loads(mpath.read_text(encoding="utf-8"))["status"], "closed")

    # ── 5. manifest 本身受 PreToolUse 与 PostToolUse 保护 ──────────────────
    def test_manifest_protected_by_hooks_and_legacy_no_fallback(self):
        root, _sprints, mpath, _mdp = self.seed_rendered_sprint()
        # Bash 重定向写 manifest JSON 被 PreToolUse 拦截
        rc, out = self.run_py(["hook-pre-bash"], {"cwd": str(root), "tool_input": {"command": f'echo "{{}}" > "{mpath}"'}})
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out).get("decision"), "block")
        # 官方 sprint-set-status 放行
        rc, out = self.run_py(
            ["hook-pre-bash"],
            {"cwd": str(root), "tool_input": {"command": f'py "{AGILE_PY}" sprint-set-status 18 closed --root "{root}"'}},
        )
        self.assertEqual(out, "")

        # Write 工具直写坏 manifest JSON：PostToolUse block
        mpath.write_text('{"schema": 1, "status": "乱写"}', encoding="utf-8")
        rc, out = self.run_py(["hook-post-write"], {"cwd": str(root), "tool_input": {"file_path": str(mpath)}})
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out).get("decision"), "block")

        # manifest 损坏时绝不退回读可能被篡改的 MD（状态仍保守按未关闭，但任务清单为空、check 报 manifest 错）
        md_path = mpath.with_suffix(".md")
        md_path.write_text("- 状态: 已关闭\n", encoding="utf-8")
        self.assertEqual(self.agile.sprint_status(self.agile.scan_sprints(root)[0][2]), "unknown")
        rc, out = self.run_py(["check", str(root)])
        self.assertEqual(rc, 1)
        self.assertIn("Sprint manifest", out)

    # ── 6. 状态枚举统一：英文规范 + 中文只读兼容 + backlog-patch 写盘全英文 ──
    def test_status_enums_english_canonical_and_chinese_read_compat(self):
        root = self.tmp / "enums"
        docs = root / "agile-docs"
        docs.mkdir(parents=True)
        backlog = {
            "schema": 2,
            "phases": [{"id": 1, "title": "阶段一", "items": [
                self.item("T-001", "待办", status="待开发"),
                self.item("T-002", "阻塞", status="阻塞中"),
                self.item("C-001", "后置", status="已后置"),
                self.item("B-001", "完成", status="已完成"),
            ]}],
        }
        bpath = docs / "backlog.json"
        bpath.write_text(json.dumps(backlog, ensure_ascii=False), encoding="utf-8")
        rc, out = self.run_py(["check", str(root)])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.agile.detect_stage(root), "sprint")  # 兼容识别「待开发」为可规划池

        # 中文输入 patch + 旧条目状态一次性迁移为英文规范值落盘
        rc, res, raw = self.run_json_cli(
            "backlog-patch",
            {"target": "backlog", "patch": [{"id": "T-001", "set": {"status": "已后置"}}]},
            ["--root", str(root)],
        )
        self.assertEqual(rc, 0, raw)
        disk = json.loads(bpath.read_text(encoding="utf-8"))
        statuses = {it["id"]: it["status"] for it in disk["phases"][0]["items"]}
        self.assertEqual(statuses, {"T-001": "deferred", "T-002": "blocked", "C-001": "deferred", "B-001": "completed"})

        # risks / releases 中文旧值读取兼容，规范英文通过校验
        (docs / "risks.json").write_text(
            json.dumps({"schema": 2, "risks": [{"id": "R-001", "title": "r", "status": "活跃", "impact": "i", "created_at": "2026-12-01"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (docs / "releases.json").write_text(
            json.dumps({"schema": 2, "releases": [{"id": "v1.0", "title": "r", "status": "已发布", "released_at": "2026-12-01", "items": ["T-001"], "checks": {"rollback": True, "migration": True, "notice": True}}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        rc, out = self.run_py(["check", str(root)])
        self.assertEqual(rc, 0, out)
        loaded_r = self.agile.load_json(docs / "risks.json")
        loaded_rel = self.agile.load_json(docs / "releases.json")
        self.assertEqual(loaded_r["risks"][0]["status"], "active")
        self.assertEqual(loaded_rel["releases"][0]["status"], "released")

    # ── 7. 归档同步移走 .json 后不再进入活跃扫描 ────────────────────────────
    def test_archive_moves_manifest_out_of_active_set(self):
        root, sprints, mpath, mdp = self.seed_rendered_sprint()
        self.agile_root_archive(sprints, mpath, mdp)
        self.assertEqual(self.agile.scan_sprints(root), [])
        self.assertEqual(list(self.agile.iter_sprint_manifest_files(root)), [])

    def agile_root_archive(self, sprints, mpath, mdp):
        archive = sprints / "archive"
        archive.mkdir(parents=True, exist_ok=True)
        shutil.move(str(mpath), str(archive / mpath.name))
        shutil.move(str(mdp), str(archive / mdp.name))

    # ── 8. 全流程闭环：两轮 Sprint（含跨仓顺延、同步、归档与下一轮再闭环）────
    def test_full_closed_loop_two_sprints_end_to_end(self):
        root = self.tmp / "loop"
        docs = root / "agile-docs"
        docs.mkdir(parents=True, exist_ok=True)
        (root / "sprints").mkdir(parents=True)
        bpath = docs / "backlog.json"
        bpath.write_text(json.dumps({"schema": 2, "phases": [{"id": 1, "title": "阶段一", "items": []}]}, ensure_ascii=False), encoding="utf-8")

        def cli_json(args, stdin_obj=None):
            rc, out = self.run_py(args, stdin_obj)
            self.assertEqual(rc, 0, f"命令 {args} 失败：\n{out}")
            data = json.loads(out)
            self.assertTrue(data.get("ok", True), out)
            return data

        # 1. backlog-patch 建待办：中文状态落盘自动归一为英文 todo
        spec_ops = {
            "target": "backlog",
            "upsert": [
                self.item("F-101", "跨仓结算状态同步", "M", ["api-server", "web-app", "mobile-app"]),
                self.item("T-201", "服务端接口实现", "M", ["api-server"]),
            ],
        }
        cli_json(["backlog-patch", "--root", str(root)], stdin_obj=spec_ops)
        disk_items = json.loads(bpath.read_text(encoding="utf-8"))["phases"][0]["items"]
        self.assertEqual([it["status"] for it in disk_items], ["todo", "todo"])
        self.assertEqual(self.agile.detect_stage(root), "sprint")

        # 2. sprint-render 建第 1 轮
        sprints = root / "sprints"
        spec1 = {
            "seq": 1, "date": "20261228", "theme": "首轮联调", "goal": "打通状态展示",
            "cards": [
                {"unit": "api-server", "items": ["F-101", "T-201"], "goal": "接口", "acceptance": ["ok"], "non_goals": [], "contract": []},
                {"unit": "web-app", "items": ["F-101"], "goal": "Web", "acceptance": ["ok"], "non_goals": [], "contract": []},
                {"unit": "mobile-app", "items": ["F-101"], "goal": "移动端", "acceptance": ["ok"], "non_goals": [], "contract": []},
            ],
        }
        spec1_path = root / "spec1.json"
        spec1_path.write_text(json.dumps(spec1, ensure_ascii=False), encoding="utf-8")
        r1 = cli_json(["sprint-render", "--input", str(spec1_path), "--root", str(root)])
        stem1 = r1["stem"]
        mpath1, mdp1 = sprints / f"{stem1}.json", sprints / f"{stem1}.md"
        md_bytes1, md_mtime1 = mdp1.read_bytes(), mdp1.stat().st_mtime_ns
        self.assertEqual(self.agile.detect_stage(root), "active")

        def write_receipt(seq, unit, repo, ids, result="completed"):
            rdir = sprints / "receipts" / seq
            rdir.mkdir(parents=True, exist_ok=True)
            payload = {
                "sprint": stem1, "repo": repo, "items": ids, "result": result,
                "summary": "交付说明", "changed_files": ["src/module.py"],
            }
            (rdir / f"{unit}.receipt.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        # 3. 漏 mobile 回执被 close 拒绝且无半截产物；补 partial 回执后正常顺延
        write_receipt("001", "api-server", "api-server", ["F-101", "T-201"])
        write_receipt("001", "web-app", "web-app", ["F-101"])
        rc_c, out_c = self.run_py(["close", stem1, str(root), "--no-advance-sha"])
        self.assertEqual(rc_c, 1, out_c)
        self.assertIn("mobile-app", out_c)
        self.assertFalse((sprints / f"{stem1}.done.json").exists())

        write_receipt("001", "mobile-app", "mobile-app", ["F-101"], result="partial")
        rc_c, out_c = self.run_py(["close", stem1, str(root), "--no-advance-sha"])
        self.assertEqual(rc_c, 0, out_c)
        done1_path = sprints / f"{stem1}.done.json"
        done1 = json.loads(done1_path.read_text(encoding="utf-8"))
        self.assertEqual(done1["completed"], ["T-201"])
        self.assertEqual(done1["moved_next"], ["F-101"])
        self.assertEqual(self.agile.detect_stage(root), "backfill")
        self.assertEqual(mdp1.read_bytes(), md_bytes1)

        # 4. sprint-set-status 只改 JSON，不动 .md
        cli_json(["sprint-set-status", "1", "closed", "--root", str(root), "--result", done1_path.name])
        self.assertEqual(json.loads(mpath1.read_text(encoding="utf-8"))["status"], "closed")
        self.assertEqual(mdp1.read_bytes(), md_bytes1)
        self.assertEqual(mdp1.stat().st_mtime_ns, md_mtime1)

        # 5. 同步 backlog + 重命名 processed + 归档（.json 与 .md 一起入 archive）
        patch_sync = {
            "target": "backlog",
            "patch": [
                {"id": "T-201", "set": {"status": "completed", "planned_sprints": [stem1]}},
                {"id": "F-101", "set": {"status": "todo", "planned_sprints": [stem1]}},
            ],
        }
        cli_json(["backlog-patch", "--root", str(root)], stdin_obj=patch_sync)
        proc1 = done1_path.with_name(f"{stem1}.done.processed.json")
        done1_path.rename(proc1)
        archive = sprints / "archive"
        (archive / "receipts").mkdir(parents=True, exist_ok=True)
        for src, dst in (
            (mpath1, archive / mpath1.name), (mdp1, archive / mdp1.name), (proc1, archive / proc1.name),
            (sprints / "receipts" / "001", archive / "receipts" / "001"),
            (sprints / "handoffs", archive / "handoffs"),
        ):
            shutil.move(str(src), str(dst))
        rc_k, out_k = self.run_py(["check", str(root)])
        self.assertEqual(rc_k, 0, out_k)
        self.assertEqual(self.agile.detect_stage(root), "sprint")
        self.assertEqual(self.agile.scan_sprints(root), [])
        self.assertEqual(list(self.agile.iter_sprint_manifest_files(root)), [])

        # 6. 顺延项进入第 2 轮并完成单仓闭环 → 全部完成不再回到 sprint/active/backfill
        spec2 = {
            "seq": 2, "date": "20270105", "theme": "顺延补完",
            "cards": [{"unit": "mobile-app", "items": ["F-101"], "goal": "补齐", "acceptance": ["ok"], "non_goals": [], "contract": []}],
        }
        spec2_path = root / "spec2.json"
        spec2_path.write_text(json.dumps(spec2, ensure_ascii=False), encoding="utf-8")
        r2 = cli_json(["sprint-render", "--input", str(spec2_path), "--root", str(root)])
        stem2 = r2["stem"]
        self.assertEqual(self.agile.detect_stage(root), "active")
        done2_path = sprints / f"{stem2}.done.json"
        done2_path.write_text(json.dumps({"completed": ["F-101"], "moved_next": [], "feedback": []}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.agile.detect_stage(root), "backfill")

        patch_done2 = {"target": "backlog", "patch": [{"id": "F-101", "set": {"status": "completed"}, "append_detail": ["第二轮补齐验收"]}]}
        cli_json(["backlog-patch", "--root", str(root)], stdin_obj=patch_done2)
        cli_json(["sprint-set-status", stem2, "closed", "--root", str(root), "--result", done2_path.name])
        proc2 = done2_path.with_name(f"{stem2}.done.processed.json")
        done2_path.rename(proc2)
        shutil.move(str(sprints / f"{stem2}.json"), str(archive / f"{stem2}.json"))
        shutil.move(str(sprints / f"{stem2}.md"), str(archive / f"{stem2}.md"))
        shutil.move(str(proc2), str(archive / proc2.name))
        for entry in (sprints / "handoffs").rglob("*"):
            if entry.is_file():
                dst = archive / "handoffs" / entry.relative_to(sprints / "handoffs")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(entry), str(dst))

        rc_k2, out_k2 = self.run_py(["check", str(root)])
        self.assertEqual(rc_k2, 0, out_k2)
        self.assertNotIn(self.agile.detect_stage(root), ("sprint", "active", "backfill"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
