#!/usr/bin/env python3
"""Audit Frosty v5 BF1 private weapon meshes, streamed LODs and line art (read only)."""
from __future__ import annotations

import argparse
import array
import json
import math
import statistics
import struct
import sys
import uuid
import zlib
from collections import Counter
from pathlib import Path

from audit_fbmod import INVENTORY, require, scan
from bf1_payload import h32, objects, payload, string_at

MESH, TEX = 0x49b156d4, 0x6bde20ba
ERRORS = (ValueError, struct.error, OverflowError, IndexError, KeyError, zlib.error)
REGISTRIES = {
    "battle": ("gameplay/weapons/bundling/weaponsbundlecommon_networkregistry_win32", 2430),
    "frontend": ("levels/frontend/soldierpresentationsublevel_networkregistry_win32", 3154),
}
TABLE_HANDLER = 0x6CB624BF
UNLOCK_TYPES = {"SoldierWeaponUnlockAsset", "BFUnlockAsset", "UnlockAsset"}


def read_unlock_tables(stream, records):
    """Read only the BF1 Weapon Base format=1 inventory and network table deltas."""
    tables = {}
    owner = None
    for path in [INVENTORY, *(t[0] for t in REGISTRIES.values())]:
        matches = [r for r in records if r["name"] == path and r["kind"] == "ebx" and r["index"] >= 0]
        require(len(matches) == 1, f"Expected one table patch for {path}")
        row = matches[0]
        require(row["handler"] == TABLE_HANDLER, f"Unsupported table handler for {path}")
        length = row["stored_bytes"]
        require(0 < length <= 4 * 1024 * 1024, f"Unexpected patch size for {path}")
        stream.seek(row["offset"])
        data = stream.read(length)
        require(len(data) == length, f"Truncated patch for {path}")
        lines = data.decode("utf-8-sig").splitlines()
        require(len(lines) >= 3 and lines[0] == "format=1" and lines[1].startswith("name=")
                and len(lines[1]) > 5, f"Unsupported format for {path}")
        if owner is None:
            owner = lines[1]
        require(lines[1] == owner, f"Mismatched table owner for {path}")
        tables[path] = lines[2:]
    return tables


def check_unlocks(unlocks, tables, errors):
    """Match each exported unlock against its inventory identity and both registry pairs."""
    require(unlocks, "No supported private unlock roots")
    roots, codes, identifiers, files, instances = set(), set(), set(), set(), set()
    for name, (ref, fields) in unlocks.items():
        code, number = fields.get("DebugUnlockId"), fields.get("Identifier")
        require(code and number is not None, f"{name}: missing unlock ID")
        require(ref and len(ref) == 32 and ref[:16] != bytes(16) and ref[16:] != bytes(16),
                f"{name}: missing exported unlock GUID")
        require(code.casefold() not in codes and number not in identifiers
                and ref[:16] not in files and ref[16:] not in instances,
                f"{name}: duplicate unlock identity")
        codes.add(code.casefold())
        identifiers.add(number)
        files.add(ref[:16])
        instances.add(ref[16:])
        roots.add((code, number, ref))

    inventory, inv_codes, inv_ids, inv_guids = Counter(), Counter(), Counter(), Counter()
    for line in tables[INVENTORY]:
        parts = line.split(",", 3)
        require(len(parts) == 4 and parts[:2] == ["row=3", "52"] and len(parts[2]) == 104
                and parts[3].startswith("44:") and len(parts[3]) > 3, "Unsupported inventory row")
        raw = bytes.fromhex(parts[2])
        require(len(raw) == 52, "Invalid unlock row length")
        key = parts[3][3:]
        number = struct.unpack_from("<I", raw, 16)[0]
        inventory[key, number, raw[:16]] += 1
        inv_codes[key.casefold()] += 1
        inv_ids[number] += 1
        inv_guids[raw[:16]] += 1
    result = dict(unlocks=len(roots), inventory=0)
    for code, number, ref in sorted(roots):
        if (inventory[code, number, ref[16:]] == inv_codes[code.casefold()]
                == inv_ids[number] == inv_guids[ref[16:]] == 1):
            result["inventory"] += 1
        else:
            errors.append(f"{code}: missing, duplicate or mismatched inventory ID or instance")
    for label, (path, base) in REGISTRIES.items():
        lines = tables[path]
        require(len(lines) == 1, f"Expected one {label} refs patch")
        parts = lines[0].split(",")
        require(parts[:2] == ["refs=1", str(base)] and len(parts) > 2,
                f"Unsupported {label} refs header")
        refs, by_file = Counter(), Counter()
        for token in parts[2:]:
            require(len(token) == 64, f"Malformed reference in {label}")
            ref = bytes.fromhex(token)
            require(len(ref) == 32, f"Malformed reference in {label}")
            refs[ref] += 1
            by_file[ref[:16]] += 1
        result[label] = 0
        for code, _, ref in sorted(roots):
            if refs[ref] == by_file[ref[:16]] == 1:
                result[label] += 1
            else:
                errors.append(f"{code}: missing, duplicate or wrong file/instance in {label} registry")
    return result


