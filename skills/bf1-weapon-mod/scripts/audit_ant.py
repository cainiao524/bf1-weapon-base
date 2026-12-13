#!/usr/bin/env python3
"""Read one unpacked BF1 independent ANT stream and print a JSON audit.

Usage: python -B audit_ant.py new.chunk [--baseline old.chunk]
       [--routes routes.csv] [--expect-maps 32]

No game discovery, payload writes, decompression, or network access. This checks
the observed standalone layout, not map banks. Clip keys are 16-byte tokens.
The CSV spelling matches map-header bytes rendered as UUID text. In the chunk,
the first three UUID fields use little-endian byte order.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import uuid

# Observed BF1 record types. The last pair give clip-key and name-array offsets.
TYPES = {
    0xE614683A: (b"RAW ", 152, 128),
    0x13FC15F6: (b"FRAM", 88, 64),
    0xF8FF03E3: (b"DCT ", 200, 176),
    0x5554E672: (b"CURV", 184, 128),
    0xF7754A75: (b"VBR ", 120, 96),
}
# Bytes per element at array headers starting at +48, spaced by 16 bytes.
# DCT, CURV and VBR checks validate storage only, not decoded animation values.
WIDTHS = {
    "RAW": (2, 2, 2, 4, 4, 1),
    "FRAM": (4, 1),
    "DCT": (1, 1, 2, 2, 2, 2, 2, 2, 1),
    "CURV": (2, 1, 2, 4, 1, 1, 4, 4),
    "VBR": (1, 2, 4, 1),
}
MIN_BODY = {"RAW": 185, "FRAM": 116, "DCT": 235, "CURV": 210, "VBR": 206}
LIMIT = 64 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def u(data, off):
    return struct.unpack_from(">I", data, off)[0]


def pointer(data, off):
    return 16 + struct.unpack_from(">Q", data, off)[0]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(data, off):
    value = uuid.UUID(bytes_le=bytes(data[off:off + 16]))
    require(value.int != 0, f"null key at record offset {off}")
    return str(value)


def floats(data):
    for (value,) in struct.iter_unpack(">f", data):
        require(math.isfinite(value), "non-finite sample")


def parse_record(r, start):
    tag = u(r, 36)
    require(tag in TYPES, f"unsupported type 0x{tag:08x}")
    codec_bytes, goff, noff = TYPES[tag]
    codec = codec_bytes.decode().strip()
    require(len(r) >= MIN_BODY[codec] + 108, "truncated record body")
    end = u(r, 12)
    desc = pointer(r, goff - 8)
    require(end % 8 == 0 and end + 4 <= len(r) and end >= 104, "bad relocation offset")
    require(end == desc + 104 and desc >= MIN_BODY[codec], "bad clip descriptor bounds")
    require(u(r, desc + 20) == 0x709EFCCA, "unexpected descriptor type")
    require(r[desc + 88:desc + 92] == codec_bytes, "type/codec mismatch")
    nfix = u(r, end)
    require(nfix <= 16 and end + 4 + 4 * nfix == len(r), "bad relocation count")
    fixes = struct.unpack_from(f">{nfix}I", r, end + 4)
    expected = [goff - 8 - 16]
    ranges = []
    arrays = {}
    for i, width in enumerate(WIDTHS[codec]):
        field = 48 + 16 * i
        n, cap = struct.unpack_from(">II", r, field)
        require(n == cap, f"array length mismatch at +{field}")
        pos = pointer(r, field + 8)
        if not n:
            require(pos == 16, f"non-null empty array at +{field}")
            continue
        stop = pos + n * width
        require(MIN_BODY[codec] <= pos < stop <= desc, f"array outside body at +{field}")
        expected.append(field - 8)
        ranges.append((pos, stop))
        arrays[field] = r[pos:stop]
    require(sorted(fixes) == sorted(expected), "relocation table mismatch")
    ranges.sort()
    require(all(x[1] <= y[0] for x, y in zip(ranges, ranges[1:])), "overlapping arrays")
    raw_name = bytes(arrays.get(noff, b""))
    require(2 <= len(raw_name) <= 1024 and raw_name[-1] == 0 and
            b"\0" not in raw_name[:-1], "bad clip name")
    name = raw_name[:-1].decode("ascii")
    last = struct.unpack_from(">H", r, desc + 100)[0]
    channels = None
    rate = 30.0
    frames = last + 1
    if codec == "RAW":
        n, sf, vec, quat, cs, cv, cq = struct.unpack_from(">I6H", r, 168)
        channels = sf + vec + quat + cs + cv + cq
        require(0 < n == u(r, 48) <= frames, "bad RAW key count")
        require(0 < channels == u(r, 64) == u(r, 80) <= 65536, "bad RAW channel count")
        require(u(r, 96) == n * (sf + 4 * (vec + quat)) and
                u(r, 112) == cs + 4 * (cv + cq), "bad RAW sample count")
        keys = struct.unpack(f">{n}H", arrays[48])
        require(keys[0] == 0 and keys[-1] == last and
                all(a < b for a, b in zip(keys, keys[1:])), "bad RAW time keys")
        order = struct.unpack(f">{channels}H", arrays[64])
        inverse = struct.unpack(f">{channels}H", arrays[80])
        require(all(v < channels and inverse[v] == i for i, v in enumerate(order)),
                "bad RAW channel permutation")
        floats(arrays.get(96, b""))
        floats(arrays.get(112, b""))
    elif codec == "FRAM":
        sf, vec, quat = struct.unpack_from(">III", r, 104)
        channels = sf + vec + quat
        require(last == 0 and channels > 0 and u(r, 48) == sf + 4 * (vec + quat),
                "bad static frame size")
        floats(arrays[48])
    elif codec == "DCT":
        channels = u(r, 48)
        require(channels and u(r, 64), "empty DCT data")
    elif codec == "VBR":
        channels = sum(struct.unpack_from(">6H", r, 180))
        require(channels and u(r, 48), "empty VBR data")
    else:
        rate, q, v, s = struct.unpack_from(">fHHH", r, 200)
        require(math.isfinite(rate) and 0 < rate < 10000, "bad curve rate")
        channels = q + v + s
        frames = last
        require(frames and channels and u(r, 96), "empty curve data")
    # Controller timings are external to this stream. A stored static pose
    # can still have a one-tick controller. Route ticks are reported separately.
    return {
        "name": name, "offset": start, "bytes": len(r), "codec": codec,
        "clip_key": key(r, goff), "clip_storage_hex": r[goff:goff + 16].hex(),
        "channel_key": key(r, desc + 72), "channels": channels,
        "animation_id_hex": r[desc + 92:desc + 96].hex(),
        "duration_field": last, "nominal_frames": frames,
        "rate_hz": rate, "rate_source": "stored" if codec == "CURV" else "assumed",
        "nominal_span_seconds": round((frames - 1) / rate, 6),
        "record_sha256": sha(r),
    }


def audit(data):
    require(72 <= len(data) <= LIMIT, "expected a 72-byte to 64-MiB unpacked chunk")
    require(struct.unpack_from(">3I", data) == (0, 24, 0),
            "expected standalone ANT header, not a map RES or compressed payload")
    count = u(data, 12)
    require(count == u(data, 16) and count <= 16384, "bad stream counts")
    require(data[28:36] == b"GD.STRMb" and u(data, 36) == len(data) - 28,
            "bad GD.STRMb length or marker")
    require(data[44:52] == b"GD.REFLb", "missing GD.REFLb")
    first = 44 + u(data, 52)
    require(72 <= first <= len(data) and first % 4 == 0, "bad reflection length")
    refl = data[44:first]
    rel = u(refl, 12)
    require(24 <= rel <= len(refl) - 4 and rel + 4 + 4 * u(refl, rel) == len(refl),
            "invalid reflection relocation extent")
    view = memoryview(data)
    pos = first
    records, seen = [], set()
    for index in range(count):
        where = f"record {index} at {pos}"
        require(pos + 48 <= len(data) and data[pos:pos + 8] == b"GD.DATAb",
                where + ": missing GD.DATAb")
        size = u(data, pos + 8)
        require(48 <= size <= len(data) - pos and size % 4 == 0, where + ": bad length")
        try:
            item = parse_record(view[pos:pos + size], pos)
        except (ValueError, struct.error) as exc:
            raise ValueError(f"{where}: {exc}") from exc
        require(item["clip_key"] not in seen, where + ": duplicate clip key")
        seen.add(item["clip_key"])
        records.append(item)
        pos += size
    require(pos == len(data), "unclaimed data after final record")
    largest = max((r["bytes"] for r in records), default=0)
    capacity = u(data, 40)
    require(capacity >= largest, f"capacity {capacity} below largest record {largest}")
    require(not count or u(data, 20) > 0, "nonempty chunk with zero unpack allowance")
    warnings = []
    reference = (largest + 128) * 10 // 9
    if capacity < reference:
        warnings.append("Capacity fits the record but is below the observed stock headroom.")
    if not records:
        warnings.append("Empty animation placeholder. No clips are available.")
    return {
        "bytes": len(data), "sha256": sha(data), "reflection_sha256": sha(refl),
        "clip_count": count, "max_record_bytes": largest, "stream_capacity": capacity,
        "observed_capacity_formula": reference, "unpack_allowance": u(data, 20),
        "warnings": warnings, "clips": records,
    }


def by_key(report):
    return {c["clip_key"]: c for c in report["clips"]}


def compare(report, original):
    now, old = by_key(report), by_key(original)
    require(now.keys() == old.keys(), f"baseline clip keys differ: "
            f"missing={sorted(old.keys() - now.keys())[:4]} added={sorted(now.keys() - old.keys())[:4]}")
    changed = []
    for k, value in now.items():
        for field in ("name", "channel_key", "channels", "animation_id_hex", "duration_field",
                      "nominal_frames", "rate_hz"):
            require(value[field] == old[k][field], f"baseline mismatch in {k}: {field}")
        if value["record_sha256"] != old[k]["record_sha256"]:
            changed.append({"clip_key": k, "name": value["name"],
                            "from": old[k]["codec"], "to": value["codec"]})
    return {
        "sha256": original["sha256"], "same_order": list(now) == list(old),
        "same_reflection": report["reflection_sha256"] == original["reflection_sha256"],
        "changed_records": len(changed), "unchanged_records": len(now) - len(changed),
        "changes": changed,
    }


def routes(report, path, expected_maps):
    clips = by_key(report)
    required = {"map", "clip_id", "clip_key", "clip_name", "channel_key", "channels", "ticks"}
    seen, ids, timings = {}, set(), {}
    require(expected_maps > 0, "--expect-maps must be positive")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        require(required <= set(rows.fieldnames or []), "missing route CSV columns")
        for row in rows:
            level = row["map"].strip()
            k = str(uuid.UUID(row["clip_key"]))
            require(level and k in clips, f"unexpected route on CSV line {rows.line_num}")
            item = clips[k]
            pair = (level, int(row["clip_id"], 0))
            keys = seen.setdefault(level, set())
            require(k not in keys and pair not in ids and pair[1] > 0,
                    f"duplicate key or invalid local ID at {level}: {k}")
            keys.add(k)
            ids.add(pair)
            require(item["name"] == row["clip_name"] and
                    item["channel_key"] == str(uuid.UUID(row["channel_key"])) and
                    item["channels"] == int(row["channels"]),
                    f"clip or channel mismatch at {level}: {k}")
            ticks = float(row["ticks"])
            require(math.isfinite(ticks) and ticks >= 0 and timings.setdefault(k, ticks) == ticks,
                    f"inconsistent controller timing at {level}: {k}")
    require(len(seen) == expected_maps, f"expected {expected_maps} maps, found {len(seen)}")
    require(all(group == clips.keys() for group in seen.values()), "incomplete clip coverage")
    for k, c in clips.items():
        ticks = timings[k]
        c["controller_ticks"] = ticks
        # Short two-key poses may be controlled for one tick.
        if c["nominal_frames"] > 2 and abs(ticks - 60 * c["nominal_span_seconds"]) > 0.01:
            report["warnings"].append(f"{c['name']}: controller ticks differ from nominal span.")
    return {"maps": len(seen), "matched_rows": len(ids), "map_names": sorted(seen)}


def load(path):
    require(path.is_file(), "input must be a regular file")
    with path.open("rb") as stream:
        return audit(stream.read(LIMIT + 1))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chunk", type=Path)
    parser.add_argument("--baseline", type=Path, help="unpacked, unmodified standalone chunk")
    parser.add_argument("--routes", type=Path, help="one weapon's map route CSV")
    parser.add_argument("--expect-maps", type=int, help="expected CSV map count (default 32)")
    args = parser.parse_args(argv)
    if args.expect_maps is not None and not args.routes:
        parser.error("--expect-maps requires --routes")
    try:
        result = load(args.chunk)
        if args.baseline:
            result["baseline"] = compare(result, load(args.baseline))
        if args.routes:
            result["routes"] = routes(result, args.routes, 32 if args.expect_maps is None else args.expect_maps)
        result["ok"] = True
    except (ValueError, OSError, struct.error, csv.Error, AttributeError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
