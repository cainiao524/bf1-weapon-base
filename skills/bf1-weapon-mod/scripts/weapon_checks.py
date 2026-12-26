"""Compose existing BF1 package audits; never install, launch or edit .fbmod inputs."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import base64
import re
import struct
import uuid
import zipfile
import zlib

import audit_ant
import audit_fbmod
import audit_reload
import audit_world
from audit_fbmod import digest, require, scan
from audio_ebx import decode
from bf1_payload import h32, objects, payload

TABLE = 0x6CB624BF
REGISTER = 0x51A3C853
TEXT = 0x9478D67A
SOUND_LIST = h32("chunks")  # Frosty adds only chunks in this pseudo-bundle to chunks0.toc.
MERGED = {("res", REGISTER), ("ebx", TABLE), ("ebx", TEXT)}
FAILURES = audit_reload.ERRORS + (RuntimeError, zipfile.BadZipFile)
PUBLIC = "3e9562d0b1f1ae780e0f50634ef2894006c599ad6cb3eaa4136a8f48a4e2d263"
RELEASE = "1f5ecc7bb025c74d332a04d79e255fec753772f4cf878b8203de0dbc85aec9b4"  # 0.2 before exempt
BETA = "5f7e40930ee480f4d7e9db8248e19824980a6239b9239b5f4f86fbf45add20c7"
KNIFE_LAB = "675070ad3a04fef9bce419fca3bcb202acfafa6a14c3354af8e6e7cec5d5f588"
LAB3 = "8ab0e1791b809b566478ca8bbd1cfa1c481bf3d0902ad6e8ea9f68bdc3db0d8b"  # ammo.N poses
BRANCH = "2fe7ac36840b12f6febb18e17ccdb7895139b789cf06a4ec568459bfdf37180e"


def plugin_info(path):
    """File identity only. Do not load or execute a DLL to inspect it."""
    require(path.suffix.lower() == ".dll" and path.is_file(), "Missing plugin DLL")
    with path.open("rb") as f:
        require(f.read(2) == b"MZ", "Missing executable header")
        f.seek(0)
        sha = digest(f)
    return dict(file=path.name, sha256=sha,
                build={LAB3: "0.3-lab3 public", BETA: "0.2beta public", KNIFE_LAB: "0.3-lab1 Knife",
                       PUBLIC: "0.1beta public", RELEASE: "0.2 public", BRANCH: "0.1beta local Mosin extension"}.get(sha, "unknown"))


def extension_keys(entries):
    return sorted(k for k in entries if k in ("rounds", "exempt", "world") or k.startswith(("copy.", "pick.", "stage.", "ammo.")))


def plugin_match(result, plugin):
    keys = sorted({k for row in result["packages"]
                   for reg in row.get("animation", {}).get("registrations", {}).values()
                   for k in reg["extensions"]})
    result["extensions"] = keys
    if plugin is not None:
        which = result["plugin"] = plugin_info(Path(plugin))
        if any(k.startswith("ammo.") for k in keys) and which["sha256"] in (PUBLIC, RELEASE, BRANCH, BETA, KNIFE_LAB):
            result["errors"].append("Old plugin cannot parse extended field ammo. Use 0.3-lab3")
        elif "exempt" in keys and which["sha256"] in (PUBLIC, RELEASE, BRANCH):
            result["errors"].append("Old plugin cannot parse extended field exempt. Use 0.2beta")
        elif "world" in keys and which["sha256"] == BRANCH:
            result["errors"].append("Mosin test plugin cannot parse extended format 5. Use 0.2beta")
        elif which["sha256"] == PUBLIC and keys:
            result["errors"].append("Public 0.1beta cannot parse extended registrations, use 0.2: "+", ".join(keys))
        elif which["build"] == "unknown":
            result["warnings"].append("Unknown plugin build. Check the parser and validate a real merge")
    elif keys:
        result["warnings"].append("Extended registrations need an appropriate DLL: "+", ".join(keys))


def guid(value):
    require(re.fullmatch("[A-Fa-f0-9]{32}", value) and int(value, 16), "Invalid or zero ANT key")
    return value.lower()


def raw_motion(data, record):
    """Analyze validated RAW keys. Scalars, static channels and sparse time keys have distinct sizes."""
    start = record["offset"]
    keys, sf, vec, quat = struct.unpack_from(">I3H", data, start+168)
    size = (sf + 4*(vec+quat))*4
    if not size or keys < 2:
        return False, False
    offset = start+16+struct.unpack_from(">Q", data, start+104)[0]
    stop = offset+keys*size
    require(start+185 <= offset < stop <= start+record["bytes"], "RAW sample range outside clip")
    view = memoryview(data)
    changed = view[offset:stop-size] != view[offset+size:stop]
    held = (keys == record["nominal_frames"] and view[stop-2*size:stop-size] == view[stop-size:stop])
    return changed, held


def native_graph(entries):
    """Check format 5 symbol references without requiring a BF1 asset bank."""
    world = guid(entries["world"])
    require(world != guid(entries["root"]), "Duplicate first/third-person root")
    symbols = {"enum", "state"}
    nodes = {}
    routes = {}
    for key, value in entries.items():
        kind, _, sym = key.partition(".")
        if kind == "route":
            require(sym, "Empty selector")
            routes[sym] = value
        if kind not in ("bind", "motion", "node"):
            continue
        require(sym and sym not in symbols, f"Invalid or duplicate symbol {sym}")
        symbols.add(sym)
        if kind == "bind":
            require(re.fullmatch(r"(?:0|[1-9a-f][0-9a-f]{0,7})\|[^|]*", value), f"Invalid {key}")
        elif kind == "motion":
            require(re.fullmatch(r"(?:[0-9a-fA-F]{1,8},){2}(?:[0-9]+,){3}[0-9a-fA-F]{1,8}", value), f"Invalid {key}")
        else:
            nodes[sym] = value
    require({"member", "first", "third"} <= nodes.keys() and routes, "Incomplete format 5 graph")
    for key, sym in routes.items():
        require(sym in symbols, f"Unbound route {key}: {sym}")
    count = 0
    for sym, value in nodes.items():
        record, *refs = value.split("|")
        if record == "clip":
            require(len(refs) == 1 and "clip."+refs[0] in entries, f"Unbound clip in {sym}")
            continue
        buf = base64.b64decode(record, validate=True)
        require(len(buf) >= 52 and buf[:8] == b"GD.DATAb" and audit_ant.u(buf, 8) == len(buf)
                and 48 <= audit_ant.u(buf, 12) < len(buf), f"Bad node {sym}")
        used = set()
        for ref in refs:
            off, sep, dest = ref.partition(":")
            require(sep and off.isdecimal() and dest in symbols, f"Unbound relocation {sym}/{ref}")
            i = int(off)
            require(48 <= i <= audit_ant.u(buf, 12)-4 and not audit_ant.u(buf, i)
                    and i not in used, f"Invalid relocation {sym}/{off}")
            used.add(i)
            count += 1
    return dict(world=world, routes=len(routes), nodes=len(nodes), relocations=count)


def registration(blob, raw=False):
    """Parse format 4 and native format 5. This transport can append alt records beyond the standalone count."""
    header, split, packed = blob.partition(b"\0")
    require(split and 0 < len(header) <= 1 << 20 and packed, "Missing ANT header/data delimiter")
    entries = {}
    for line in header.decode("utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, eq, value = (q.strip() for q in line.partition("="))
        require(eq and key and key not in entries and value, "Malformed or repeated ANT declaration")
        require(key in {"name", "format", "template", "root", "preview", "class", "rounds", "exempt", "world"}
                or key.startswith(("clip.", "alt.", "use.", "loop.", "warp.", "tag.", "mute.",
                                   "copy.", "pick.", "stage.", "ammo.", "node.", "route.", "bind.", "motion.")), f"Unsupported ANT field {key}")
        entries[key] = value
    fmt = entries.get("format")
    require(entries.get("name") and fmt in ("4", "5"), "Unsupported BF1 Weapon Base registration")
    native = any(k == "world" or k.startswith(("node.", "route.", "bind.", "motion.")) for k in entries)
    require((fmt == "4" and entries.get("template") and not native)
            or (fmt == "5" and "world" in entries and "template" not in entries),
            "Template and native fields do not match the format")
    graph = native_graph(entries) if native else {}
    root = guid(entries["root"])
    inflater = zlib.decompressobj(-15)
    data = inflater.decompress(packed, audit_ant.LIMIT+1)
    require(inflater.eof and not inflater.unused_data and 72 <= len(data) <= audit_ant.LIMIT,
            "Bad or oversized ANT registration stream")
    require(data[28:36] == b"GD.STRMb" and data[44:52] == b"GD.REFLb" and
            audit_ant.u(data, 36) == len(data)-28, "Invalid Weapon Base stream")
    pos = 44 + audit_ant.u(data, 52)
    require(72 <= pos < len(data) and pos % 4 == 0, "Invalid reflection block")
    view = memoryview(data)
    records = {}
    while pos < len(data):
        require(len(records) < 16384 and pos+48 <= len(data) and data[pos:pos+8] == b"GD.DATAb",
                "Missing or excessive registered clips")
        size = audit_ant.u(data, pos+8)
        require(48 <= size <= len(data)-pos and size % 4 == 0, "Bad registered clip length")
        record = audit_ant.parse_record(view[pos:pos+size], pos)
        key = record["clip_key"].replace("-", "")
        require(key not in records, "Duplicate registered clip key")
        if record["codec"] == "RAW":
            record["changes"], record["held"] = raw_motion(data, record)
        records[key] = record
        pos += size
    actions = {}
    backups = {}
    warnings = []
    for command, value in entries.items():
        if command.startswith("clip."):
            key, _, ticks = value.partition(",")
            ticks = ticks or "0"
            key = guid(key)
            action = command[5:]
            require(action and key in records and int(ticks) >= 0, f"Missing primary {action}")
            sample = records[key]
            if sample["name"] != action:
                warnings.append(f"{action}: stored clip name {sample['name']}, confirm alias")
            if re.search("Reload|FireLoop|FireEnd|Undeploy|^Deploy|ZoomIn|ZoomOut", action, re.I):
                if sample["nominal_frames"] <= 1 or sample.get("changes") is False:
                    warnings.append(f"{action}: static primary on a motion path, verify controller layers")
            if abs(sample["nominal_span_seconds"]*60-int(ticks)) > 1.05:
                warnings.append(f"{action}: declared duration differs from the sample span, check retiming")
            actions[action] = dict(key=key, ticks=int(ticks), codec=sample["codec"],
                                   frames=sample["nominal_frames"], stored_name=sample["name"])
        elif command.startswith("alt."):
            key = guid(value)
            require(key in records, f"Missing alternate record {command}")
            backups[command[4:]] = key
    require(actions and set(backups) <= set(actions), "Missing primary action")
    for action, key in backups.items():
        require(key != actions[action]["key"], f"Alternate points back to its primary: {action}")
        other = records[key]
        main = records[actions[action]["key"]]
        # Some RAW fallbacks have an extra held terminal sample. Require the two frames
        # to match in the actual registration before treating this as endpoint padding.
        extra = other["nominal_frames"] - main["nominal_frames"]
        compatible = (other["channels"] == main["channels"] and
                      other["channel_key"] == main["channel_key"])
        if not compatible or other["codec"] != "RAW":
            warnings.append(f"{action}: alternate format or channels differ, inspect each target bank")
        if other.get("changes") is False and main["nominal_frames"] > 1:
            warnings.append(f"{action}: static RAW alternate, verify motion in affected maps")
        padded = (extra == 1 and compatible and other.get("held") and
                  abs(other["rate_hz"]-main["rate_hz"]) < 1e-4)
        if padded:
            actions[action]["alternate_held_endpoint"] = True
        if not padded and abs(other["nominal_span_seconds"]*60-actions[action]["ticks"]) > 1.05:
            warnings.append(f"{action}: check alternate timing on maps without its primary format")
    counts = {k[5:]: v for k, v in entries.items() if k.startswith("ammo.") and k != "ammo.bones"}
    if counts or "ammo.bones" in entries:
        require("ammo.bones" in entries and 2 <= len(counts) <= 16 and set(counts) == {str(i) for i in range(len(counts))},
                "ammo.bones and consecutive ammo.0 through ammo.N required")
        for count, action in counts.items():
            require(action in actions and actions[action]["ticks"] == 1, f"ammo.{count} needs a one-tick clip.{action}")
    used = {q["key"] for q in actions.values()} | set(backups.values())
    if set(records)-used:
        warnings.append(f"{len(set(records)-used)} unreferenced clip records")
    result = dict(owner=entries["name"], template=entries.get("template"), root=root, format=fmt,
                  exempt=entries.get("exempt"), **graph,
                  actions=actions, alternates=backups, records=len(records), warnings=warnings,
                  extensions=extension_keys(entries))
    if raw:
        return result, records, view
    return result


def checked_read(stream, row, limit):
    require(0 < row["stored_bytes"] <= limit, "Invalid handler payload length")
    stream.seek(row["offset"])
    b = stream.read(row["stored_bytes"])
    require(len(b) == row["stored_bytes"], "Incomplete handler payload")
    return b


def sound_registration(path, records):
    """Count carried SoundWave chunks and name those absent from Frosty's "chunks" list."""
    wanted = set()
    with path.open("rb") as stream:
        for r in records:
            if r["kind"] != "ebx" or r["index"] < 0 or r["handler"]:
                continue
            raw = payload(stream, r)
            if b"SoundWaveAsset\0" not in raw:
                continue
            for kind, _, fields in decode(raw, {"SoundWaveAsset"}):
                if kind == "SoundWaveAsset":
                    wanted.update(str(uuid.UUID(bytes_le=c["ChunkId"])) for c in fields["Chunks"])
    listed = {}
    for r in records:
        if r["kind"] == "chunk" and r["name"] in wanted:
            listed[r["name"]] = listed.get(r["name"], False) or SOUND_LIST in r["bundles"]
    return dict(sounds=len(listed), missing=sorted(k for k, ok in listed.items() if not ok))