def lineart(data, width, height):
    """Infer direction from the thickness of the two ends of a BC3 silhouette."""
    require((width, height) == (256, 64) and len(data) == width * height, "Expected 256x64 BC3")
    counts = [0] * width
    for index in range(0, len(data), 16):
        a, b = data[index:index + 2]
        div = 7 if a > b else 5
        palette = [a, b] + [((div-i)*a + i*b) // div for i in range(1, div)]
        if a <= b:
            palette += [0, 255]
        bits = int.from_bytes(data[index+2:index+8], "little")
        x = index // 16 % (width // 4) * 4
        for px in range(16):
            if palette[bits & 7] >= 128:
                counts[x + px % 4] += 1
            bits >>= 3
    active = [i for i, v in enumerate(counts) if v]
    require(len(active) >= width // 3, "Line art empty or too narrow to classify")
    span = counts[active[0]:active[-1] + 1]
    n = max(4, len(span) // 12)
    left = statistics.median(span[2:2+n])
    right = statistics.median(span[-2-n:-2])
    direction = "unknown"
    if min(left, right) > 0 and max(left, right) >= min(left, right)*1.35:
        direction = "left" if left < right else "right"
    return dict(estimated_muzzle=direction, left_px=left, right_px=right,
                occupied_x=[active[0], active[-1]])


def guid(b, offset):
    return str(uuid.UUID(bytes_le=bytes(b[offset:offset+16])))


def outer_faces(points, indices, grid=32, optical_normals=None):
    """Frontmost triangle winding from both ends of all three axes, independent of vertex normals."""
    require(len(indices) >= 3 and len(indices) % 3 == 0, "Invalid triangle list")
    cols = list(zip(*points))
    require(len(cols) == 3 and all(math.isfinite(v) for col in cols for v in col),
            "Non-finite or unsupported mesh positions")
    # Fit axes separately so slender models are still sampled across their width.
    coords = []
    for col in cols:
        lo, hi = min(col), max(col)
        scale = grid / (hi - lo) if hi > lo else 0
        coords.append([(value - lo)*scale for value in col])
    views, paired = [], []
    for axis in range(3):
        x, y, z = coords[axis-2], coords[axis-1], coords[axis]
        high, low = [-math.inf]*(grid*grid), [math.inf]*(grid*grid)
        front, back = [False]*(grid*grid), [False]*(grid*grid)
        for a, b, c in zip(*[iter(indices)]*3):
            # Pixel centres are slightly off the diagonals of regular quads.
            left = math.ceil(min(x[a], x[b], x[c]) - .47)
            right = math.floor(max(x[a], x[b], x[c]) - .47)
            if right < left:
                continue
            bottom = math.ceil(min(y[a], y[b], y[c]) - .51)
            top = math.floor(max(y[a], y[b], y[c]) - .51)
            if top < bottom:
                continue
            dx, dy = x[b]-x[a], y[b]-y[a]
            ex, ey = x[c]-x[a], y[c]-y[a]
            area = dx*ey - ex*dy
            if abs(area) < 1e-10:
                continue
            for row in range(bottom, top+1):
                v = row + .51 - y[a]
                for col in range(left, right+1):
                    u = col + .47 - x[a]
                    f, g = (u*ey - ex*v)/area, (dx*v - u*dy)/area
                    if f < 0 or g < 0 or f + g > 1:
                        continue
                    depth = z[a] + f*(z[b]-z[a]) + g*(z[c]-z[a])
                    k = row*grid + col
                    if depth > high[k]:
                        high[k], front[k] = depth, area > 0
                    if depth < low[k]:
                        low[k], back[k] = depth, area < 0
        count = len(high) - high.count(-math.inf)
        if count >= 16:
            views.extend([sum(front)/count, sum(back)/count])
            if optical_normals is not None:
                # Thin optical surfaces have no side wall. Test only rays that
                # cross spatially separated surfaces, in both directions.
                both = [i for i in range(len(high)) if high[i] - low[i] > 1e-5]
                correct = sum(front[i] and back[i] for i in both)
                paired.append(dict(axis=axis, covered=count, paired=len(both), outward=correct))
    result = dict(views=len(views), front_percent=round(100*statistics.mean(views), 2) if views else None)
    if optical_normals is not None:
        # The effective viewing axis is the one with the largest summed
        # projected area in object space, independent of the normalized grid.
        projected, alignment = [0., 0., 0.], []
        for a, b, c in zip(*[iter(indices)]*3):
            u = [points[b][k] - points[a][k] for k in range(3)]
            v = [points[c][k] - points[a][k] for k in range(3)]
            normal = [u[k-2]*v[k-1] - u[k-1]*v[k-2] for k in range(3)]
            authored = [sum(optical_normals[i][k] for i in (a, b, c)) for k in range(3)]
            for k, value in enumerate(normal):
                projected[k] += abs(value)
            denom = math.hypot(*normal) * math.hypot(*authored)
            alignment.append(sum(x*y for x,y in zip(normal, authored))/denom if denom else -1.)
        axis = max(range(3), key=projected.__getitem__)
        sample = next((q for q in paired if q["axis"] == axis), None)
        require(all(math.isfinite(x) for x in alignment), "Non-finite glass normals")
        state = "inconclusive"
        if sample and sample["paired"] >= max(16, sample["covered"]*.65):
            outward = sample["outward"]/sample["paired"]
            if outward >= .98 and min(alignment) > 0:
                state = "outward"
            elif outward < .2 or max(alignment) < 0:
                state = "inverted"
        result["glass"] = dict(status=state, axis=axis, sample=sample,
                               min_normal_dot=round(min(alignment), 5))
    return result


def sections(header, off, size, data=None, orientation=False):
    """Read the 304-byte sections used by these BF1 weapon MeshSets."""
    fmt, ib, vb = struct.unpack_from("<III", header, off+0x54)
    require(fmt in (33, 46) and ib > 0 and vb > 0 and size >= ib+vb, "Bad LOD stream size/format")
    count, start = struct.unpack_from("<IQ", header, off+8)
    require(0 < count <= 256 and 0 < start <= len(header)-304*count, "Invalid section table")
    width = 2 if fmt == 33 else 4
    rows = []
    for j in range(count):
        addr = start + 304*j
        tris, base, pos, verts = struct.unpack_from("<IIII", header, addr+32)
        stride = header[addr+140]
        require(pos + stride*verts <= vb and (base + 3*tris)*width <= ib,
                f"Section {j} outside buffers")
        if tris:
            require(stride and verts and (width == 4 or verts <= 65536),
                    f"Section {j} vertex count/stride incompatible with index format")
        row = dict(vertices=verts, triangles=tris, stride=stride)
        if data is not None and tris:
            idx = array.array("H" if width == 2 else "I")
            idx.frombytes(data[vb+base*width:vb+(base+3*tris)*width])
            if sys.byteorder != "little":
                idx.byteswap()
            require(len(idx) == 3*tris and max(idx) < verts, f"Section {j} index out of range")
            if orientation and stride in (28, 36, 40) and tris > 1:
                # The supported BF1 weapon display layouts start with a half4 position.
                vertices = [struct.unpack_from("<3e", data, pos+stride*i) for i in range(verts)]
                label = struct.unpack_from("<Q", header, addr+16)[0]
                optics = None
                if stride == 28 and 0 < label < len(header) and header[label:label+6] == b"Glass\0":
                    optics = [struct.unpack_from("<3e", data, pos+stride*i+8) for i in range(verts)]
                row["winding"] = outer_faces(vertices, idx, optical_normals=optics)
        rows.append(row)
    return dict(index_bits=width*8, sections=rows)


def mesh(name, header, chunks, read, check_indices, orientation=False):
    def text(off):
        return string_at(header, struct.unpack_from("<Q", header, off)[0])

    def identity(off, expected):
        full = text(off)
        require(full.lower() == expected and text(off+8) == full.rsplit("/", 1)[-1],
                f"Mesh name mismatch for {expected}")
        require(struct.unpack_from("<I", header, off+16)[0] == h32(expected),
                f"Mesh hash mismatch for {expected}")
        return full

    identity(0x58, name)
    lods = []
    for level, off in enumerate(struct.unpack_from("<7Q", header, 0x20)):
        if not off:
            continue
        require(level == len(lods) and off + 0x9c <= len(header), "Bad LOD directory")
        lod = identity(off+0x88, f"{name}_lod{level}")
        require(text(off+0x80) == "Mesh:" + lod, "LOD label mismatch")
        cid = guid(header, off+0x64)
        chunk = chunks.get(cid)
        require(chunk and chunk["h32"] == h32(name), f"Missing or foreign LOD {level} chunk {cid}")
        data = read(chunk) if check_indices or orientation else None
        info = sections(header, off, chunk["size"], data, orientation)
        lods.append(dict(level=level, chunk=cid, **info))
    require(lods, "No streamed LOD")
    return lods


def exported_slots(data):
    """Follow the mesh's internal Materials pointers in array order, not export order."""
    entries = list(objects(data, material_arrays=True))
    order = entries[0][2].get("Materials")
    require(order, "No supported mesh material slots")
    result = []
    for index in order:
        require(0 < index < len(entries), "Null, external or invalid material in mesh")
        kind, ptr, _ = entries[index]
        require(kind == "MeshMaterial" and ptr and ptr[16:] != bytes(16), "Missing material export")
        result.append(ptr)
    return tuple(result)


def match_slots(name, expected, actual):
    require(len(actual) == len(expected), f"{name}: variation material count differs from mesh")
    return [f"{name}: material slot {i} does not reference the expected file/instance"
            for i, (left, right) in enumerate(zip(expected, actual)) if left != right]


def check_variations(meshes, roots, ebx, read, errors, warnings):
    expected, covered, instances = {}, set(), {}
    total = slots = other = 0
    for name in meshes:
        try:
            key = roots[name]
            require(key and key not in instances, "Duplicate or missing mesh export")
            instances[key] = name
            expected[key] = exported_slots(read(ebx[name]))
        except ERRORS as exc:
            errors.append(f"{name}: {exc}")
    for db, row in ebx.items():
        if not db.endswith("/meshvariationdb_win32"):
            continue
        try:
            kind, _, fields = next(objects(read(row), material_arrays=True))
            require(kind == "MeshVariationDatabase", "Unknown variation database")
            for key, variation, refs in fields["Entries"]:
                if key not in instances:
                    require(not any(key[:16] == m[:16] for m in instances), "Wrong mesh instance")
                    other += 1
                    continue
                name = instances[key]
                if key not in expected:
                    continue
                problems = match_slots(name, expected[key], refs)
                errors.extend(problems)
                total += 1
                slots += len(refs)
                if not variation:
                    covered.add(key)
        except ERRORS as exc:
            errors.append(f"{db}: {exc}")
    if not total:
        errors.append("No supported private mesh variation entries")
    if other:
        warnings.append(f"Skipped {other} entries for non-private meshes; verify in the merged game data")
    for key in sorted(set(instances) - covered):
        errors.append(f"{instances[key]}: no private default mesh variation")
    return dict(default_meshes=len(covered), entries=total, slots=slots, other_meshes=other)


def audit(path, opts):
    summary, records = scan(path, verify=True, layout=True)
    errors = []
    resources, chunks, rids, fields, roots, ebx = {}, {}, {}, {}, {}, {}
    meshes, textures, icons, warnings = {}, {}, {}, []
    unlock_roots = {}
    owned = [r for r in records if r["index"] >= 0 and not r["handler"]]
    orientation = getattr(opts, "face_orientation", False)
    report = dict(file=path.name, title=summary["title"], version=summary["version"],
                  sha256=summary["sha256"], index_buffers_checked=opts.indices or orientation,
                  meshes=meshes, textures=textures, icons=icons, warnings=warnings, errors=errors)

    with path.open("rb") as stream:
        def read(r):
            return payload(stream, r)

        for row in owned:
            kind, name = row["kind"], row["name"]
            if kind not in ("res", "chunk", "ebx"):
                continue
            mapping = {"res": resources, "chunk": chunks, "ebx": fields}[kind]
            if name in mapping:
                errors.append(f"Duplicate {kind} {name}")
            if kind == "ebx":
                try:
                    data = read(row)
                    root_type, roots[name], fields[name] = next(objects(data, unlock_fields=opts.unlock_registry))
                    if opts.unlock_registry and (root_type in UNLOCK_TYPES or "DebugUnlockId" in fields[name]):
                        unlock_roots[name] = (roots[name], fields[name])
                    ebx[name] = row
                except ERRORS as exc:
                    errors.append(f"{name} EBX: {exc}")
            else:
                mapping[name] = row
        for name, row in resources.items():
            if row["type"] not in (MESH, TEX):
                continue
            rid = row["rid"]
            if not rid & 1:
                errors.append(f"{name} untagged private RID {rid:#x}")
            if rid in rids:
                errors.append(f"{name} duplicates RID of {rids[rid]}")
            rids[rid] = name
            try:
                root = fields.get(name, {})
                is_mesh = row["type"] == MESH
                key = "MeshSetResource" if is_mesh else "Resource"
                require(root.get(key) == rid, f"Missing EBX or mismatched {key}")
                require(root.get("Name", "").lower() == name, "EBX name mismatch")
                header = read(row)
                if is_mesh:
                    require(root.get("NameHash") == h32(name), "EBX NameHash mismatch")
                    meshes[name] = mesh(name, header, chunks, read, opts.indices, orientation)
                    if orientation:
                        for lod in meshes[name]:
                            sampled = [s for s in lod["sections"] if "winding" in s]
                            target = f"{name} LOD {lod['level']}"
                            if not sampled:
                                warnings.append(f"{target}: no supported display section for winding")
                            for section in sampled:
                                score = section["winding"]
                                value = score["front_percent"]
                                glass = score.get("glass")
                                if glass and glass["status"] == "inverted":
                                    errors.append(f"{target}: inverted lens surfaces or normals")
                                elif glass and glass["status"] == "outward" and any(
                                        "glass" not in other["winding"] for other in sampled):
                                    # Only a paired pass on a separately checked housing.
                                    continue
                                elif value is None:
                                    warnings.append(f"{target}: insufficient triangle coverage, inspect in pose")
                                elif score["views"] < 6 or 20 <= value < 80:
                                    warnings.append(f"{target}: winding inconclusive ({value}% front), inspect in pose")
                                elif value < 20:
                                    errors.append(f"{target}: likely inverted winding ({value}% front)")
                else:
                    w, h = struct.unpack_from("<HH", header, 18)
                    cid = guid(header, 28)
                    chunk = chunks.get(cid)
                    length, tag = struct.unpack_from("<II", header, 104)
                    require(chunk and tag == chunk["h32"] == h32(name) and length == chunk["size"],
                            "Texture chunk, hash or size mismatch")
                    require(w and h and header[26], "Invalid texture dimensions or mip count")
                    textures[name] = dict(size=[w, h], mips=header[26], chunk=cid)
                    if "/lineart/" in name:
                        require(struct.unpack_from("<I", header, 12)[0] == 60, "Expected BC3 line art")
                        icons[name] = info = lineart(read(chunk), w, h)
                        if info["estimated_muzzle"] == "unknown":
                            warnings.append(f"{name} direction inconclusive, inspect silhouette")
                        if opts.expect_muzzle and info["estimated_muzzle"] != opts.expect_muzzle:
                            errors.append(f"{name} cannot confirm muzzle {opts.expect_muzzle}")
            except ERRORS as exc:
                errors.append(f"{name}: {exc}")
        for name, root in fields.items():
            if "MeshSetResource" in root and rids.get(root["MeshSetResource"]) != name:
                errors.append(f"{name} has no matching private MeshSet")
        if opts.material_slots:
            report["material_check"] = check_variations(meshes, roots, ebx, read, errors, warnings)
        if opts.unlock_registry:
            try:
                tables = read_unlock_tables(stream, records)
                report["unlock_check"] = check_unlocks(unlock_roots, tables, errors)
            except ERRORS as exc:
                errors.append(f"Unlock registration: {exc}")
        if opts.remote_audio or opts.magazine is not None or opts.open_bolt:
            slots, capacities, unlocks, bolt_flags = 0, [], [], []
            for name, row in ebx.items():
                if not (name.endswith("/weapon") or "/u_sp4_" in name):
                    if not name.startswith("gameplay/gadgets/melee/"):
                        continue
                    data = read(row)
                    if b"MeleeWeaponData\0" not in data or b"SoldierWeaponBlueprint\0" not in data:
                        continue
                fire = roots.get(name.rsplit("/", 1)[0] + "/audio/fire_spc")
                for index, (kind, _, item) in enumerate(objects(read(row))):
                    if kind == "SoldierWeaponUnlockAsset":
                        unlocks.append(item.get("WeaponData.MagCapacity"))
                    if kind == "FiringFunctionData":
                        capacities.append(item.get("Ammo.MagazineCapacity"))
                        bolt_flags.append(item.get("FireLogic.ClosedBolt"))
                    if kind in ("FiringFunctionData", "WeaponSoundModifier"):
                        slots += 1
                        if opts.remote_audio and (not fire or item.get("Sound") != fire
                                                  or item.get("SoundRemotePlayer") != fire):
                            errors.append(f"{name}[{index}] Sound / SoundRemotePlayer mismatch")
            if opts.remote_audio and not slots:
                errors.append("No supported firing entries")
            if opts.magazine is not None and (not capacities or not unlocks
                    or any(n != opts.magazine for n in capacities + unlocks)):
                errors.append(f"Expected a uniform {opts.magazine}-round magazine, check all firing and unlock entries")
            if opts.open_bolt and (not bolt_flags or any(flag != 0 for flag in bolt_flags)):
                errors.append("Expected ClosedBolt=0 on every firing entry")
            report.update(sound_slots=slots, firing_capacities=capacities,
                          unlock_capacities=unlocks, closed_bolt=bolt_flags)
        for name in meshes:
            if not name.endswith("/mesh3p"):
                continue
            directory = name[:-6]
            if directory + "mesh1p" not in meshes:
                errors.append(f"{name} has no paired mesh1p")
            if opts.lods is not None and len(meshes[name]) != opts.lods:
                errors.append(f"{name} expected {opts.lods} world LODs")
            for key in ("wcol", "wnrm"):
                tex = directory + key
                if opts.world_textures or tex in textures:
                    try:
                        require(tex in textures, f"Missing {key}")
                        data = read(ebx[name])
                        count = struct.unpack_from("<I", data, 12)[0]
                        require(any(data[p:p+32] == roots[tex] for p in range(64, 64+32*count, 32)),
                                f"World mesh does not import {key}")
                    except ERRORS as exc:
                        errors.append(f"{name}: {exc}")
    if not any(n.endswith("/mesh3p") for n in meshes):
        errors.append("No supported private mesh3p")
    if opts.expect_muzzle and not icons:
        errors.append("No supported weapon line art")
    report.update(private_ids=len(rids), ebx_roots=len(fields))
    return report, rids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="Private BF1 weapon packages in one profile")
    parser.add_argument("--indices", action="store_true", help="Also decompress mesh chunks and check every index")
    parser.add_argument("--face-orientation", action="store_true", help="Check indices and sample frontmost winding of BF1 half4 weapon shells from six directions")
    parser.add_argument("--material-slots", action="store_true", help="Compare private default variation slots with mesh Materials in declared order")
    parser.add_argument("--unlock-registry", action="store_true", help="Match private unlock IDs to inventory and both BF1 Weapon Base registry patches")
    parser.add_argument("--expect-muzzle", choices=["left", "right"], help="Require clear BC3 end-thickness estimate")
    parser.add_argument("--lods", type=int, choices=range(1, 8), help="Expected number of main mesh3p LODs")
    parser.add_argument("--world-textures", action="store_true", help="Require the wcol/wnrm split-atlas convention")
    parser.add_argument("--remote-audio", action="store_true", help="Require local and remote Sound to point to private audio/fire_spc")
    parser.add_argument("--magazine", type=int, help="Single-capacity only: check all firing entries and u_sp4_ unlocks")
    parser.add_argument("--open-bolt", action="store_true", help="Require ClosedBolt=0 on every firing entry")
    args = parser.parse_args()
    reports, owners = [], {}
    try:
        for path in args.files:
            report, ids = audit(path, args)
            reports.append(report)
            for rid, name in ids.items():
                if rid in owners:
                    report["errors"].append(f"Shared private RID {rid:#x} in {owners[rid]} and {name}")
                owners[rid] = f"{path.name} {name}"
    except (OSError, *ERRORS) as exc:
        print(f"Audit failed: {ascii(str(exc))}", file=sys.stderr)
        return 2
    print(json.dumps({"packages": reports}, ensure_ascii=True, indent=2))
    return int(any(r["errors"] for r in reports))


if __name__ == "__main__":
    raise SystemExit(main())
