"""AB 实验 fixture 生成：保证各组的文件完全一致，唯一差异是注入文本。

每步都校验，任何一个目录文件清单或 backlog.json 校验失败就直接报错，不让不一致的 fixture 进入测试。
"""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

# 从自身位置推导（tests/agile/ab/）：stage fixtures 与插件脚本，产物写临时目录（启动时打印）
HERE = pathlib.Path(__file__).resolve()
SRC = HERE.parents[1] / "stage"                                          # tests/agile/stage
AGILE = HERE.parents[3] / "plugins" / "agile" / "scripts" / "agile.py"   # 仓库根/plugins/agile
OUT = pathlib.Path(tempfile.mkdtemp(prefix="agile-ab-"))

GROUPS = {
    "sprint": ["s1a", "s1b"],
    "active": ["s2a", "s2b"],
}

# 第二轮复验用同名加后缀，便于逐轮对照
if len(sys.argv) > 1 and sys.argv[1] == "r2":
    GROUPS = {k: [n + "2" for n in v] for k, v in GROUPS.items()}

# 第三轮：只验修完文案后的 active 场景
if len(sys.argv) > 1 and sys.argv[1] == "r3":
    GROUPS = {"active": ["s2b3", "s2b4"]}


def build(stage: str, name: str) -> None:
    dst = OUT / name
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    shutil.copytree(SRC / stage / "agile-docs", dst / "agile-docs")
    if (SRC / stage / "sprints").is_dir():
        shutil.copytree(SRC / stage / "sprints", dst / "sprints")

    # 第一阶段全部确认：否则 sprint 场景无一条可取，规模/范围问题被遮蔽
    p = dst / "agile-docs" / "backlog.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    for item in data["phases"][0]["items"]:
        item["confirmed"] = True
        if item.get("priority") == "Could":
            item["priority"] = "Should"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # v7 已移除 PRODUCT-BACKLOG.md render，改用 stats 确认 backlog.json 可正常读取统计
    r = subprocess.run(
        [sys.executable, "-B", str(AGILE), "stats", str(dst)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise SystemExit(f"stats 失败 {name}: {r.stdout}\n{r.stderr}")


def backlog_digest(name: str) -> str:
    root = OUT / name
    data = json.loads((root / "agile-docs" / "backlog.json").read_text(encoding="utf-8"))
    if data.get("schema") != 2:
        raise SystemExit(f"{name}: backlog.json schema 不是 2（当前 {data.get('schema')!r}）")
    for phase in data.get("phases") or []:
        for item in phase.get("items") or []:
            if "points" in item or "repo" in item:
                raise SystemExit(f"{name}: {item.get('id')} 仍含已废弃字段 points/repo")
            if item.get("size") not in ("S", "M", "L"):
                raise SystemExit(f"{name}: {item.get('id')} size 非法：{item.get('size')!r}")
            if "refs" in item and not isinstance(item["refs"], list):
                raise SystemExit(f"{name}: {item.get('id')} refs 必须是数组")
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]


def manifest(name: str) -> list[str]:
    root = OUT / name
    return sorted(
        str(p.relative_to(root)).replace("\\", "/")
        for p in root.rglob("*") if p.is_file()
    )


def main() -> None:
    print(f"fixture 输出目录：{OUT}")
    digests: dict[str, str] = {}
    for stage, names in GROUPS.items():
        for n in names:
            build(stage, n)
            digests[n] = backlog_digest(n)

    # 只在同一场景内比较：两个场景本来就该有不同的初始文件与 backlog 内容
    for stage, names in GROUPS.items():
        ref = manifest(names[0])
        ref_digest = digests[names[0]]
        for n in names[1:]:
            other = manifest(n)
            if other != ref:
                raise SystemExit(
                    f"[{stage}] 文件清单不一致 {n}:\n  多 {set(other)-set(ref)}\n  少 {set(ref)-set(other)}"
                )
            if digests[n] != ref_digest:
                raise SystemExit(f"[{stage}] backlog.json 摘要不一致：{names[0]}={ref_digest} vs {n}={digests[n]}")
        print(f"[{stage}] {len(names)} 组一致，{len(ref)} 个文件，backlog={ref_digest}")
        for f in ref:
            print("   ", f)


if __name__ == "__main__":
    main()
