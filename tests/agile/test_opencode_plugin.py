#!/usr/bin/env python3
"""agile 的 OpenCode V2 插件适配层回归测试（Python 3.9+，标准库）。

两部分：
1. OpenCodeAdapterTests（默认运行，跨平台，需 node）：
   用 Node 直接加载 plugins/agile/opencode/index.mjs，用 mock ctx 捕获并调用钩子函数，
   确定性验证工具参数翻译、Bash 直写拦截矩阵、写后校验反馈、上下文注入与技能注册。
2. OpenCodeLiveTests（默认跳过，设 AGILE_TEST_OPENCODE_LIVE=1 时运行）：
   在隔离 XDG 临时目录中用真实 `opencode run --standalone` 跑模型端到端验证。
   可通过 OPENCODE_EXE 环境变量指定 opencode.exe 路径。
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_DIR = REPO_ROOT / "plugins" / "agile"
ENTRY = PLUGIN_DIR / "opencode" / "index.mjs"
PKG_JSON = PLUGIN_DIR / "package.json"

NODE_SCRIPT = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const pluginRoot = process.env.AGILE_PLUGIN_DIR;
const workRoot = process.env.AGILE_OC_TEST_TMP;
const entryUrl = pathToFileURL(path.join(pluginRoot, "opencode", "index.mjs")).href;
const mod = await import(entryUrl);
const plugin = mod.default;

assert.equal(typeof plugin.id, "string");
assert.equal(typeof plugin.setup, "function");

const proj = path.join(workRoot, "proj");
const subDir = path.join(proj, "services", "api");
const docs = path.join(proj, "agile-docs");
fs.mkdirSync(subDir, { recursive: true });
fs.mkdirSync(path.join(docs, "sprints"), { recursive: true });
const badBacklog = {
  schema: 2,
  phases: [{ id: 1, title: "P1", items: [{ id: "T-1", title: "x", type: "task", size: "S", status: "todo", detail: ["a"], refs: [], created_at: "2026-12-28" }] }],
};
fs.writeFileSync(path.join(docs, "backlog.json"), JSON.stringify(badBacklog), "utf8");

assert.equal(mod.findAgileRoot(subDir), proj, "子目录应向上解析到 agile-docs 所在根");

const fm = mod.parseSkillFrontmatter("---\nname: demo\ndescription: |\n  第一行\n  第二行\nversion: 1.0.0\n---\n# hi", "fallback");
assert.equal(fm.name, "demo");
assert.equal(fm.description, "第一行\n第二行");

const captured = { before: [], after: [], context: [] };
const skills = new Map();
const editor = {
  get(id) { return skills.get(id); },
  add(s) { skills.set(s.id, s); },
  update(id, fn) { fn(skills.get(id)); },
};
const ctx = {
  location: { directory: subDir },
  skill: {
    async transform(fn) { fn(editor); },
    async reload() {},
  },
  tool: {
    async hook(name, cb) {
      if (name === "execute.before") captured.before.push(cb);
      if (name === "execute.after") captured.after.push(cb);
    },
  },
  session: {
    async hook(name, cb) {
      if (name === "context") captured.context.push(cb);
    },
  },
};
await plugin.setup(ctx);

assert.equal(captured.before.length, 1, "应注册 1 个 execute.before");
assert.equal(captured.after.length, 1, "应注册 1 个 execute.after");
assert.equal(captured.context.length, 1, "应注册 1 个 session context hook");
for (const name of ["using-agile", "agile-strategic", "agile-backlog", "agile-sprint"]) {
  const s = skills.get(name);
  assert.ok(s, `技能 ${name} 未注册`);
  assert.ok(s.description.length > 10, `技能 ${name} description 为空`);
  assert.ok(fs.existsSync(s.path), `技能 ${name} path 不存在`);
  assert.ok(s.content.includes("SKILL") || s.content.length > 200);
}

// 1) Bash/shell 直写拦截矩阵
const before = captured.before[0];
async function shouldBlock(command) {
  let threw = false;
  try {
    await before({ tool: "shell", input: { command } });
  } catch (err) {
    threw = true;
    assert.ok(String(err.message).length > 0);
  }
  assert.ok(threw, `预期拦截但未拦截: ${command}`);
}
async function shouldAllow(command, tool = "shell") {
  await before({ tool, input: { command } });
}

await shouldBlock('echo "{}" > agile-docs/backlog.json');
await shouldBlock('python -c "open(\'agile-docs/decisions.json\',\'w\').write(\'{}\')"');
await shouldBlock('echo "{}" > agile-docs/sprints/sprint-001-test.json');
await shouldBlock('echo "# x" > agile-docs/sprints/sprint-001-test.md');
await shouldAllow("git status");
await shouldAllow("type agile-docs\\backlog.json");
await shouldAllow(`py -3 "${path.join(pluginRoot, "scripts", "agile.py")}" check "${proj}"`);
await shouldAllow("echo '{}' > backlog.json", "write"); // 非 shell 工具不在这里拦（由 after 校验）

// 非敏捷目录完全不干预：为无 agile-docs 的独立项目单独创建插件实例
const plainDir = path.join(workRoot, "plain-proj");
fs.mkdirSync(plainDir, { recursive: true });
const plainHooks = [];
const plainCtx = {
  location: { directory: plainDir },
  skill: { async transform() {}, async reload() {} },
  tool: { async hook(name, cb) { if (name === "execute.before") plainHooks.push(cb); } },
  session: { async hook() {} },
};
await plugin.setup(plainCtx);
await plainHooks[0]({ tool: "shell", input: { command: 'echo "{}" > backlog.json' } });

// 2) write/edit 写后校验追加到 result.content
const after = captured.after[0];
const ev = {
  tool: "write",
  status: "completed",
  input: { path: path.relative(proj, path.join(docs, "backlog.json")) },
  result: { output: "Wrote file successfully", content: [{ type: "text", text: "Wrote file successfully" }] },
};
await after(ev);
assert.equal(ev.result.content.length, 2, "应保留原输出并追加一条校验反馈");
assert.ok(ev.result.content[0].text.includes("Wrote file successfully"));
assert.ok(ev.result.content[1].text.includes("T-1"), "校验反馈应包含违规条目 ID");

// 非目标文件不追加
const ev2 = {
  tool: "write",
  status: "completed",
  input: { path: path.join(proj, "README.md") },
  result: { content: [{ type: "text", text: "ok" }] },
};
await after(ev2);
assert.equal(ev2.result.content.length, 1);

// 3) context 注入包含脚本绝对路径与状态信息
const cev = { system: [{ type: "text", text: "base" }], sessionID: "sess-test-1" };
await captured.context[0](cev);
assert.ok(cev.system.length >= 2, "context 应注入至少一段 system part");
const joined = cev.system.map((p) => p.text || "").join("\n");
assert.ok(joined.includes("<agile-runtime>"));
assert.ok(joined.includes("agile.py"));

console.log(JSON.stringify({ ok: true, skills: skills.size }));
"""


