/**
 * agile 套件的 OpenCode V2 插件入口（纯对象导出，无需 npm install @opencode/plugin）。
 *
 * 职责边界：
 * - 校验、状态流转、跨仓承接与受控写入逻辑全部在 scripts/agile.py（Python 内核）；
 * - 本文件只做宿主适配：把 OpenCode V2 的 shell / write / edit 事件翻译成 agile.py
 *   既有 hook 协议（stdin JSON → stdout JSON），再把结果翻译回 OpenCode 动作：
 *     - hook-pre-bash 的 decision:"block"  → throw new Error(reason)（阻断命令并回给模型）
 *     - hook-post-write 的 additionalContext / reason → 追加到 event.result.content
 *     - hook-session 的状态块 + 脚本绝对路径提示 → ctx.session.hook("context") 的 event.system
 * - 4 个 SKILL.md 通过 ctx.skill.transform 注册，模型可用 skill 工具按名加载。
 *
 * 容错原则：适配层自身异常一律 fail-open（不阻塞正常开发）；只有 agile.py 明确返回
 * block 时才抛错拦截。非关键步骤（如技能注册）各自独立 try/catch，互不影响。
 */
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const OPENCODE_DIR = path.dirname(fileURLToPath(import.meta.url));
export const PLUGIN_ROOT = path.dirname(OPENCODE_DIR);
export const AGILE_PY = path.join(PLUGIN_ROOT, "scripts", "agile.py");
export const SKILLS_DIR = path.join(PLUGIN_ROOT, "skills");
export const SKILL_NAMES = ["using-agile", "agile-strategic", "agile-backlog", "agile-sprint"];

const SHELL_TOOLS = new Set(["shell", "bash"]);
const WRITE_TOOLS = new Set(["write", "edit"]);

let cachedPython = null;

/** 查找可用 Python 解释器（用 -c pass 预检跳过 Windows 商店占位 stub）。 */
export function resolvePython() {
  if (cachedPython) return cachedPython;
  const candidates = process.platform === "win32"
    ? [["py", ["-3"]], ["python", []], ["python3", []]]
    : [["python3", []], ["python", []], ["py", ["-3"]]];
  for (const [cmd, baseArgs] of candidates) {
    try {
      const r = spawnSync(cmd, [...baseArgs, "-c", "pass"], {
        stdio: "ignore",
        timeout: 8000,
        windowsHide: true,
      });
      if (!r.error && r.status === 0) {
        const display = baseArgs.length ? `${cmd} ${baseArgs.join(" ")}` : cmd;
        cachedPython = { cmd, baseArgs, display };
        return cachedPython;
      }
    } catch {
      // 尝试下一个候选
    }
  }
  cachedPython = { cmd: process.platform === "win32" ? "py" : "python3", baseArgs: process.platform === "win32" ? ["-3"] : [], display: process.platform === "win32" ? "py -3" : "python3" };
  return cachedPython;
}

/** 调用 agile.py 子命令，stdin 传 JSON、解析 stdout JSON；异常时返回 {}（fail-open）。 */
export function runAgile(subcommand, payload = {}) {
  const py = resolvePython();
  try {
    const r = spawnSync(py.cmd, [...py.baseArgs, AGILE_PY, subcommand], {
      input: JSON.stringify(payload),
      encoding: "utf8",
      timeout: 30000,
      maxBuffer: 16 * 1024 * 1024,
      windowsHide: true,
      env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONDONTWRITEBYTECODE: "1" },
    });
    const text = (r.stdout || "").trim();
    if (!text) return {};
    return JSON.parse(text);
  } catch {
    return {};
  }
}

/** 从会话目录向上查找含 agile-docs/ 的中枢根；找不到则退回会话目录。 */
export function findAgileRoot(startDir) {
  let cur = path.resolve(startDir || process.cwd());
  for (;;) {
    try {
      if (fs.existsSync(path.join(cur, "agile-docs")) && fs.statSync(path.join(cur, "agile-docs")).isDirectory()) {
        return cur;
      }
    } catch {
      // 继续向上
    }
    const parent = path.dirname(cur);
    if (parent === cur) return path.resolve(startDir || process.cwd());
    cur = parent;
  }
}

function extractContextText(res) {
  const parts = [];
  if (typeof res?.hookSpecificOutput?.additionalContext === "string" && res.hookSpecificOutput.additionalContext.trim()) {
    parts.push(res.hookSpecificOutput.additionalContext.trim());
  }
  if (typeof res?.additionalContext === "string" && res.additionalContext.trim()) {
    parts.push(res.additionalContext.trim());
  }
  if (res?.decision === "block" && typeof res.reason === "string" && res.reason.trim()) {
    parts.push(`[agile 校验未通过，请立即修正] ${res.reason.trim()}`);
  }
  return parts.join("\n\n");
}

function appendToolResultText(event, text) {
  const prev = event.result && typeof event.result === "object" ? event.result : {};
  const content = Array.isArray(prev.content) ? [...prev.content] : [];
  content.push({ type: "text", text });
  event.result = { ...prev, content };
}