def map_errors(maps, expected):
    """Check the actual ANT resource names, including the frontend when requested."""
    errors = []
    if "map_count" in expected and len(maps) != expected["map_count"]:
        errors.append(f"Expected {expected['map_count']} ANT registrations including frontend, got {len(maps)}")
    actual = {key.casefold() for key in maps}
    if len(actual) != len(maps):
        errors.append("Duplicate ANT registration paths differing only in case")
    if "map_names" in expected:
        wanted = {key.casefold() for key in expected["map_names"]}
        for label, paths in (("Missing", wanted - actual), ("Unexpected", actual - wanted)):
            if paths:
                errors.append(f"{label} ANT registrations: " + ", ".join(sorted(paths)))
    return errors


def read_owners(path, records, expected):
    keys, maps, registrations, tables, errs, warnings = {}, {}, {}, set(), [], []
    raw_maps = []
    def register(key, resource):
        if key in keys and keys[key] != resource:
            errs.append(f"Repeated {key[0]} {key[1]} in {keys[key]} and {resource}")
        else:
            keys[key] = resource
    with path.open("rb") as stream:
        for r in records:
            if r["index"] < 0 or r["kind"] == "embed":
                continue
            name, kind, handler = r["name"], r["kind"], r["handler"]
            if kind == "res" and r["type"] == REGISTER and name.endswith("_win32_antstate"):
                if handler != REGISTER:
                    raw_maps.append(name)
                    continue
                digest = r["sha1"]
                if digest not in registrations:
                    require(len(registrations) < 128, "Too many distinct registration streams")
                    registrations[digest] = registration(checked_read(stream, r, 64 << 20))
                require(name not in maps, f"Duplicate ANT map {name}")
                maps[name] = digest
            if kind == "ebx" and handler == TABLE and name == audit_world.INVENTORY:
                lines = checked_read(stream, r, 4 << 20).decode("utf-8-sig").splitlines()
                require(lines[0] == "format=1" and lines[1].startswith("name="), "Bad inventory table")
                tables.add(lines[1][5:])
            if handler:
                continue
            if kind == "res" and r.get("rid"):
                register(("rid", f"{r['rid']:016x}"), name)
            if kind == "ebx":
                root, ref, fields = next(objects(payload(stream, r), unlock_fields=True), (None, None, {}))
                if ref:
                    register(("file", ref[:16].hex()), name)
                    if root in audit_world.UNLOCK_TYPES:
                        for typ, value in (("unlock_instance", ref[16:].hex()),
                                           ("unlock_id", fields.get("Identifier")),
                                           ("unlock_code", fields.get("DebugUnlockId"))):
                            if value is not None:
                                register((typ, str(value).casefold()), name)
    if raw_maps:
        errs.append(f"{len(raw_maps)} raw or unknown map replacements on a Weapon Base route")
    if not maps:
        errs.append("No Weapon Base level registrations, check route or missing animation entry")
    if not tables or len({v["owner"] for v in registrations.values()} | tables) != 1:
        errs.append("Inconsistent table and animation owners: tables=" + repr(sorted(tables)) +
                    ", animations=" + repr(sorted({v["owner"] for v in registrations.values()})))
    if len({v["root"] for v in registrations.values()}) > 1:
        warnings.append("More than one animation root in the same package")
    errs.extend(map_errors(maps, expected))
    if maps and not any("/frontend/" in k for k in maps):
        warnings.append("No frontend registration, check the preview path")
    for reg in registrations.values():
        register(("ant_root", reg["root"]), reg["owner"])
        if reg.get("world"):
            register(("ant_root", reg["world"]), reg["owner"])
        keys["owner", reg["owner"].casefold()] = reg["owner"]
        for v in [d["key"] for d in reg["actions"].values()] + list(reg["alternates"].values()):
            keys["clip", v] = reg["owner"]
        missing = set(expected.get("actions") or []) - set(reg["actions"])
        if missing:
            errs.append("Missing declared actions: "+", ".join(sorted(missing)))
        warnings.extend(reg["warnings"])
    return dict(maps=maps, registrations=registrations, raw_maps=raw_maps), keys, errs, warnings


