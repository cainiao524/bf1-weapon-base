"""Read-only rigid skin and action comparison for the known BF1 Weapon Base layouts."""
from __future__ import annotations

import argparse
import array
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import struct

import audit_world
from audit_fbmod import require, scan
from bf1_payload import payload
from weapon_checks import FAILURES, REGISTER, checked_read, registration

# Observed channel tables. Match the entire channel key and layout, never guess by channel count.
LAYOUTS = {
    "e15d1c33-478a-5cf0-0000-000000000000": (160, 65, 127),
    "7eae10f2-1878-6f59-0000-000000000000": (156, 63, 123),
    "1cebfe5a-c1fe-1f06-0000-000000000000": (152, 62, 120),
    "646df28d-b14a-7eee-0000-000000000000": (68, 2, 36),
}
TRACKS = {"Wep_Trigger": -1, "Wep_Slide": 0, "Wep_Mag": 3, "Wep_Mag_Ammo": 4,
          "Wep_Extra4": 25, "Wep_Extra5": 26}

# Skeleton bone id -> (name, slot relative to Wep_Slide) in the 160-channel layout, and bones hanging on another weapon part.
FULL = "e15d1c33-478a-5cf0-0000-000000000000"
WEAPON_BONES = {7: ("Wep_Trigger", -1), 8: ("Wep_Slide", 0), 12: ("Wep_Mag", 3), 13: ("Wep_Mag_Ammo", 4),
                14: ("Wep_Mag_Extra1", 29), 15: ("Wep_Scope1", 27), 16: ("Wep_Scope2", 28), 37: ("Wep_Extra1", -2),
                38: ("Wep_Extra2", 23), 39: ("Wep_Extra3", 24), 40: ("Wep_Extra4", 25), 41: ("Wep_Extra5", 26)}
PARENTS = {13: 12, 14: 12, 16: 15}


def rigid(data, stride, palette):
    """Only this 4-byte index / reversed byte weight layout is supported."""
    require(stride in (16, 36, 40) and len(data) % stride == 0, "Unknown rigid vertex layout")
    require(palette and len(set(palette)) == len(palette), "Missing or repeated section bones")
    ids = array.array("H")
    for offset in range(0, len(data), stride):
        require(data[offset+12:offset+16] == b"\0\0\0\xff", "Unsupported blend or vertex declaration")
        entry = data[offset+11]
        require(entry < len(palette), "Vertex indexes past its local palette")
        ids.append(palette[entry])
    return ids


def bindings(header, off, data):
    sections = audit_world.sections(header, off, len(data), data)
    count, start = struct.unpack_from("<IQ", header, off+8)
    _, ib, vb = struct.unpack_from("<III", header, off+0x54)
    width = sections["index_bits"]//8
    for j in range(count):
        at = start+j*304
        nfaces, base, pos, n = struct.unpack_from("<4I", header, at+32)
        if not nfaces:
            continue
        kind, length, address = struct.unpack_from("<BB2xQ", header, at+64)
        require(kind == 1 and length > 0 and 0 < address <= len(header)-length*2,
                f"Unsupported section palette at {j}")
        palette = struct.unpack_from(f"<{length}H", header, address)
        stride = header[at+140]
        block = memoryview(data)[pos:pos+stride*n]
        ids = rigid(block, stride, palette)
        indices = memoryview(data)[vb+base*width:vb+(base+3*nfaces)*width]
        require(len(indices) == nfaces*3*width and (base+3*nfaces)*width <= ib, "Incomplete topology")
        # Include index data and width. A re-topologized mesh cannot be compared vertex by vertex.
        row = dict(palette=palette, vertices=n, faces=nfaces, stride=stride,
                   index_sha256=hashlib.sha256(indices).hexdigest(),
                   data_sha256=hashlib.sha256(block).hexdigest(),
                   weights=dict(sorted(Counter(ids).items())))
        yield j, row, ids


