"""Run a reproducible BF1 weapon review. Writes only explicit work files, never game files."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

from audit_fbmod import require
from weapon_checks import evaluate, FAILURES, plugin_info
from weapon_plan import LEVELS, LEVEL_NAMES, FEATURES, SPECIAL, plan

PROJECT = "project.json"
SHEET = "checks.csv"
STATE = "evidence.json"
COLUMNS = ["ID", "阶段", "对象", "合格条件", "可否不适用", "结论", "证据路径", "说明"]
PLANNING = {"scope", "baseline", "matrix", "base", "replacement"}
ALLOWED = {"version", "title", "muzzle", "lods", "world_textures", "firing", "closed_bolt",
           "unlock_count", "unlock_ammo", "map_count", "map_names", "actions", "reload"}


def supported_builds(keys):
    """Public plugin builds that can parse these registration fields."""
    if any(k.startswith("ammo.") for k in keys):
        return {"0.3-lab3 public"}
    if "exempt" in keys:
        return {"0.2beta public", "0.3-lab3 public"}
    return {"0.2 public", "0.2beta public", "0.3-lab3 public"}


def dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n"


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def valid(s):
    return isinstance(s, str) and bool(s.strip()) and not re.search(r"[\x00-\x1f]", s)


def strings(xs):
    return (isinstance(xs, list) and all(valid(x) for x in xs)
            and len({x.strip().casefold() for x in xs}) == len(xs))


def json_file(p):
    def unique(kv):
        require(len(dict(kv)) == len(kv), f"JSON 重复键 {p}")
        return dict(kv)
    require(p.is_file() and p.stat().st_size <= 16 << 20, f"文件缺失或超过 16 MiB，{p}")
    return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=lambda value: int(value))


def safe_cell(s):
    return "'"+s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def local(root, name):
    return (root / name).resolve()


def validate(project):
    require(isinstance(project, dict) and set(project)-{"plugin"} == {
        "schema", "name", "version", "route", "features", "variants", "archive"},
        "project.json 字段不匹配，请对照 init 生成的模板")
    p = project
    if p.get("plugin") is not None:
        require(valid(p["plugin"]) and Path(p["plugin"]).suffix.lower() == ".dll", "plugin 必须为 DLL 路径")
    require(type(p["schema"]) is int and p["schema"] == 1 and valid(p["name"]) and valid(p["version"]),
            "项目名称或版本无效")
    require(p["route"] in ("base", "replace"), "route 必须为 base 或 replace")
    flags = p["features"]
    require(strings(flags) and set(flags) <= FEATURES.keys(), "未知或重复的 features")
    require(p["route"] == "base" or "public_base" not in flags, "替换槽位请单独指定需要验证的前置")
    require(p["archive"] is None or (valid(p["archive"]) and Path(p["archive"]).suffix.lower() == ".zip"),
            "archive 应为 ZIP 路径或 null")
    vs = p["variants"]
    require(isinstance(vs, list) and 0 < len(vs) <= 64, "至少需要一个变体，最多 64 个")
    require("fast" not in flags or len(vs) >= 2, "fast 对照需要两版，单独制作快手可仅指定名称")
    for v in vs:
        require(isinstance(v, dict) and set(v) == {"name", "file", "expected", "sights", "features"},
                "每版需要 name, file, expected, sights, features")
        require(valid(v["name"]) and valid(v["file"]) and Path(v["file"]).suffix.lower() == ".fbmod",
                "变体缺少名称或 .fbmod 路径")
        require(strings(v["sights"]) and 0 < len(v["sights"]) <= 128, "逐个列出瞄准方式，至少写默认或固定瞄具")
        require(strings(v["features"]) and set(v["features"]) <= SPECIAL.keys(), "变体 features 只接受分支功能")
        e = v["expected"]
        require(isinstance(e, dict) and set(e) <= ALLOWED, "expected 有未识别字段")
        require(p["route"] == "base" or set(e) <= {"title", "version"}, "replace 仅自动比对 title 和 version")
        for name, value in e.items():
            if name in ("title", "version"):
                require(valid(value), f"{name} 不能为空")
            elif name in ("lods", "map_count", "unlock_count"):
                require(type(value) is int and value > 0, f"{name} 需要正整数")
            elif name in ("firing", "closed_bolt", "unlock_ammo"):
                require(isinstance(value, list) and value and all(type(x) is int and x >= 0 for x in value),
                        f"{name} 用非负整数数组")
                require(name != "closed_bolt" or set(value) <= {0, 1}, "closed_bolt 仅允许 0 和 1")
            elif name == "muzzle":
                require(value in ("left", "right"), "muzzle 需为 left 或 right")
            elif name == "map_names":
                require(strings(value) and value and all(
                    x == x.strip() and "/" in x and "\\" not in x and x.lower().endswith("_win32_antstate")
                    for x in value), "map_names 需要不重复的 ANT 资源全名，使用正斜杠")
                require(e.get("map_count", len(value)) == len(value), "map_count 与 map_names 数量不符")
            elif name == "actions":
                require(strings(value) and value, "actions 应为非空且无重复的实际控制器名列表")
            elif name == "reload":
                require(value in ("auto", "magazine5", "manual"), "reload 取 auto / magazine5 / manual")
            elif name == "world_textures":
                require(isinstance(value, bool), "world_textures 需为 true 或 false")
        if "firing" in e and "closed_bolt" in e:
            require(len(e["firing"]) == len(e["closed_bolt"]), "每个射击分支都要记录闭锁标记")
    require(strings([v["name"] for v in vs]) and strings([Path(v["file"]).name for v in vs]),
            "每个变体和包文件名应唯一")
    return p


def create(args):
    root = args.dir.resolve()
    variants = args.variant or ([Path(x).stem for x in args.package] if args.package else ["标准"])
    require(not args.package or len(args.package) == len(variants), "--variant 与 --package 需按顺序一一对应")
    p = dict(schema=1, name=args.name, version=args.version, route=args.route, features=args.feature,
             variants=[], archive=str(args.zip.resolve()) if args.zip else None)
    for i, name in enumerate(variants):
        safe = re.sub(r'[^A-Za-z0-9_.\u3400-\u9fff-]', "_", f"{args.name}-{name}-{args.version}")
        path = str(args.package[i].resolve()) if args.package else safe+".fbmod"
        p["variants"].append(dict(name=name, file=path, expected={}, features=[],
                                  sights=args.sight or ["默认瞄准"]))
    if args.plugin:
        p["plugin"] = str(args.plugin.resolve())
    validate(p)
    require(not root.exists() or (root.is_dir() and not any(root.iterdir())), "请使用新的或空的任务目录")
    root.mkdir(parents=True, exist_ok=True)
    with (root/PROJECT).open("x", encoding="utf-8") as f:
        f.write(dump(p))
    form(root, p)
    print(f"已建立 {root}。在 {PROJECT} 核实逐版预期值，完成后用 check 查看缺口。")


def row(g):
    return [g.key, LEVEL_NAMES[g.level], safe_cell(g.subject), safe_cell(g.text), "是" if g.optional else "否"]


def form(root, p, filename=SHEET):
    require(Path(filename).name == filename and filename.lower().endswith(".csv") and ":" not in filename,
            "表格名称仅允许任务目录中的 CSV 文件名")
    with (root/filename).open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for g in plan(p):
            w.writerow(row(g)+["", "", ""])
    print(f"{len(plan(p))} 项，{root/filename}")


def load_state(root):
    path = root/STATE
    if not path.exists():
        return {}
    obj = json_file(path)
    require(isinstance(obj, dict) and all(isinstance(v, dict) for v in obj.values()), "证据索引格式不对")
    return obj


class Review:
    def __init__(self, root):
        self.root = root
        self.p = validate(json_file(root/PROJECT))
        self.gates = plan(self.p)
        self.index = {g.key: g for g in self.gates}
        self.records = load_state(root)
        self.parts = [(local(root, v["file"]), dict({"version": self.p["version"]}, **v["expected"]))
                      for v in self.p["variants"]]
        self.archive = local(root, self.p["archive"]) if self.p["archive"] else None
        self.plugin = local(root, self.p["plugin"]) if self.p.get("plugin") else None
        self.inputs = [p for p, _ in self.parts] + ([self.archive] if self.archive else [])
        require(len(self.inputs) == len(set(self.inputs)), "包路径不得重复或指向同一文件")
        self.hashes = {}

    def sha(self, path):
        if path not in self.hashes:
            self.hashes[path] = digest(path) if path.is_file() else None
        return self.hashes[path]

    def binding(self, gate):
        hashes = []
        if self.plugin and gate.key in ("base", "baseline"):
            hashes.append(self.sha(self.plugin))
        if gate.key not in PLANNING:
            hashes = [self.sha(path) for path, _ in self.parts]
            if self.plugin:
                hashes.append(self.sha(self.plugin))
            if self.archive and gate.key == "release":
                hashes.append(self.sha(self.archive))
        if not all(hashes):
            return None
        content = json.dumps([self.p, row(gate), hashes], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def evidence(self, g, verdict, filename, note):
        allowed = {"通过": "pass", "pass": "pass", "na": "na", "不适用": "na",
                   "partial": "partial", "部分": "partial", "fail": "fail", "未通过": "fail"}
        v = allowed.get(verdict.strip().lower())
        require(v and (v != "na" or g.optional), f"{g.key} 结论不合条件")
        require(valid(note) and note.strip().lower() not in ("pass", "ok", "通过", "无", "待测", "不适用", "na"),
                f"{g.key} 写出实际结果或不适用原因")
        require(valid(filename), f"{g.key} 需要证据文件")
        path = local(self.root, filename)
        require(path not in self.inputs and path not in (self.root/PROJECT, self.root/STATE)
                and path.is_file() and path.stat().st_size > 0 and path.suffix.lower() not in (".fbmod", ".zip"),
                f"{g.key} 需要实际报告、日志、截图、录音等证据文件，{path}")
        binding = self.binding(g)
        require(binding, f"{g.key} 成品或约定的 ZIP 尚未生成，暂不能登记")
        return dict(verdict=v, proof=filename, sha256=self.sha(path), note=note, binding=binding)

    def seal(self, sheet):
        """Keep the last sign-off and its input hashes. Never automatically renew after a rebuild."""
        require(Path(sheet).name == sheet and sheet.lower().endswith(".csv") and ":" not in sheet,
                "请使用任务目录中的 CSV 表名")
        path = self.root/sheet
        require(path.is_file() and path.stat().st_size < 16 << 20, "缺少表格或文件过大")
        filled, seen = {}, set()
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            require(next(reader, None) == COLUMNS, "表头变化，使用 form 生成新表")
            for r in reader:
                if not r:
                    continue
                require(len(r) == len(COLUMNS), "表格列数错误")
                key = r[0]
                require(key in self.index and key not in seen, f"未知或重复的行 {key}")
                seen.add(key)
                gate = self.index[key]
                require(r[:5] == row(gate), f"{key} 与当前任务不匹配，使用 form 生成新表")
                verdict, proof, note = [s.strip() for s in r[5:]]
                if not verdict:
                    continue
                require(local(self.root, proof) != path.resolve(), f"{key} 不能用验收表本身作证据")
                new = self.evidence(gate, verdict, proof, note)
                old = self.records.get(key)
                if old and new == {k: old.get(k) for k in new}:
                    continue
                if old and new["note"] == old.get("note"):
                    raise ValueError(f"{key} 证据或目标已变化。复核后更新说明再登记，避免沿用旧结论")
                filled[key] = dict(new, recorded=datetime.now(timezone.utc).isoformat())
        if filled:
            dest = self.root/STATE
            require(not dest.is_symlink(), "证据索引不可为链接")
            tmp = self.root/(STATE+".tmp")
            with tmp.open("x", encoding="utf-8") as out:
                out.write(dump({**self.records, **filled}))
            tmp.replace(dest)
        print(f"登记 {len(filled)} 项。用 check 查看证据有效性和剩余任务。")

    def check_one(self, g):
        old = self.records.get(g.key)
        item = dict(id=g.key, level=g.level, subject=g.subject, task=g.text, status="待验")
        if not old:
            return item
        try:
            current = self.evidence(g, old["verdict"], old["proof"], old["note"])
            if current == {k: old.get(k) for k in current}:
                status = {"pass": "已登记", "na": "不适用", "partial": "部分", "fail": "未通过"}
                item.update(status=status[current["verdict"]],
                            note=old["note"], proof=old["proof"], sha256=old["sha256"])
                return item
        except FAILURES:
            pass
        return dict(item, status="已失效", note="请复核文件、版本与任务范围")

    def run(self, level):
        result = evaluate(self.parts, route=self.p["route"], archive=self.archive, plugin=self.plugin)
        if ("public_base" in self.p["features"] and result["extensions"]
                and result.get("plugin", {}).get("build") not in supported_builds(result["extensions"])):
            result["errors"].append("请用 --plugin 指定支持这些登记字段的公开版 DLL。ammo 需要 0.3-lab3，exempt 需要 0.2beta 或更新，其他扩展可用 0.2 或更新。")
        # Inputs must be unchanged since the package scan. Receipts use the same digests.
        for (path, _), package in zip(self.parts, result["packages"]):
            if "package" in package and self.sha(path) != package["package"]["sha256"]:
                result["errors"].append(f"{path.name} 在检查中变化，请重跑")
        if self.archive:
            result["archive_sha256"] = self.sha(self.archive)
        report = [self.check_one(g) for g in self.gates]
        required = [line for line in report if LEVELS.index(line["level"]) <= LEVELS.index(level)]
        pending = [r for r in required if r["status"] not in ("已登记", "不适用")]
        result.update(project=self.p["name"], version=self.p["version"], level=level, checks=report,
                      registered=len(required)-len(pending), required=len(required),
                      pending=[r["id"] for r in pending],
                      scope="仅检查包结构、预期值和已登记证据的一致性。脚本不判断视觉、听感和实机结果。")
        result["ready"] = not pending and not result["errors"]
        return result


def esc(v):
    return str(v).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def markdown(r):
    lines = [f"# {esc(r.get('project','BF1'))} 武器包检查", ""]
    if "checks" in r:
        s = "证据已登记齐" if r["ready"] else "仍有错误或待验项"
        lines.extend([f"目标为{LEVEL_NAMES[r['level']]}。{s}，本阶段累计 {r['registered']} / {r['required']} 项。", "", r["scope"], ""])
    lines.extend(["## 成品读回", ""])
    if "plugin" in r:
        lines.extend([f"前置 {r['plugin']['build']}　`{r['plugin']['sha256']}`", ""])
    if r.get("extensions"):
        lines.extend(["检测到扩展动作字段　"+esc(", ".join(r["extensions"])), ""])
    for pack in r["packages"]:
        p = pack.get("package", {})
        w = pack.get("world", {})
        lines.append(f"- {esc(pack['file'])}  {esc(p.get('version', '未读出'))}  `{p.get('sha256','无摘要')}`")
        if w:
            lines.append(f"  - 射击分支 {w.get('firing_capacities')}，闭锁 {w.get('closed_bolt')}，解锁 {w.get('unlock_capacities')}，地图登记 {len(pack['animation']['maps']) if 'animation' in pack else '未读出'}。")
        if "reload" in pack:
            cues = pack["reload"]["cues"]
            for key, desc in [("tactical", "战术"), ("empty", "空仓"), ("3p", "第三人称")]:
                times = "、".join(f"{q['slot']} 槽 {q['tick']:g}" for q in cues if q["branch"] == key and q["scheduled"])
                lines.append(f"  - {desc}触发刻度（每秒 60）　{times or '未排程'}。")
    if r["overlap"]["counts"]:
        lines.extend(["", f"同名资源统计　{dict(r['overlap']['counts'])}。处理器共享项需验证合并后的值。"])
    if "archive" in r:
        lines.append(f"ZIP 中已逐字节核对 {r['archive']['fbmods_verified']} 份武器包。其余文件见 JSON。")
    if "manifest" in r:
        lines.append("清单的顺序、文件名、标题与版本一致。该检查未读取实际 CAS 内容。")
    for field, name in [("errors", "错误"), ("warnings", "需复核")]:
        lines.extend(["", f"## {name}（{len(r[field])}）", ""])
        lines.extend(f"- {esc(x)}" for x in dict.fromkeys(r[field]))
    if "checks" in r:
        lines.extend(["", "## 逐项记录", "", "|阶段|项目|状态|检查内容|结果与证据|",
                      "|---|---|---|---|---|"])
        for x in r["checks"]:
            detail = " ".join([x.get("note", ""), x.get("proof", "")]).strip()
            fields = [LEVEL_NAMES[x["level"]], x["subject"]+" / "+x["id"], x["status"], x["task"], detail]
            lines.append("|"+"|".join(map(esc, fields))+"|")
    lines.extend(["", "实机结论只依据有来源的对局记录。未实测的项目保留待验。", ""])
    return "\n".join(lines)


def present(result, args):
    if args.report:
        out = args.report.resolve()
        out.mkdir(parents=True, exist_ok=False)
        (out/"result.json").write_text(dump(result), encoding="utf-8")
        (out/"report.md").write_text(markdown(result), encoding="utf-8")
    if args.json:
        print(dump(result), end="")
    else:
        print(f"包 {len(result['packages'])}，错误 {len(result['errors'])}，需复核 {len(result['warnings'])}。")
        if "plugin" in result:
            print("前置", result["plugin"]["build"], result["plugin"]["sha256"])
        if result.get("extensions"):
            print("扩展字段", ", ".join(result["extensions"]))
        for obj in result["packages"]:
            info = obj.get("package", {})
            print(obj["file"], info.get("version", ""), info.get("sha256", "未读出"))
        for field, name in [("errors", "错误"), ("warnings", "复核")]:
            for s in dict.fromkeys(result[field]):
                print(name, s)
        if "checks" in result:
            print(f"{LEVEL_NAMES[result['level']]}阶段累计登记 {result['registered']}/{result['required']} 项。")
            if result["pending"]:
                x = next(x for x in result["checks"] if x["id"] == result["pending"][0])
                print("首项缺口", x["id"], x["subject"], x["task"])
            print(result["scope"])
        else:
            print("只读结构检查，合并、部署和实机仍需各自验证。")
        if args.report:
            print("报告", args.report.resolve()/"report.md")
    return int(bool(result["errors"] or result.get("pending") or (args.strict and result["warnings"])))


def parser():
    cli = argparse.ArgumentParser(description="BF1 武器成品检查与分阶段验收，Python 3.11+")
    commands = cli.add_subparsers(dest="cmd", required=True)
    init = commands.add_parser("init", help="新建任务目录、目标与逐项验收表")
    direct = commands.add_parser("inspect", help="直接读回 .fbmod，不要求先建任务")
    form_cmd = commands.add_parser("form", help="编辑目标后生成另一份空白表，保留旧表")
    seal = commands.add_parser("seal", help="登记表中已填写的实际证据")
    check = commands.add_parser("check", help="读回成品和证据，定位下一项")
    plugin = commands.add_parser("plugin", help="只读核对前置哈希，识别 0.3-lab3、0.2beta、0.2、0.1beta 和旧测试构建")
    plugin.add_argument("files", nargs="+", type=Path)
    for sub in (init, check, seal, form_cmd):
        sub.add_argument("dir", type=Path, help="独立的任务目录")
    for sub in (init, direct):
        sub.add_argument("--plugin", type=Path, help="前置 DLL 路径，只读散列和比对已知版本")
        sub.add_argument("--route", choices=["base", "replace"], default="base")
        sub.add_argument("--zip", type=Path, help="交付 ZIP 的路径")
    for sub in (direct, check):
        sub.add_argument("--json", action="store_true", help="标准输出完整 JSON")
        sub.add_argument("--report", type=Path, help="在指定的新目录写 report.md 和 result.json")
        sub.add_argument("--strict", action="store_true", help="任何警告也返回 1")
    init.add_argument("--name", required=True)
    init.add_argument("--version", required=True)
    init.add_argument("--package", type=Path, action="append", default=[], help="按交付顺序重复指定，可为尚未生成的路径")
    init.add_argument("--variant", action="append", default=[], help="按顺序重复指定变体名")
    init.add_argument("--sight", action="append", default=[], help="按顺序列出瞄具，包括机瞄")
    init.add_argument("--feature", action="append", choices=sorted(FEATURES), default=[],
                      help="重复指定特殊功能。"+"，".join(f"{k} 为 {v}" for k,v in FEATURES.items()))
    direct.add_argument("--manifest", type=Path, help="完整的 Patch/mods.json，包须覆盖全部条目且同序")
    direct.add_argument("files", type=Path, nargs="+")
    check.add_argument("--level", choices=LEVELS, default="merge", help="files、merge、install、game 逐级累加")
    seal.add_argument("--sheet", default=SHEET)
    form_cmd.add_argument("--sheet", required=True)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.cmd == "init":
            create(args)
        elif args.cmd == "plugin":
            print(dump([plugin_info(p) for p in args.files]), end="")
        elif args.cmd == "inspect":
            result = evaluate([(p, {}) for p in args.files], args.route, args.zip, args.manifest, args.plugin)
            return present(result, args)
        else:
            review = Review(args.dir.resolve())
            if args.cmd == "form":
                form(review.root, review.p, args.sheet)
            elif args.cmd == "seal":
                review.seal(args.sheet)
            else:
                return present(review.run(args.level), args)
    except FAILURES + (csv.Error, AttributeError) as error:
        print(f"输入或工作文件错误　{error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())

