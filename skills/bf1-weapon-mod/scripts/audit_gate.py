"""One read-only gate for finished BF1 Weapon Base packages. Every line carries an ID from references/pitfalls.md."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import struct
import sys
import uuid

import audit_engine as engine
import audit_motion
import audit_reload
import weapon_checks as wc
from audio_ebx import decode
from bf1_payload import payload

DOC = Path(__file__).resolve().parents[1]/"references"/"pitfalls.md"
LANGS = 13
KITS = 144
QUIET = -6.0  # A 0.47 peak (-6.6 dBFS) reload was reported as clearly too quiet in game.
MESH = 0x49b156d4
CATALOG = 0x5c4c462d  # The "chunks" bundle: listed here only means loaded on demand.
STREAMED, RESIDENT = 0x40, 0x41  # Per-LOD flags, 20 bytes before the chunk GUID.
SOUND_MB = 20.0  # Point out heavy packs. The whole game shares one cache, 512 MB by default.
WORLD_MB = 2.0  # Reference line for one gun, not an engine limit. Largest stock resident world mesh is about 0.28 MB.
MARK = {"ok": "通过", "bad": "失败", "flaw": "缺陷", "look": "复核", "skip": "未查"}
# Only these stop a delivery: crashes, kicks to the menu, a failed merge, or damage to other content.
# Any other fault is a "flaw": the file can still be handed over as a test build with the flaw listed.
BLOCKING = {"B3", "B4", "B10", "D1", "D4", "F1", "G2", "I2", "I3", "I8", "I9", "J2", "Z1"}
UNREADABLE = re.compile(r"\b(?:unsupported|unrecognized|unknown|unverified|no supported)\b", re.I)
# Existing audit messages mapped to pitfall IDs. First match wins, anything else is Z1.
RULES = [
    ("wcol", "B6"), ("non-private meshes", "B3"), ("sound chunks not listed", "F1"), ("Sound / SoundRemotePlayer", "F6"),
    ("early start", "F9"), ("reload", "F9"), ("inverted", "B2"), ("winding", "B2"), ("triangle coverage", "B2"),
    ("untagged private RID", "I2"), ("duplicates RID", "I2"), ("Shared private RID", "I2"),
    ("mesh variation", "B3"), ("material", "B3"), ("registry", "G2"), ("inventory", "G2"),
    ("Unlock registration", "G2"), ("lineart", "G5"), ("line art", "G5"), ("muzzle", "G5"), ("direction", "G5"),
    ("ANT registrations", "D3"), ("map replacements", "D3"), ("alternate", "D4"), ("Alternate", "D4"),
    ("static primary", "D6"), ("duration", "D5"), ("retiming", "D5"), ("cannot parse extended", "A3"),
    ("Extended registrations", "A3"), ("plugin build", "A3"), ("reused", "I3"), ("shared handler writes", "J2"),
    ("Inconsistent table and animation owners", "J2"), ("No supported firing entries", "F6"),
    ("confirm writer", "J2"), ("index", "B4"), ("mesh", "B4"),
]


def text_id(key):
    """Localization ID hash used by Frosty's text table."""
    value = 0xffffffff
    for char in key.encode("ascii"):
        value = (value*33 + char) & 0xffffffff
    return value


def text_table(blob):
    """Read the localization handler payload: header, count, then hash + UTF-16 text."""
    at = blob.index(b"null\0") + 5
    _, magic, count = struct.unpack_from("<HHI", blob, at)
    wc.require(magic == 0xabcd and count < 65536, "Unknown localization payload")
    at += 8
    out = {}
    for _ in range(count):
        key, = struct.unpack_from("<I", blob, at)
        at += 4
        end = at
        while blob[end:end+2] != b"\0\0":
            wc.require(end+2 <= len(blob), "Unterminated text")
            end += 2
        out[key] = blob[at:end].decode("utf-16-le")
        at = end+2
    wc.require(at == len(blob), "Trailing localization bytes")
    return out


def classify(message):
    for part, code in RULES:
        if part in message:
            return code
    return "Z1"


def grade(scope, code, state, message):
    """Turn a raw 'bad' into blocking, flaw or look. scope is the file name, 整组 or 本机."""
    if state != "bad":
        return state
    if scope == "整组" and UNREADABLE.search(message):
        return "look"  # The checker does not know this layout. That says nothing about the package.
    if scope == "本机" or "Inconsistent table and animation owners" in message:
        return "flaw"
    if scope == "整组" and code == "Z1":
        return "flaw"
    return "bad" if code in BLOCKING else "flaw"