def raw_tracks(blob, info):
    start = info["offset"]
    n, sf, vec, quat, cs, cv, cq = struct.unpack_from(">I6H", blob, start+168)
    count = info["channels"]
    key = info["channel_key"]
    if sf or cs or cv or cq or vec+quat != count or n != info["nominal_frames"]:
        return {"scope": "sparse or mixed constant channels, inspect with the project decoder"}
    def addr(at):
        return start+16+struct.unpack_from(">Q", blob, start+at)[0]
    if struct.unpack_from(f">{count}H", blob, addr(72)) != tuple(range(count)):
        return {"scope": "permuted channels, inspect using the correct mapping"}
    begin = addr(104)
    require(n*count <= 2000000 and begin+16*n*count <= start+info["bytes"], "Bad RAW array range")
    require(count <= 4096, "Channel count outside inspection limits")
    hashes, active, channels = [], [], {}
    labels = {}
    if key in LAYOUTS and LAYOUTS[key][0] == count:
        _, rotation, translation = LAYOUTS[key]
        for name, relative in TRACKS.items():
            labels[rotation+relative] = name+".q"
            labels[translation+relative] = name+".t"
    for i in range(count):
        a = begin+16*i
        samples = b"".join(blob[a+16*f*count:a+16*f*count+16] for f in range(n))
        hashes.append(hashlib.sha256(samples).hexdigest())
        if samples[16:] != samples[:-16]:
            active.append(i)
        if i not in labels:
            continue
        values = list(struct.iter_unpack(">4f", samples))
        if labels[i].endswith(".t"):
            distances = [math.dist(x[:3], values[0][:3])*1000 for x in values]
            unit = "mm"
        else:
            def norm(v):
                size = math.hypot(*v)
                require(size > 1e-7, f"Zero quaternion in {labels[i]}")
                return tuple(x/size for x in v)
            q = norm(values[0])
            distances = [math.degrees(2*math.acos(min(1, abs(sum(a*b for a,b in zip(q,norm(x))))))) for x in values]
            unit = "deg"
        peak = max(distances)
        channels[labels[i]] = dict(slot=i, unit=unit, from_first_peak=round(peak, 6),
                                   peak_at=distances.index(peak), final=round(distances[-1], 6))
    return dict(scope="dense RAW local channels", active=active, channels=channels, hashes=hashes)


def travel(blob, info):
    """Bone id -> (first key step, whole span) in mm along its local channel. None if the record is not a dense full-body RAW clip."""
    if info["codec"] != "RAW" or info["channel_key"] != FULL or info["nominal_frames"] < 3:
        return None
    if "channels" not in raw_tracks(blob, info):
        return None
    start, n, count = info["offset"], info["nominal_frames"], info["channels"]
    begin = start+16+struct.unpack_from(">Q", blob, start+104)[0]
    out = {}
    for bone, (_, slot) in WEAPON_BONES.items():
        path = [struct.unpack_from(">3f", blob, begin+16*(f*count+LAYOUTS[FULL][2]+slot)) for f in range(n)]
        out[bone] = (math.dist(path[0], path[1])*1000, max(math.dist(x, path[0]) for x in path)*1000)
    return out


def layout_differences(base, extra, palette):
    """Extra reloads built on an outdated rig: a drawn part that never moves any more, or one that jumps on the first key.

    base and extra are {clip: travel()}, for reloads of the SAME gun. Returns readable lines, no verdict on the look."""
    found = []
    def step(clip, bone):
        return max(clip[b][0] for b in (bone, PARENTS.get(bone, bone)))
    def span(clip, bone):
        return max(clip[b][1] for b in (bone, PARENTS.get(bone, bone)))
    if not base or not extra:
        return found
    for bone in sorted(set(palette) & WEAPON_BONES.keys()):
        name = WEAPON_BONES[bone][0]
        if max(span(c, bone) for c in base.values()) > 20 and max(span(c, bone) for c in extra.values()) < .1:
            found.append(f"{name} 在原有换弹里会动，在 {'、'.join(sorted(extra))} 里完全不动")
        if max(step(c, bone) for c in base.values()) > 1:
            continue
        found += [f"{name} 在 {k} 第一帧跳了 {step(c, bone):.0f} 毫米，原有换弹不跳"
                  for k, c in sorted(extra.items()) if step(c, bone) >= 10]
    return found


def compare_mesh(now, old, ids, prior):
    same = all(now[k] == old[k] for k in ("vertices", "faces", "index_sha256"))
    if not same:
        return dict(comparable=False)
    changed = Counter((a,b) for a,b in zip(prior, ids, strict=True) if a != b)
    return dict(comparable=True, same_vertex_bytes=now["data_sha256"] == old["data_sha256"],
                from_palette=old["palette"], reassigned={f"{a}->{b}": v for (a,b),v in sorted(changed.items())})


def compare_track(now, old):
    same = now["sha256"] == old["sha256"]
    result = dict(same_record=same)
    if (not same and "hashes" in now and "hashes" in old and now["layout"] == old["layout"]
            and now["frames"] == old["frames"] and len(now["hashes"]) == len(old["hashes"])):
        names = {r["slot"]: k for k,r in now["channels"].items()}
        result["changed_slots"] = [j for j, (a,b) in enumerate(zip(old["hashes"],now["hashes"])) if a != b]
        result["changed_labels"] = [names.get(j, str(j)) for j in result["changed_slots"]]
    return result