def compare_expected(result, expected):
    errors = []
    # Preserve EBX order, including K bullet / auxiliary functions. No sorting or global capacity.
    for key, actual in (("firing", result.get("firing_capacities")),
                        ("closed_bolt", result.get("closed_bolt")),
                        ("unlock_ammo", result.get("unlock_capacities")),
                        ("unlock_count", result.get("unlock_check", {}).get("unlocks"))):
        want = expected.get(key)
        if want is not None and actual != want:
            errors.append(f"{key}: expected {want}, observed {actual}")
    return errors


def analyze_overlap(inputs):
    """A handler declaration requires a merge test. It is not evidence of a successful merge."""
    owners, private = {}, {}
    counts = Counter()
    errors, review = [], []
    for label, rows, keys in inputs:
        seen = set()
        for r in rows:
            if r["kind"] == "embed" or r["index"] < 0:
                continue
            key = r["kind"], r["name"].casefold()
            if key in seen:
                errors.append(f"{label}: duplicate {key}")
                continue
            seen.add(key)
            if key in owners:
                old, prev = owners[key]
                if prev["handler"] == r["handler"] and r["handler"] and (r["kind"],r["handler"]) in MERGED:
                    counts["merge_required"] += 1
                elif prev["sha1"] == r["sha1"] and prev["handler"] == r["handler"]:
                    counts["same_payload"] += 1
                else:
                    review.append(f"{old} / {label}: confirm writer and final value of {key}")
            else:
                owners[key] = (label, r)
        for key, resource in keys.items():
            if key in private:
                old, prior = private[key]
                if key[0] in ("file", "rid") and prior == resource:
                    continue
                errors.append(f"{old} / {label}: reused {key[0]} {key[1]} ({prior} / {resource})")
            else:
                private[key] = label, resource
    return dict(counts=counts, review=review, errors=errors)