def names_check(path, summary):
    """Package name, header version and header title must describe the same build."""
    version, title = summary["version"], summary["title"]
    problems = []
    if version not in path.name:
        problems.append(f"文件名没有版本 {version}")
    shown = re.search(r"\d+\.\d+\.\d+", title)
    if shown and shown.group() != version:
        problems.append(f"标题写 {shown.group()}，版本是 {version}")
    if not title.isascii():
        problems.append("标题含非英文字符，Frosty 会显示成乱码")
    return problems


def menu_check(blob, kit_item=False):
    """Return (private text keys, rows whose edit button is disabled, row count)."""
    keys, closed, rows = set(), 0, 0
    for line in blob.decode("utf-8-sig").splitlines():
        if not line.startswith("item="):
            continue
        body = line[5:].split(";")[0].split(",")
        raw = bytes.fromhex(body[4])
        pattern = r"(?:^|,)\d+:(ID_P_(?:INAME|IDESC)_\w+)" if kit_item else r"(?:^|,)\d+:(ID_SP4_\w+)"
        keys.update(re.findall(pattern, line[5:].split(";")[0]))
        if kit_item:
            wc.require(len(raw) == int(body[3]), "Invalid kit item length")
            rows += 1
        elif len(raw) == 144:  # UIWeaponDescription. Offset 127 is IsDeepCustomizable.
            rows += 1
            closed += raw[127] != 1
    return keys, closed, rows


def mesh_check(meshes, chunks):
    """Compare each LOD's flag with where its chunk is stored. Return (problems, resident world MB by mesh, LOD count)."""
    problems, resident, seen = [], Counter(), 0
    ids = {uuid.UUID(n).bytes_le: c for n, c in chunks.items()}
    for name, c in chunks.items():
        if set(c["bundles"]) == {CATALOG} and c["flags"] != 2:
            problems.append(f"数据块 {name[:8]} 只列在 chunks，flags 是 {c['flags']}，合并后只有条目没有数据")
    for name, head in meshes:
        lod = 0
        for at in range(24, len(head)-15, 4):
            c = ids.get(head[at:at+16])
            if not c:
                continue
            flag, = struct.unpack_from("<I", head, at-20)
            bundled = any(b != CATALOG for b in c["bundles"])
            short = "/".join(name.split("/")[-2:])
            if flag not in (STREAMED, RESIDENT):
                problems.append(f"{short} LOD{lod} 标志 {flag:#x} 不认识")
            elif bundled == (flag == STREAMED):
                problems.append(f"{short} LOD{lod} 标成{'按需载入，数据却放在常驻分包' if bundled else '常驻，数据却只在总目录'}")
            if bundled and "1p" not in name.rsplit("/", 1)[-1]:
                resident[short] += c["size"]/2**20
            lod += 1
        seen += lod
    return problems, resident, seen


def prefab_check(raw):
    """Objects wired inside a weapon but absent from its Components list are never created. Return their EBX indices."""
    rows = decode(raw, {"SoldierWeaponData", "MeleeWeaponData"})
    listed = set()
    for kind, _, fields in rows:
        if kind in ("SoldierWeaponData", "MeleeWeaponData"):
            listed |= {x for x in fields.get("Components", []) if isinstance(x, int)}
    return [i for i, (kind, _, _) in enumerate(rows) if kind == "LogicPrefabReferenceObjectData" and i not in listed]


def reload_layout(stream, rows, bank):
    """Compare added reload clips with the gun's original two, using only bones drawn by the first-person mesh."""
    reg, records, blob = wc.registration(wc.checked_read(stream, bank, 64 << 20), raw=True)
    fields = wc.checked_read(stream, bank, 64 << 20).partition(b"\0")[0].decode("utf-8-sig")
    picked = set(re.findall(r"^pick\.[^/\n]*Reload[^/\n]*/(\w+)=", fields, re.M)) - {"stock"}
    clips = {}
    for name, act in reg["actions"].items():
        if name in picked or name in ("ReloadClipFull", "ReloadClipEmpty"):
            moved = audit_motion.travel(blob, records[act["key"]])
            if moved:
                clips[name] = moved
    base = {k: v for k, v in clips.items() if k in ("ReloadClipFull", "ReloadClipEmpty")}
    extra = {k: v for k, v in clips.items() if k not in base}
    palette = set()
    for r in rows:
        if extra and r["kind"] == "res" and r["type"] == MESH and r["name"].endswith("/mesh1p"):
            head = payload(stream, r)
            count, start = struct.unpack_from("<IQ", head, 308)
            wc.require(0 < count < 256 and start+4*count <= len(head), "Unknown bone table")
            palette |= set(struct.unpack_from(f"<{count}I", head, start))
    return extra, audit_motion.layout_differences(base, extra, palette)