def read_file(path):
    meta, rows = scan(path, verify=True, layout=True)
    chunks = {r["name"]:r for r in rows if r["kind"] == "chunk" and r["index"] >= 0}
    meshes, animations, bindings_by_id, warnings = {}, {}, {}, []
    banks = defaultdict(list)
    with path.open("rb") as f:
        for row in rows:
            if row["kind"] != "res" or row["index"] < 0:
                continue
            if row["handler"] == REGISTER and row["type"] == REGISTER:
                banks[row["sha1"]].append(row)
            if row["handler"] or row["type"] != audit_world.MESH or not row["name"].endswith(("/mesh1p", "/mesh3p")):
                continue
            name = row["name"]
            head = payload(f, row)
            for level, off in enumerate(struct.unpack_from("<7Q", head, 32)):
                if not off:
                    continue
                cid = audit_world.guid(head, off+100)
                block = payload(f, chunks[cid])
                for j, obj, ids in bindings(head, off, block):
                    key = f"{name}/lod{level}/section{j}"
                    require(key not in meshes, "Duplicate mesh section")
                    meshes[key], bindings_by_id[key] = obj, ids
    require(meshes and banks, "Need private mesh1p/mesh3p and Weapon Base registrations")
    require(len(banks) <= 64, "Too many distinct map payloads")
    bank_map = {}
    with path.open("rb") as f:
        for group in banks.values():
            reg, records, blob = registration(checked_read(f, group[0], 64 << 20), raw=True)
            paths = sorted(r["name"] for r in group)
            prefix = reg["owner"]+("/"+paths[0] if len(banks)>1 else "")
            require(prefix not in bank_map, "Duplicate registration group")
            bank_map[prefix] = paths
            warnings.extend(reg["warnings"])
            declared = {name:v["key"] for name,v in reg["actions"].items()}
            declared.update({"alt."+k:v for k,v in reg["alternates"].items()})
            for name, key in declared.items():
                info = records[key]
                result = dict(frames=info["nominal_frames"], codec=info["codec"], layout=info["channel_key"],
                              sha256=info["record_sha256"], scope="record identity only")
                if info["codec"] == "RAW":
                    result.update(raw_tracks(blob, info))
                animations[prefix+"/"+name] = result
    require(any("/mesh1p/" in m for m in meshes) and any("/mesh3p/" in m for m in meshes),
            "Incomplete private 1P / 3P weapon mesh set")
    return dict(file=path.name, sha256=meta["sha256"], meshes=meshes, actions=animations,
                banks=bank_map, warnings=warnings), bindings_by_id


def inspect(path, baseline=None):
    now, ids = read_file(path)
    if baseline:
        old, prior = read_file(baseline)
        now["baseline"] = dict(file=baseline.name, sha256=old["sha256"])
        require(now["banks"].keys() == old["banks"].keys(), "Different animation owners or map groups")
        if now["banks"] != old["banks"]:
            now["warnings"].append("Map coverage changed")
        for group in ("meshes","actions"):
            if now[group].keys() != old[group].keys():
                now["warnings"].append(f"{group} changed, compare names before interpreting results")
                now[group+"_added"] = sorted(now[group].keys() - old[group].keys())
                now[group+"_removed"] = sorted(old[group].keys() - now[group].keys())
            for name, part in now[group].items():
                if name not in old[group]:
                    continue
                before = old[group][name]
                if group == "meshes":
                    part["difference"] = compare_mesh(part, before, ids[name], prior[name])
                    if not part["difference"]["comparable"]:
                        now["warnings"].append(name+": topology changed")
                else:
                    part["difference"] = compare_track(part, before)
    for item in now["actions"].values():
        item.pop("hashes", None)
    now["scope"] = ("Section-local rigid weights by vertex index and local channel changes. "
                    "No inference about part identity, world transformations, selected in-game clip or hand contact.")
    return now


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--baseline", type=Path, help="Older .fbmod for the SAME variant")
    cli.add_argument("--strict", action="store_true")
    opts = cli.parse_args(argv)
    try:
        result = inspect(opts.file, opts.baseline)
    except FAILURES as exc:
        print(json.dumps(dict(file=opts.file.name, error=f"{type(exc).__name__}: {exc}")))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    return int(opts.strict and bool(result["warnings"]))


if __name__ == "__main__":
    raise SystemExit(main())