def evaluate(items, route="base", archive=None, manifest=None, plugin=None):
    """items = [(Path, expected)], in actual intended order. The caller may add documentary checks."""
    result = dict(packages=[], errors=[], warnings=[], route=route)
    private = []
    meta = []
    require(route in ("base", "replace"), "Unknown route")
    require(items and len({p.name.casefold() for p, _ in items}) == len(items),
            "Use unique package basenames")
    for path, want in items:
        row = dict(file=path.name, errors=[], warnings=[])
        result["packages"].append(row)
        try:
            summary, records = scan(path, True, layout=True)
            row["package"] = summary
            meta.append(summary)
            for key in ("version", "title"):
                if want.get(key) and summary[key] != want[key]:
                    row["errors"].append(f"Wrong {key}, expected {want[key]}")
            ids = {}
            try:
                sound = sound_registration(path, records)
            except FAILURES as exc:
                if route == "base":
                    raise
                sound = dict(sounds=None, missing=[])
                row["warnings"].append(f"Sound registration unverified: {type(exc).__name__}: {exc}")
            row["sound_registration"] = sound
            if sound["missing"]:
                text = (f"{len(sound['missing'])}/{sound['sounds']} sound chunks not listed in \"chunks\" "
                        f"(0x{SOUND_LIST:08x}), on-demand game audio may go silent")
                if route == "base":
                    row["errors"].append(text)
                else:
                    row["warnings"].append(text+". Ignore only for chunk IDs already in stock chunks0.toc")
            if route == "base":
                opt = SimpleNamespace(indices=True, face_orientation=True, material_slots=True,
                                      unlock_registry=True, expect_muzzle=want.get("muzzle"),
                                      lods=want.get("lods"), world_textures=want.get("world_textures", False), magazine=None,
                                      remote_audio=True, open_bolt=False)
                world, _ = audit_world.audit(path, opt)
                require(world["sha256"] == summary["sha256"], "Input changed during inspection")
                if not opt.world_textures and not any(n.endswith("/wcol") for n in world["textures"]):
                    row["warnings"].append("No private wcol/wnrm pair requested. Verify the actual world material inputs")
                row["world"] = world
                row["errors"].extend(world["errors"]+compare_expected(world, want))
                row["warnings"].extend(world["warnings"])
                reg, ids, errors, warnings = read_owners(path, records, want)
                row["animation"] = reg
                row["errors"].extend(errors)
                row["warnings"].extend(warnings)
                reload = want.get("reload", "auto")
                if reload == "manual":
                    row["warnings"].append("Custom reload path, provide an event-by-event trace")
                else:
                    try:
                        check = audit_reload.inspect(path, records)
                        row["reload"] = check
                        row["warnings"].extend(check["warnings"])
                    except FAILURES as exc:
                        field = "errors" if reload == "magazine5" else "warnings"
                        row[field].append(f"Five-slot reload graph unverified: {exc}. Trace the actual graph.")
            else:
                row["warnings"].append("Replacement: manually verify donor scope, mesh, audio, ANT and shared writes")
            private.append((path.name, records, ids))
        except FAILURES as exc:
            row["errors"].append(f"{type(exc).__name__}: {exc}")
        for field in ("errors", "warnings"):
            result[field].extend(path.name+": "+v for v in row[field])
    overlaps = analyze_overlap(private)
    result["overlap"] = overlaps
    result["warnings"].extend(overlaps["review"])
    result["errors"].extend(overlaps["errors"])
    if overlaps["counts"]["merge_required"]:
        result["warnings"].append(f"{overlaps['counts']['merge_required']} shared handler writes need merged readback")
    plugin_match(result, plugin)
    if len(meta) == len(items):
        for path, kind, method in ((archive, "archive", audit_fbmod.check_zip),
                                   (manifest, "manifest", audit_fbmod.check_manifest)):
            if path:
                try:
                    result[kind] = method(Path(path), meta)
                except FAILURES as exc:
                    result["errors"].append(f"{kind}: {type(exc).__name__}: {exc}")
    return result