def package_facts(path):
    """Checks that need the payloads but no knowledge of the individual weapon."""
    found = []

    def add(code, state, text):
        found.append((code, state, text))

    summary, rows = wc.scan(path, True, layout=True)
    data = [r for r in rows if r["index"] >= 0 and r["kind"] != "embed"]
    bad = names_check(path, summary)
    add("I1", "bad" if bad else "ok", "；".join(bad) or f"文件名、标题、版本一致 {summary['version']}")
    named = {r["name"]: r for r in data if r["handler"]}
    kits = sum(n.startswith("gameplay/kits/") for n in named)
    add("G1", "ok" if kits == KITS else "look", f"兵种清单 {kits}/{KITS}")
    melee = False
    lost = [t for t in ("weaponsbundlecommon_networkregistry", "soldierpresentationsublevel_networkregistry")
             if not any(t in n for n in named)]
    chunks = {r["name"]: r for r in data if r["kind"] == "chunk"}
    blobs, waves, streams, weapons, meshes = [], Counter(), [], b"", []
    files, textures, sounds, counts, wet = {}, {}, set(), [], []
    with path.open("rb") as f:
        for r in data:
            if r["handler"] or r["kind"] not in ("ebx", "res"):
                continue
            raw = payload(f, r)
            blobs.append(raw)
            if r["kind"] == "res" and r["type"] == MESH:
                meshes.append((r["name"], raw))
            if r["kind"] == "res" and r["type"] == engine.TEXTURE:
                problem = engine.texture_problem(raw)
                if problem:
                    textures.setdefault(problem, []).append(r["name"].rsplit("/", 1)[-1])
            if r["kind"] != "ebx":
                continue
            files[r["name"]] = (r["bundles"], raw)
            different = engine.array_counts(raw)
            if different:
                counts.append(f"{r['name'].rsplit('/', 1)[-1]} {len(different)} 处")
            elif b"SoundGraphData\0" in raw:
                try:
                    wet += [f"{r['name'].rsplit('/', 1)[-1]}/{x}" for x in engine.wet_outputs(decode(raw))]
                except wc.FAILURES as exc:
                    add("F13", "look", f"{r['name'].rsplit('/', 1)[-1]} 的混响连线没有查成：{exc}")
            is_melee = (r["name"].startswith("gameplay/gadgets/melee/") and
                        b"MeleeWeaponData\0" in raw and b"SoldierWeaponBlueprint\0" in raw)
            melee |= is_melee
            if is_melee or r["name"].endswith("/weapon"):
                weapons += raw
                lone = prefab_check(raw)
                add("F12", "bad" if lone else "ok", f"{r['name']} 有 {len(lone)} 个声音等逻辑物件没列进 Components，游戏不会建立：{lone}"
                    if lone else "武器上的逻辑物件都列进了 Components")
            if b"AntStateAsset\0" in raw:
                streams += [d.get("ChunkSize") for k, _, d in decode(raw, {"AntStateAsset"}) if k == "AntStateAsset"]
            if b"SoundWaveAsset\0" not in raw:
                continue
            for kind, _, wave in decode(raw, {"SoundWaveAsset"}):
                if kind != "SoundWaveAsset":
                    continue
                sounds |= {n for n in (str(uuid.UUID(bytes_le=c["ChunkId"])) for c in wave["Chunks"]) if n in chunks}
                name = str(uuid.UUID(bytes_le=wave["Chunks"][0]["ChunkId"]))
                if name not in chunks:
                    waves["原版数据块"] += 1
                    continue
                short = r["name"].rsplit("/", 1)[-1]
                try:
                    parts = audit_reload.wave_info(wave, payload(f, chunks[name]))
                except wc.FAILURES as exc:
                    waves["无法解码"] += 1
                    add("F4", "look", f"{short}: {exc}")
                    continue
                waves["可解码"] += 1
                peak = max(p["peak_dbfs"] for p in parts)
                if "reload" in r["name"] and peak < QUIET:
                    add("F5", "look", f"{short}: 峰值 {peak} dBFS，换弹声可能太小")
        lost_refs = engine.lost_references(files)
        # Null meshes and materials crash. Several guns with unsorted sound graphs play normally.
        fatal = {n for n in lost_refs if "/audio/" not in n and not n.startswith("sound/")}
        for state, group in (("bad", fatal), ("look", set(lost_refs)-fatal)):
            if group:
                add("I8", state, "物件 GUID 没有由小到大排列，别的文件会找不到：" +
                    "、".join(f"{n.rsplit('/', 1)[-1]} {lost_refs[n]} 个" for n in sorted(group)[:4]))
        if not lost_refs:
            add("I8", "ok", "被引用的物件都找得到")
        absent = engine.absent_table_files(files)
        add("I9", "bad" if absent else "ok", "材质变体表列了不在同一分包的文件：" +
            "、".join(n.rsplit("/", 1)[-1] for _, n in absent[:5]) if absent else "材质变体表与所列文件在同一分包")
        add("I10", "bad" if counts else "ok", "数组的两处长度不一致：" + "、".join(counts[:5]) if counts else "数组长度前后一致")
        for (state, text), names in textures.items():
            add("B13", state, f"{len(names)} 张贴图 {text}：" + "、".join(names[:3]))
        if not textures:
            add("B13", "ok", "贴图按需载入的级数正常")
        add("F13", "look" if wet else "ok", "混响音量已设成静音，连线却还接着：" + "、".join(wet) if wet else "没有残留的混响连线")
        loud = engine.resident_bytes(chunks, sounds)/2**20
        add("F11", "look" if loud > SOUND_MB else "ok", f"自带声音常驻 {loud:.1f} MB，全部模组合计默认上限约 512 MB")
        wrong, resident, lods = mesh_check(meshes, chunks)
        total = sum(resident.values())
        add("B10", "bad" if wrong else ("look" if not lods or total > WORLD_MB else "ok"),
            "；".join(wrong[:6]) if wrong else f"网格 {lods} 档的标志与存放位置一致，世界模型常驻 {total:.2f} MB" +
            ("，最大 " + "、".join(f"{n} {v:.2f}" for n, v in resident.most_common(3)) if total > WORLD_MB else ""))
        add("F4", "ok" if waves["可解码"] and not waves["无法解码"] else "look",
            "声音 " + "，".join(f"{k} {v}" for k, v in waves.items()) if waves else "包内没有自带声音")
        if streams:
            add("D1", "ok" if set(streams) == {72} else "bad", f"武器自己的动画流字节数 {sorted(set(streams), key=str)}")
        else:
            add("D1", "look", "没有找到 AntStateAsset")
        whole = b"".join(blobs)
        orphan = [n for n in chunks if uuid.UUID(n).bytes_le not in whole and uuid.UUID(n).bytes not in whole]
        add("I4", "look" if orphan else "ok", f"没人引用的数据块 {len(orphan)}" + ("：" + "、".join(orphan[:3]) if orphan else ""))
        keys = set()
        table = "ui/metadata/uikititemmetadata" if melee else "ui/metadata/uiweaponmetadata"
        lost += [n for n in ("persistence/inventory/inventory", table) if n not in named]
        add("G2", "bad" if lost else "ok", "缺 " + "、".join(lost) if lost else "库存、菜单和两张注册表都有登记")
        menu = named.get(table)
        if menu:
            keys, closed, count = menu_check(wc.checked_read(f, menu, 4 << 20), kit_item=melee)
            if melee:
                add("G3", "look" if keys and count else "bad", f"近战装备条目 {count}，回读装备槽与名称")
            else:
                add("G3", "bad" if closed else ("ok" if count else "look"), f"改造按钮关闭的条目 {closed}/{count}")
        texts = [r for r in data if r["name"].startswith("localization/") and r["name"].endswith("_loc")]
        gaps = []
        for r in texts:
            table = text_table(wc.checked_read(f, r, 4 << 20))
            gaps += [f"{r['name'][16:18]}:{k}" for k in sorted(keys) if not table.get(text_id(k), "").strip()]
        state = "bad" if gaps else ("ok" if len(texts) == LANGS else "look")
        add("G4", state, f"语言 {len(texts)}/{LANGS}，缺文字 {len(gaps)}" + ("：" + "、".join(gaps[:4]) if gaps else ""))
        owner = None
        banks = [r for r in data if r["kind"] == "res" and r["handler"] == wc.REGISTER]
        if len({r["sha1"] for r in banks}) > 1:
            add("D3", "look", "各地图的动画登记内容不一致，确认是否有意为之")
        if banks:
            head = wc.checked_read(f, banks[0], 64 << 20)
            text = head.partition(b"\0")[0].decode("utf-8-sig")
            fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
            owner = fields.get("name")
            roots = [fields[k] for k in ("root", "world") if k in fields]
            wrong = [k for k in roots if bytes.fromhex(k) not in weapons]
            add("D2", "bad" if wrong or not roots else "ok",
                "武器蓝图没有用到动画入口 " + "、".join(wrong) if wrong else "武器蓝图与动画入口一致")
            reg = wc.registration(head)
            if reg.get("exempt"):
                add("A3", "look", "exempt=" + reg["exempt"] + " 需 0.2beta 或更新。合并后核对负条件及转换缓存")
            if any(k.startswith("ammo.") for k in reg["extensions"]):
                add("A3", "look", "ammo. 余弹姿势需 0.3-lab3。前置较旧时套用会失败")
            try:
                extra, moved = reload_layout(f, data, banks[0])
            except wc.FAILURES as exc:
                extra, moved = {}, []
                add("D18", "look", f"新增换弹的骨架没有查成：{exc}")
            if extra:
                add("D18", "look" if moved else "ok", "；".join(moved) or f"新增换弹 {'、'.join(sorted(extra))} 与原有换弹的零件骨头一致")
            if fields.get("format") == "4":
                plain = [k for k, v in reg["actions"].items() if v["codec"] != "RAW" and k not in reg["alternates"]]
                add("D4", "bad" if plain else "ok", "四张特殊图缺 RAW 替代：" + "、".join(plain) if plain
                    else "非 RAW 片段都有 RAW 替代")
                if any(k.startswith("mute.") for k in fields):
                    add("D8", "look", "屏蔽了 " + "、".join(k for k in fields if k.startswith("mute.")) + "，确认本枪确有断臂")
            else:
                add("D3", "ok", f"格式 5 解析通过，{reg['routes']} 条选路，{reg['nodes']} 个节点，{reg['relocations']} 处重定位")
                add("A3", "look", "格式 5 需 0.2 或更新，合并后逐图回读两套入口")
    return summary, owner, found


