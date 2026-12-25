#!/usr/bin/env python3
"""Read-only audit of local Frosty v5 BF1 packages. Python 3.10+, no SDK."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

FRONT = "levels/frontend/soldierpresentationsublevel/meshvariationdb_win32"
INVENTORY = "persistence/inventory/inventory"
ANT_TYPE = 0x51A3C853
KINDS = ("embed", "ebx", "res", "chunk", "bundle")
MAX_METADATA = 64 * 1024 * 1024
BLOCK = 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(stream, algorithm="sha256", count=None):
    h = hashlib.new(algorithm)
    left = count
    while left is None or left:
        data = stream.read(BLOCK if left is None else min(left, BLOCK))
        if not data:
            require(left is None, "Unexpected end of stream")
            break
        h.update(data)
        if left is not None:
            left -= len(data)
    return h.hexdigest()


class Cursor:
    def __init__(self, data):
        self.data = data
        self.at = 0

    def take(self, n):
        start = self.at
        self.at += n
        require(0 <= n and self.at <= len(self.data), "Truncated metadata")
        return self.data[start:self.at]

    def number(self, fmt="I"):
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def text(self):
        end = self.data.find(b"\0", self.at)
        require(end != -1, "Missing string terminator")
        return self.take(end + 1 - self.at)[:-1].decode("utf8")


def scan(path, verify=False, *, layout=False):
    size = path.stat().st_size
    with path.open("rb") as f:
        magic, version, offset, count = struct.unpack("<8sIQI", f.read(24))
        require(magic == b"FROSTY\0\1" and version == 5, "Expected Frosty v5")
        payload = offset + count * 16
        require(32 <= offset <= MAX_METADATA and count <= 1_000_000
                and payload <= size, "Out-of-bounds metadata or table")
        cur = Cursor(f.read(offset - 24))
        profile = cur.take(cur.number("B")).decode("ascii")
        require(profile.lower() == "bf1", "Expected a BF1 package")
        head = cur.number()
        title, _, _, mod_version, _, _ = [cur.text() for _ in range(6)]
        table = list(struct.iter_unpack("<QQ", f.read(count * 16)))
        require(len(table) == count, "Truncated payload table")
        for start, length in table:
            require(start + length <= size - payload, "Payload outside file")
        resources = []
        referenced = set()
        hashes = {}
        total = cur.number()
        require(total <= 1_000_000, "Unexpected resource count")
        for _ in range(total):
            code = cur.number("B")
            require(code < len(KINDS), "Unknown resource type")
            kind = KINDS[code]
            index = cur.number("i")
            require(-1 <= index < count, "Invalid payload index")
            name = cur.text().casefold()
            resource = dict(kind=kind, name=name, index=index)
            if index >= 0:
                referenced.add(index)
                sha = cur.take(20).hex()
                resource.update(sha1=sha, size=cur.number("Q"), flags=cur.number("B"),
                                handler=cur.number(), stored_bytes=table[index][1])
                if layout:
                    resource["offset"] = payload + table[index][0]
                cur.text()  # User data is deliberately omitted.
                if verify:
                    if index not in hashes:
                        pos, length = table[index]
                        f.seek(payload + pos)
                        hashes[index] = digest(f, "sha1", length)
                    require(hashes[index] == sha, f"Packed SHA-1 mismatch at index {index}")
            bundles = cur.take(4 * cur.number())
            if layout:
                resource["bundles"] = [b for b, in struct.iter_unpack("<I", bundles)]
            if kind == "res":
                resource["type"] = cur.number()
                rid = cur.number("Q")
                if layout:
                    resource["rid"] = rid
                cur.take(cur.number())
            elif kind == "chunk":
                chunk = cur.take(24)
                if layout:
                    resource["h32"] = struct.unpack_from("<I", chunk, 16)[0]
            elif kind == "bundle":
                cur.text()
                cur.take(4)
            resources.append(resource)
        require(cur.at == len(cur.data), "Unexpected metadata tail")
        data = [r for r in resources if r["index"] >= 0 and r["kind"] != "embed"]
        maps = [r for r in data if r["kind"] == "res" and r["type"] == ANT_TYPE
                and "/levels/" in "/" + r["name"] and r["name"].endswith("_win32_antstate")]
        map_ids = {r["index"] for r in maps}
        map_size = sum(table[i][1] for i in map_ids)
        names = {r["name"] for r in data if r["kind"] == "ebx"}
        summary = dict(file=path.name, title=title, version=mod_version, head=head,
                       file_bytes=size, records=total, effective_records=len(data),
                       by_kind=dict(Counter(r["kind"] for r in data)), payload_slots=count,
                       unused_payload_slots=count-len(referenced),
                       level_ant_resources=len(maps), level_ant_stored_bytes=map_size,
                       level_ant_percent=round(100 * map_size / size, 3),
                       frontend_db=FRONT in names, inventory=INVENTORY in names,
                       packed_sha1_checked=verify)
        if verify:
            f.seek(0)
            summary["sha256"] = digest(f)
        return summary, resources


def analyze(paths, verify=False, include_resources=False):
    report = {"packages": [], "overlaps": []}
    by_resource = defaultdict(list)
    for path in paths:
        summary, records = scan(path, verify)
        if include_resources:
            summary["resources"] = records
        report["packages"].append(summary)
        for r in records:
            if r["kind"] != "embed":
                by_resource[r["kind"], r["name"]].append((path.name, r.get("sha1")))
    for (kind, name), refs in sorted(by_resource.items()):
        if len(refs) < 2:
            continue
        hashes = {sha for _, sha in refs if sha is not None}
        status = ("different_payloads" if len(hashes) > 1 else
                  "shared_reference" if any(not sha for _, sha in refs) else "same_payload")
        report["overlaps"].append(dict(kind=kind, name=name, status=status,
                                       files=[file for file, _ in refs]))
    return report


def check_manifest(path, packages):
    with path.open(encoding="utf-8-sig") as f:
        mods = json.load(f)
    require(isinstance(mods, list), "Manifest must be a list")
    expected = [(p["file"], p["title"], p["version"]) for p in packages]
    actual = [(row["file_name"].replace("\\", "/").split("/")[-1], row["name"],
               row["version"]) for row in mods]
    require(actual == expected, "Manifest filenames, titles, versions or order differ")
    return "matched_names_versions_order_only"


def check_zip(path, packages):
    expected = {p["file"]: p for p in packages}
    require(len(expected) == len(packages), "Use unique package filenames")
    with zipfile.ZipFile(path) as z:
        members = [m for m in z.infolist() if m.filename.lower().endswith(".fbmod")]
        require(len(members) == len(packages), "Unexpected fbmod count in ZIP")
        for m in members:
            name = m.filename.replace("\\", "/").split("/")[-1]
            p = expected.pop(name, None)
            require(p is not None and p["file_bytes"] == m.file_size,
                    "Unknown, duplicate or resized fbmod in ZIP")
            with z.open(m) as f:
                require(digest(f) == p["sha256"], "ZIP fbmod SHA-256 mismatch")
        require(not expected, "Missing fbmod in ZIP")
        return dict(fbmods_verified=len(members),
                    other_files_not_checked=[m.filename for m in z.infolist()
                                             if not m.is_dir() and m not in members])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="Local .fbmod files in load order")
    parser.add_argument("--verify", action="store_true", help="Stream packed SHA-1 and file SHA-256")
    parser.add_argument("--list-resources", action="store_true", help="Include resource names and metadata")
    parser.add_argument("--no-map-ant", action="store_true", help="Fail if a level ANT resource is present")
    parser.add_argument("--disjoint", action="store_true", help="Require distinct non-embedded resource keys")
    parser.add_argument("--manifest", type=Path, help="Check Patch/mods.json against the given order")
    parser.add_argument("--zip", type=Path, help="Verify fbmods in a release ZIP, implies --verify")
    opts = parser.parse_args()
    try:
        report = analyze(opts.files, opts.verify or opts.zip is not None, opts.list_resources)
        if opts.manifest:
            report["manifest"] = check_manifest(opts.manifest, report["packages"])
        if opts.zip:
            report["zip"] = check_zip(opts.zip, report["packages"])
        failures = []
        if opts.no_map_ant and any(p["level_ant_resources"] for p in report["packages"]):
            failures.append("level ANT detected")
        if opts.disjoint and report["overlaps"]:
            failures.append("resource key overlap")
        report["failed_checks"] = failures
        # ASCII-safe JSON also survives redirection on Windows code pages such as CP950.
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return int(bool(failures))
    except (OSError, ValueError, struct.error, KeyError, TypeError, RuntimeError,
            zipfile.BadZipFile, NotImplementedError) as error:
        print(f"Audit failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