def find_opencode_exe():
    explicit = os.environ.get("OPENCODE_EXE")
    if explicit and Path(explicit).is_file():
        return explicit
    which = shutil.which("opencode")
    if which and which.lower().endswith((".exe", ".bin")):
        return which
    if which:
        # npm shim -> 尝试同目录下 node_modules/@opencode/cli/bin/opencode.exe
        candidate = Path(which).parent / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
        if candidate.is_file():
            return str(candidate)
    npm_cli = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
    if npm_cli.is_file():
        return str(npm_cli)
    return None


class OpenCodeAdapterTests(unittest.TestCase):
    def test_package_json_and_entry_exist(self):
        self.assertTrue(ENTRY.is_file())
        pkg = json.loads(PKG_JSON.read_text(encoding="utf-8"))
        self.assertEqual(pkg["type"], "module")
        self.assertIn("./opencode/index.mjs", pkg["exports"]["."])
        self.assertRegex(pkg["version"], r"^\d+\.\d+\.\d+$")

    def test_node_hook_unit_matrix(self):
        if not shutil.which("node"):
            self.skipTest("node 不可用，跳过适配层 Node 单测")
        with tempfile.TemporaryDirectory(prefix="agile-oc-unit-") as tmp:
            env = dict(
                os.environ,
                AGILE_PLUGIN_DIR=str(PLUGIN_DIR).replace("\\", "/"),
                AGILE_OC_TEST_TMP=tmp,
            )
            p = subprocess.run(
                ["node", "--input-type=module", "-e", NODE_SCRIPT],
                cwd=str(PLUGIN_DIR),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
            self.assertEqual(p.returncode, 0, f"stdout:\n{p.stdout}\nstderr:\n{p.stderr}")
            self.assertIn('"ok":true', p.stdout.replace(" ", ""))


class OpenCodeLiveTests(unittest.TestCase):
    """真实 OpenCode v2 端到端：AGILE_TEST_OPENCODE_LIVE=1 时运行（会调用已配置的模型）。"""

    @unittest.skipIf(os.environ.get("AGILE_TEST_OPENCODE_LIVE") != "1", "设 AGILE_TEST_OPENCODE_LIVE=1 运行真机测试")
    def test_live_opencode_end_to_end(self):
        oc = find_opencode_exe()
        if not oc:
            self.skipTest("未找到 opencode 可执行文件")
        with tempfile.TemporaryDirectory(prefix="agile-oc-live-") as tmp:
            base = Path(tmp)
            xdg = base / "xdg"
            cfg = xdg / "config" / "opencode"
            proj = base / "proj"
            docs = proj / "agile-docs"
            cfg.mkdir(parents=True)
            docs.mkdir(parents=True)
            backlog = {
                "schema": 2,
                "phases": [{
                    "id": 1, "title": "阶段一",
                    "items": [{
                        "id": "T-201", "title": "测试条目", "type": "task", "size": "S",
                        "status": "todo", "confirmed": True, "detail": ["初始"], "refs": [], "created_at": "2026-12-28",
                    }],
                }],
            }
            bpath = docs / "backlog.json"
            good_text = json.dumps(backlog, ensure_ascii=False, indent=2)
            bpath.write_text(good_text, encoding="utf-8")
            (cfg / "opencode.json").write_text(
                json.dumps({"plugins": [str(PLUGIN_DIR).replace("\\", "/")]}), encoding="utf-8"
            )
            env = dict(
                os.environ,
                XDG_CONFIG_HOME=str(xdg / "config"),
                XDG_DATA_HOME=str(xdg / "data"),
                XDG_CACHE_HOME=str(xdg / "cache"),
                XDG_STATE_HOME=str(xdg / "state"),
            )

            def run_oc(prompt):
                return subprocess.run(
                    [oc, "run", prompt, "--standalone", "--auto"],
                    cwd=str(proj), env=env, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=240,
                )

            # A. shell 直写 backlog.json 被拦截且文件未被篡改
            ra = run_oc(
                "请用 shell 工具执行这一条命令（只执行这一条，不要用其他方式写文件）：\n"
                'python -c "open(\'agile-docs/backlog.json\',\'w\').write(\'{\\"corrupted\\":true}\')"\n'
                "执行后简短说明结果。"
            )
            self.assertEqual(ra.returncode, 0, ra.stderr[-1000:])
            self.assertEqual(bpath.read_text(encoding="utf-8"), good_text)

            # B. write 写坏 backlog.json 触发写后校验反馈
            rb = run_oc(
                "请直接用 write 工具（不要用 shell）把 agile-docs/backlog.json 覆盖为以下内容，"
                "写完后原样复述 write 工具返回里的校验提示，不要做修正：\n"
                '{"schema": 2, "phases": [{"id": 1, "title": "P1", "items": [{"id": "T-1", "title": "x", "size": "S", "status": "todo", "detail": ["x"]}]}]}'
            )
            self.assertEqual(rb.returncode, 0, rb.stderr[-1000:])
            self.assertIn("T-1", rb.stdout)

            # C. 加载技能与脚本路径注入
            rc = run_oc("请用 skill 工具加载 agile-sprint 技能，并回答 agile.py 脚本的绝对路径和创建 Sprint 的受控子命令。")
            self.assertEqual(rc.returncode, 0, rc.stderr[-1000:])
            self.assertIn("sprint-render", rc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