def environment(manager, config, own, packages):
    """Read-only look at the user's manager. Nothing is written or launched."""
    found = []
    names = {p.name.casefold(): p for p in (manager/"Plugins").glob("*.dll")}
    base, link = names.get("bf1weaponbase.dll"), names.get("bf1weaponlink.dll")
    if base and link:
        found.append(("A2", "bad", "BF1WeaponBase.dll 和 BF1WeaponLink.dll 同时存在，只能留一个"))
    elif base:
        info = wc.plugin_info(base)
        found.append(("A2", "ok" if info["build"] != "unknown" else "look", f"前置 {info['build']} {info['sha256'][:12]}"))
    else:
        found.append(("A2", "bad", "Plugins 里没有 BF1WeaponBase.dll"))
    if "fslocalizationplugin.dll" not in names:
        found.append(("A2", "bad", "Plugins 里没有 FsLocalizationPlugin.dll，文字不会合并"))
    games = json.loads(config.read_text(encoding="utf-8-sig"))["Games"]
    game = next(v for k, v in games.items() if k.casefold() == "bf1")
    pack = game["Options"]["SelectedPack"]
    enabled = [x.rsplit(":", 1)[0] for x in game["Packs"][pack].split("|") if x.casefold().endswith(":true")]
    folder = manager/"Mods"/"bf1"
    clash, broken = [], []
    for name in enabled:
        path = folder/name
        if not path.is_file():
            broken.append(name)
            continue
        if name in {p.name for p in packages}:
            continue
        try:
            _, rows = wc.scan(path, False, layout=True)
            bank = next((r for r in rows if r["index"] >= 0 and r["kind"] == "res" and r["handler"] == wc.REGISTER), None)
            if bank:
                with path.open("rb") as f:
                    head = wc.checked_read(f, bank, 64 << 20).partition(b"\0")[0].decode("utf-8-sig")
                owner = dict(x.split("=", 1) for x in head.splitlines() if "=" in x).get("name")
                if owner in own:
                    clash.append(f"{name} 与新包同为 {owner}")
        except wc.FAILURES as exc:
            broken.append(f"{name}: {exc}")
    found.append(("J1", "bad" if clash else "ok", "先停用旧版：" + "；".join(clash) if clash else
                  f"组合 {pack} 启用 {len(enabled)} 个，没有同一把枪的旧版"))
    if broken:
        found.append(("J1", "look", "读不到：" + "；".join(broken)))
    return found


