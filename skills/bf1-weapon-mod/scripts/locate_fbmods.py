#!/usr/bin/env python3
"""List BF1 delivery files, compare Frosty imports and show the chosen profile's order. Read only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PureWindowsPath
import struct
import sys

from audit_fbmod import digest, require, scan


def inventory(folder):
    """Use the explicitly selected directory only. Do not mix in archived builds."""
    root = folder.resolve(strict=True)
    require(root.is_dir(), f"Directory required: {root}")
    files = {}
    for p in root.iterdir():
        if p.suffix.casefold() != ".fbmod" or not p.is_file():
            continue
        require(p.resolve().parent == root, f"Linked file outside selected directory: {p}")
        key = p.name.casefold()
        require(key not in files, f"Ambiguous filename: {p.name}")
        files[key] = p
    return files


def describe(path, verify):
    if path is None:
        return None
    info, _ = scan(path, verify=verify)
    if not verify:
        with path.open("rb") as stream:
            info["sha256"] = digest(stream)
    return dict(path=str(path), title=info["title"], version=info["version"],
                bytes=info["file_bytes"], sha256=info["sha256"])


def read_pack(config, pack=None):
    """Read the BF1 manager's saved pack, without following any path in the JSON."""
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    for key in ("Games", "bf1"):
        require(isinstance(data, dict) and isinstance(data.get(key), dict),
                f"Expected Frosty manager_config.json with Games.bf1 ({key})")
        data = data[key]
    options = data.get("Options")
    selected = options.get("SelectedPack") if isinstance(options, dict) else None
    require(selected is None or isinstance(selected, str), "Invalid SelectedPack")
    name = pack if pack is not None else selected
    packs = data.get("Packs")
    require(name and isinstance(packs, dict) and isinstance(packs.get(name), str),
            "Missing BF1 pack. Check SelectedPack or supply --pack")
    configured = {}
    enabled = 0
    for item in packs[name].split("|") if packs[name] else []:
        filename, _, state = item.rpartition(":")
        key = filename.casefold()
        require(key.endswith(".fbmod") and PureWindowsPath(filename).name == filename
                and ":" not in filename and state.casefold() in ("true", "false"),
                f"Unsupported BF1 pack entry: {item}")
        require(key not in configured, f"Duplicate BF1 pack entry: {filename}")
        active = state.casefold() == "true"
        enabled += int(active)
        configured[key] = (filename, enabled if active else None)
    return dict(pack=name, selected_pack=selected, enabled=enabled), configured


def locate(output_dir, mods_dir=None, manifest=None, verify=False, all_imports=False,
           config=None, pack=None, extra_output_dir=None, require_output=False):
    require(not manifest or mods_dir, "--manifest requires --mods-dir")
    require(not all_imports or mods_dir, "--all-imports requires --mods-dir")
    require(not config or mods_dir, "--config requires --mods-dir")
    require(pack is None or config, "--pack requires --config")
    require(not require_output or config or manifest, "--require-output needs --config or --manifest")
    profile, configured = read_pack(config, pack) if config else (None, {})
    outputs = inventory(output_dir)
    for folder in extra_output_dir or ():
        extra = inventory(folder)
        common = outputs.keys() & extra.keys()
        require(not common, f"Ambiguous output names across directories: {sorted(common)}")
        outputs.update(extra)
    imported = inventory(mods_dir) if mods_dir else {}
    selected = {}
    if manifest:
        entries = json.loads(manifest.read_text(encoding="utf-8-sig"))
        require(isinstance(entries, list), "Expected a manifest array")
        for order, entry in enumerate(entries, start=1):
            require(isinstance(entry, dict) and
                    all(isinstance(entry.get(k), str) for k in ("file_name", "name", "version")),
                    f"Invalid manifest row {order}")
            raw = entry["file_name"]
            name = PureWindowsPath(raw).name
            key = name.casefold()
            require(key.endswith(".fbmod") and key not in selected,
                    f"Unexpected or duplicate manifest file: {raw}")
            selected[key] = (order, entry)

    results = []
    others = set(outputs)
    if all_imports:
        others.update(imported)
    for key in dict.fromkeys([*selected, *configured, *sorted(others)]):
        order, entry = selected.get(key, (None, None))
        filename, target = configured.get(key, (None, None))
        output = describe(outputs.get(key), verify)
        manager = describe(imported.get(key), verify)
        issues = []
        if config and manifest and order != target:
            if order is None:
                issues.append("missing_from_manifest")
            elif target is None:
                issues.append("not_enabled_in_config")
            else:
                issues.append("order_differs")
        if (entry or target) and not manager:
            issues.append("missing_import")
        if require_output and (entry or target) and not output:
            issues.append("missing_output")
        if entry:
            raw = entry["file_name"]
            # An absolute or qualified manifest entry is never followed as an input path.
            # A same-named file elsewhere is insufficient to confirm this selection.
            if manager and PureWindowsPath(raw) not in (PureWindowsPath(imported[key].name),
                                               PureWindowsPath(manager["path"])):
                issues.append("manifest_path_differs")
            if manager and (entry["name"], entry["version"]) != (manager["title"], manager["version"]):
                issues.append("manifest_metadata_differs")
        if manager and output and manager["sha256"] != output["sha256"]:
            issues.append("different_bytes")
        results.append(dict(file=entry["file_name"] if entry else filename or (outputs.get(key) or imported[key]).name,
                            order=order, manifest_version=entry["version"] if entry else None,
                            output=output, imported=manager, issues=issues))
        if config:
            results[-1].update(config_order=target, enabled=target is not None if filename else None)
    return dict(manifest=str(manifest.resolve()) if manifest else None,
                profile=profile, packed_sha1_checked=verify, files=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="Top-level delivery folder")
    parser.add_argument("--extra-output-dir", type=Path, action="append", help="Additional delivery folder (repeatable, top level only)")
    parser.add_argument("--require-output", action="store_true", help="Flag missing delivery copies of enabled or cached packages")
    parser.add_argument("--mods-dir", type=Path, help="Frosty Mods/bf1 directory")
    parser.add_argument("--manifest", type=Path, help="Selected profile's Patch/mods.json")
    parser.add_argument("--config", type=Path, help="Read Games.bf1 in Frosty manager_config.json")
    parser.add_argument("--pack", help="Compare a saved pack instead of Options.SelectedPack")
    parser.add_argument("--all-imports", action="store_true", help="Include unrelated imports from Mods/bf1")
    parser.add_argument("--verify", action="store_true", help="Also check packed payload SHA-1")
    args = parser.parse_args()
    try:
        data = locate(**vars(args))
    except (ValueError, OSError, struct.error) as exc:
        print("Locate failed: " + ascii(str(exc)), file=sys.stderr)
        return 2
    print(json.dumps(data, ensure_ascii=True, indent=2))
    return int(any(row["issues"] for row in data["files"]))


if __name__ == "__main__":
    sys.exit(main())