/** 解析 SKILL.md frontmatter 的 name / description（兼容 `description: |` 块标量与单行）。 */
export function parseSkillFrontmatter(markdown, fallbackName) {
  const lines = markdown.split(/\r?\n/);
  let name = fallbackName;
  let description = fallbackName;
  if (lines[0]?.trim() !== "---") return { name, description };
  const fields = {};
  for (let i = 1; i < lines.length && lines[i].trim() !== "---"; i++) {
    const m = lines[i].match(/^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$/);
    if (!m) continue;
    const [, key, rest] = m;
    if (rest.trim() === "|" || rest.trim() === ">" || rest.trim() === "|-" || rest.trim() === ">-") {
      const buf = [];
      while (i + 1 < lines.length) {
        const next = lines[i + 1];
        if (next.trim() === "---") break;
        if (next.startsWith("  ") || next.startsWith("\t")) {
          buf.push(next.trim());
          i++;
        } else {
          break;
        }
      }
      fields[key] = buf.join(rest.trim().startsWith(">") ? " " : "\n").trim();
    } else {
      fields[key] = rest.trim().replace(/^["']|["']$/g, "");
    }
  }
  if (fields.name) name = fields.name;
  if (fields.description) description = fields.description;
  return { name, description };
}

function listSkillDirs() {
  const dirs = [];
  const seen = new Set();
  const candidates = [...SKILL_NAMES];
  try {
    for (const entry of fs.readdirSync(SKILLS_DIR).sort()) candidates.push(entry);
  } catch {
    // 目录不可读时用固定 4 个名字
  }
  for (const name of candidates) {
    if (seen.has(name)) continue;
    const mdPath = path.join(SKILLS_DIR, name, "SKILL.md");
    try {
      if (fs.statSync(mdPath).isFile()) {
        seen.add(name);
        dirs.push({ fallbackName: name, mdPath });
      }
    } catch {
      // 跳过缺失技能
    }
  }
  return dirs;
}

export const _testing = { cachedPythonReset: () => { cachedPython = null; } };

const plugin = {
  id: "baixuanzhu.agile",
  async setup(ctx) {
    const sessionDir = ctx?.location?.directory || process.cwd();

    // 1. 注册 4 个敏捷技能（独立 try/catch，失败不影响下方安全钩子）
    try {
      await ctx.skill.transform((editor) => {
        for (const item of listSkillDirs()) {
          try {
            const content = fs.readFileSync(item.mdPath, "utf8");
            const meta = parseSkillFrontmatter(content, item.fallbackName);
            if (editor.get(meta.name)) {
              editor.update(meta.name, (s) => {
                s.description = meta.description;
                s.path = item.mdPath;
                s.content = content;
              });
            } else {
              editor.add({
                id: meta.name,
                name: meta.name,
                description: meta.description,
                path: item.mdPath,
                content,
              });
            }
          } catch {
            // 单个技能失败跳过
          }
        }
      });
      await ctx.skill.reload();
    } catch {
      // 技能注册失败不阻塞钩子
    }

    // 2. 工具执行前：Bash / shell 命令直写受保护文件拦截
    await ctx.tool.hook("execute.before", async (event) => {
      let blockReason = "";
      try {
        if (SHELL_TOOLS.has(event.tool)) {
          const command = String(event.input?.command ?? "");
          if (command.trim()) {
            const cwd = findAgileRoot(sessionDir);
            const res = runAgile("hook-pre-bash", { cwd, tool_input: { command } });
            if (res?.decision === "block" && res.reason) {
              const py = resolvePython();
              blockReason = `${res.reason}\n\n[OpenCode 环境调用方式] 受控子命令请执行：${py.display} "${AGILE_PY}" <sprint-render|backlog-patch|sprint-set-status|sprint-migrate> ...（回执 .receipt.json 请直接用 write/edit 工具写入以触发写后校验）。`;
            }
          }
        }
      } catch {
        // fail-open
      }
      if (blockReason) throw new Error(blockReason);
    });

    // 3. 工具执行后：write/edit 写 JSON 或 Sprint 文件后校验，把提醒回给模型
    await ctx.tool.hook("execute.after", async (event) => {
      try {
        if (event.status !== "completed" || !WRITE_TOOLS.has(event.tool)) return;
        const input = event.input || {};
        const raw = input.path || input.filePath || input.file_path || "";
        if (!raw || typeof raw !== "string") return;
        const root = findAgileRoot(sessionDir);
        const absPath = path.isAbsolute(raw) ? raw : path.resolve(root, raw);
        const res = runAgile("hook-post-write", { cwd: root, tool_input: { file_path: absPath } });
        let feedback = extractContextText(res);
        if (feedback) {
          const py = resolvePython();
          feedback += `\n\n[agile 脚本绝对路径] ${py.display} "${AGILE_PY}" <子命令>`;
          appendToolResultText(event, feedback);
        }
      } catch {
        // fail-open
      }
    });

    // 4. 会话上下文注入：敏捷状态块 + 脚本绝对路径（只影响当次模型请求，不写入会话历史）
    await ctx.session.hook("context", async (event) => {
      try {
        if (!Array.isArray(event.system)) return;
        const root = findAgileRoot(sessionDir);
        const sessionID = String(event?.sessionID || event?.session?.id || "");
        const py = resolvePython();
        const parts = [
          `<agile-runtime>\n本环境为 OpenCode，agile 插件脚本路径：${AGILE_PY}\n` +
          `受控命令调用前缀：${py.display} "${AGILE_PY}"（示例：sprint-render --input spec.json --root "${root}"；backlog-patch --input ops.json --root "${root}"）。\n` +
          `可用技能（用 skill 工具加载）：${SKILL_NAMES.join("、")}。命令参数细节先查对应技能文档或运行加 help。\n</agile-runtime>`,
        ];
        if (fs.existsSync(path.join(root, "agile-docs"))) {
          const res = runAgile("hook-session", { cwd: root, session_id: sessionID });
          const ctxText = extractContextText(res);
          if (ctxText) parts.push(ctxText);
        }
        event.system.push({ type: "text", text: parts.join("\n\n") });
      } catch {
        // fail-open
      }
    });
  },
};

export default plugin;