def manual_rows(doc=DOC):
    """The pitfalls marked for a human or in-game look. They are printed every time."""
    rows = []
    for line in doc.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"[A-Z]\d+", cells[0]) and cells[4].startswith("人工"):
            rows.append((cells[0], cells[1], cells[4][2:].strip("：: ")))
    return rows


def run(packages, manager=None, config=None, plugin=None):
    lines, owners = [], Counter()
    for path in packages:
        try:
            _, owner, found = package_facts(path)
            owners[owner] += 1
        except wc.FAILURES as exc:
            found = [("Z1", "bad", f"读不出来：{type(exc).__name__}: {exc}")]
        lines += [(path.name, *row) for row in found]
    result = wc.evaluate([(p, {}) for p in packages], "base", plugin=plugin)
    for field, state in (("errors", "bad"), ("warnings", "look")):
        for message in dict.fromkeys(result[field]):
            lines.append(("整组", classify(message), state, message))
    for row in result["packages"]:
        sound = row.get("sound_registration")
        if sound and not sound["missing"]:
            lines.append((row["file"], "F1", "ok", f"声音登记 {sound['sounds']}/{sound['sounds']}"))
    for owner, count in owners.items():
        if owner and count > 1:
            lines.append(("整组", "J1", "bad", f"同一把枪 {owner} 传入了 {count} 个版本"))
    if manager:
        try:
            lines += [("本机", *row) for row in environment(manager, config, set(owners), packages)]
        except wc.FAILURES + (StopIteration,) as exc:
            lines.append(("本机", "A2", "skip", f"环境读取失败：{type(exc).__name__}: {exc}"))
    else:
        lines.append(("本机", "A2", "skip", "没有给 --manager，前置和旧版冲突未查"))
    return [(name, code, grade(name, code, state, text), text) for name, code, state, text in lines]


def main(argv=None):
    cli = argparse.ArgumentParser(description="BF1 武器成品一次查完，只读")
    cli.add_argument("packages", nargs="+", type=Path)
    cli.add_argument("--manager", type=Path, help="Frosty 管理器目录，查前置和是否还开着旧版")
    cli.add_argument("--config", type=Path, default=Path(os.environ.get("LOCALAPPDATA", "."))/"Frosty"/"manager_config.json")
    cli.add_argument("--json", action="store_true")
    opts = cli.parse_args(argv)
    if not all(p.is_file() for p in opts.packages):
        print("找不到包文件", file=sys.stderr)
        return 2
    plugin = opts.manager/"Plugins"/"BF1WeaponBase.dll" if opts.manager else None
    lines = run(opts.packages, opts.manager, opts.config, plugin if plugin and plugin.is_file() else None)
    todo = manual_rows()
    order = {"bad": 0, "flaw": 1, "skip": 2, "look": 3, "ok": 4}
    lines.sort(key=lambda x: (order[x[2]], x[1], x[0]))
    counts = Counter(x[2] for x in lines)
    if opts.json:
        print(json.dumps(dict(lines=lines, manual=todo), ensure_ascii=False, indent=1))
    else:
        for name, code, state, text in lines:
            print(f"[{MARK[state]}] {code} {name}　{text}")
        print(f"\n失败 {counts['bad']}，缺陷 {counts['flaw']}，未查 {counts['skip']}，复核 {counts['look']}，通过 {counts['ok']}")
        print(f"以下 {len(todo)} 项脚本查不了，没看过的写成待确认（编号见 references/pitfalls.md）：")
        for code, title, how in todo:
            print(f"[人工] {code} {title}　{how}")
        print("结论：" + ("失败项会闪退、装不进去或弄坏其他内容，先修再装。确实修不了就把文件和问题一起交给用户，标明不要安装。"
                        if counts["bad"] else "可以交付测试版，把缺陷写进已知问题。标着「本机」的在安装前处理。" if counts["flaw"] else
                        "可以交付。") + "没做的合并、没看的项目和没进游戏测过的，照实写。")
    return int(bool(counts["bad"]))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
