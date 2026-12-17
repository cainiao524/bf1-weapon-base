#!/usr/bin/env python3
"""Repackage the 0.4.0 author update offline; never download or publish files."""

from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import sys
import tempfile
import zipfile


SOURCE_COMMIT = "003aeff7e3569eccea7eff3c7e8688fef1ed3c8e"
RELEASE_ID = 486369211
TAG_NAME = "weapon-link-v0.4.0"
PLUGIN_ZIP = "BF1-Weapon-Link-0.4.0.zip"
COMBINED_ZIP = "BF1-Weapon-Link-0.4.0-with-Skill.zip"
COMBINED_CHECKSUM = COMBINED_ZIP + ".sha256"
DLL_NAME = "BF1WeaponLink.dll"
SOURCE_PATH = "plugin/BF1WeaponLink/src/Plugin.cs"
OLD_DLL_SHA256 = "16d19a75df8191ec99cc74421edb2eb17f8668468434bb26b91deae56f05fe11"
OLD_AUTHOR = b'[assembly: PluginAuthor("BF1-SP")]'
NEW_AUTHOR = b'[assembly: PluginAuthor("losa")]'
EXPECTED_ASSETS = {
    PLUGIN_ZIP: {
        "id": 895831970,
        "size": 23324,
        "digest": "sha256:5c03b7b738b771ddef47282112e65d8b11f5792fabb3a69c376941ffa43b4bb0",
    },
    "SHA256.txt": {
        "id": 895831966,
        "size": 176,
        "digest": "sha256:4741825547014557ce2490fcb6c7c9d0b87ce607b1b71fdc879f56082e55c365",
    },
    COMBINED_ZIP: {
        "id": 895903617,
        "size": 108803,
        "digest": "sha256:dff823930d0d5118533ed81140ce809c73bfb5f671bceb6855dd94090aceb95b",
    },
    COMBINED_CHECKSUM: {
        "id": 895903616,
        "size": 104,
        "digest": "sha256:708285438df5bb05580bc1132d281b589fe504dd1f1587f0ee2e479f4789aff7",
    },
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(value, old, new, description: str):
    require(value.count(old) == 1, f"Expected exactly one {description}")
    return value.replace(old, new, 1)


def git_bytes(repo: Path, *arguments: str) -> bytes:
    # Disable all transports, including any attempted partial-clone lazy fetch.
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    result = subprocess.run(
        ["git", "--no-pager", "-c", "protocol.allow=never", "-C", str(repo), *arguments],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False,
    )
    require(result.returncode == 0,
            "Local Git read failed: " + result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def equivalent_text(left: bytes, right: bytes) -> bool:
    if left == right:
        return True
    try:
        return left.decode("utf-8").replace("\r\n", "\n") == right.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return False


def read_originals(directory: Path, release: dict) -> dict[str, bytes]:
    require(release.get("id") == RELEASE_ID, "Unexpected release ID")
    require(release.get("tag_name") == TAG_NAME, "Unexpected release tag")
    require(release.get("draft") is False and release.get("prerelease") is True,
            "Expected the existing published prerelease")
    require(release.get("immutable") is False, "The original release is immutable")
    assets = release.get("assets")
    require(isinstance(assets, list), "Release JSON has no asset list")
    require(all(isinstance(asset, dict) and isinstance(asset.get("name"), str) for asset in assets),
            "Invalid release asset metadata")
    by_name = {asset["name"]: asset for asset in assets}
    require(len(by_name) == len(assets) and set(by_name) == set(EXPECTED_ASSETS),
            "Expected exactly the original four release assets")
    originals = {}
    for name, expected in EXPECTED_ASSETS.items():
        asset = by_name[name]
        for field in ("id", "size", "digest"):
            require(asset.get(field) == expected[field], f"Original metadata changed: {name} {field}")
        data = (directory / name).read_bytes()
        require(len(data) == expected["size"], f"Original size mismatch: {name}")
        require("sha256:" + sha256(data) == expected["digest"], f"Original SHA-256 mismatch: {name}")
        originals[name] = data
    return originals


def read_archive(data: bytes, label: str):
    with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
        require(archive.testzip() is None, f"ZIP CRC failure: {label}")
        infos = archive.infolist()
        names = [info.filename for info in infos]
        require(len(names) == len(set(names)), f"Duplicate ZIP member: {label}")
        for name in names:
            path = PurePosixPath(name)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in name,
                    f"Unexpected ZIP member path: {name}")
        contents = {info.filename: archive.read(info) for info in infos}
        dlls = [info.filename for info in infos
                if not info.is_dir() and PurePosixPath(info.filename).suffix.lower() == ".dll"]
        require(len(dlls) == 1 and PurePosixPath(dlls[0]).name == DLL_NAME,
                f"Expected exactly one {DLL_NAME}: {label}")
        require(sha256(contents[dlls[0]]) == OLD_DLL_SHA256, f"Unexpected original DLL: {label}")
        return infos, contents, archive.comment, dlls[0]


def verify_source(repo: Path, infos, contents: dict[str, bytes], dll_path: str):
    resolved = git_bytes(repo, "rev-parse", "--verify", SOURCE_COMMIT + "^{commit}").decode("ascii").strip()
    require(resolved == SOURCE_COMMIT, "The required source commit is not present locally")
    require(SOURCE_PATH in contents, "The combined archive has no Plugin.cs")
    references = {}
    eol_only = []
    for info in infos:
        name = info.filename
        if info.is_dir() or name == dll_path:
            continue
        reference = git_bytes(repo, "show", SOURCE_COMMIT + ":" + name)
        references[name] = reference
        if name == SOURCE_PATH:
            authors = re.findall(rb'(?m)^\[assembly:\s*PluginAuthor\("([^"\r\n]+)"\)\]\s*$', reference)
            require(authors == [b"losa"], "Pinned source must declare exactly PluginAuthor(\"losa\")")
            expected = replace_once(contents[name], OLD_AUTHOR, NEW_AUTHOR, "original PluginAuthor declaration")
            require(equivalent_text(expected, reference), "Plugin.cs contains changes beyond the author update")
        else:
            require(equivalent_text(contents[name], reference), f"Bundled source differs from {SOURCE_COMMIT}: {name}")
            if contents[name] != reference:
                eol_only.append(name)
    return references, eol_only


def verify_new_dll(data: bytes) -> str:
    digest = sha256(data)
    require(digest != OLD_DLL_SHA256, "The supplied DLL is still the original BF1-SP binary")
    require(len(data) >= 64 and data[:2] == b"MZ", "The supplied DLL has no DOS/PE header")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    require(data[pe_offset:pe_offset + 4] == b"PE\0\0", "The supplied DLL has no PE signature")
    # Single-string custom-attribute serialization: prolog, SerString, zero named arguments.
    # The Windows build must also inspect the assembly attribute itself by reflection.
    require(b"PluginAuthorAttribute\0" in data and b"\x01\x00\x04losa\x00\x00" in data,
            "The supplied DLL lacks the serialized losa author attribute")
    require(b"\x01\x00\x06BF1-SP\x00\x00" not in data,
            "The supplied DLL still contains the original author attribute")
    return digest


def write_archive(destination: Path, original, replacements: dict[str, bytes]) -> list[str]:
    infos, contents, comment, _ = original
    require(set(replacements).issubset(contents), "Cannot add new ZIP members")
    require(all(contents[name] != data for name, data in replacements.items()),
            f"Every permitted replacement must change content: {destination.name}")
    with zipfile.ZipFile(destination, "w") as archive:
        archive.comment = comment
        for info in infos:
            archive.writestr(copy.copy(info), replacements.get(info.filename, contents[info.filename]))
    with zipfile.ZipFile(destination, "r") as archive:
        require(archive.testzip() is None, f"Repacked ZIP CRC failure: {destination.name}")
        require(archive.namelist() == [info.filename for info in infos], "ZIP member names or order changed")
        require(archive.comment == comment, "ZIP comment changed")
        changed = []
        for info in infos:
            name = info.filename
            actual = archive.read(name)
            require(actual == replacements.get(name, contents[name]), f"Unexpected ZIP content: {name}")
            if actual != contents[name]:
                changed.append(name)
        require(set(changed) == set(replacements), "Unexpected number or set of changed ZIP members")
        return changed


def make_notes(body: str, dll_hash: str, combined_hash: str) -> str:
    require(isinstance(body, str), "Release JSON has no text body")
    result = replace_once(body, OLD_DLL_SHA256, dll_hash, "DLL checksum in release notes")
    result = replace_once(result, EXPECTED_ASSETS[COMBINED_ZIP]["digest"].split(":", 1)[1],
                          combined_hash, "combined ZIP checksum in release notes")
    result = replace_once(result, "`9c2e6a1`", "`" + SOURCE_COMMIT[:8] + "`", "source commit in release notes")
    newline = "\r\n" if "\r\n" in body else "\n"
    heading = "## 0.4.0" + newline + newline
    sentence = "本次仅更新插件署名，Frosty 显示的作者现为 `losa`。" + newline + newline
    return replace_once(result, heading, heading + sentence, "0.4.0 heading in release notes")


def repackage(args) -> dict:
    original_dir = args.original_dir.resolve()
    repo = args.repo_root.resolve()
    out = args.out.resolve()
    require(out != original_dir, "Output directory must differ from the original asset directory")
    require(not out.exists() or (out.is_dir() and not any(out.iterdir())), "Output directory must be empty")
    release = json.loads(args.release_json.read_text(encoding="utf-8-sig"))
    originals = read_originals(original_dir, release)
    archives = {name: read_archive(originals[name], name) for name in (PLUGIN_ZIP, COMBINED_ZIP)}
    references, eol_only = verify_source(repo, *archives[COMBINED_ZIP][:2], archives[COMBINED_ZIP][3])
    dll = args.dll.read_bytes()
    dll_hash = verify_new_dll(dll)
    require(archives[PLUGIN_ZIP][1][archives[PLUGIN_ZIP][3]] == archives[COMBINED_ZIP][1][archives[COMBINED_ZIP][3]],
            "The original archives contain different DLLs")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".weapon-link-repackage-", dir=out.parent) as temporary:
        stage = Path(temporary)
        changes = {}
        for name, original in archives.items():
            replacements = {original[3]: dll}
            if name == COMBINED_ZIP:
                replacements[SOURCE_PATH] = references[SOURCE_PATH]
            changes[name] = write_archive(stage / name, original, replacements)
        require(len(changes[PLUGIN_ZIP]) == 1 and len(changes[COMBINED_ZIP]) == 2,
                "Expected exactly one plugin-package and two combined-package content changes")
        plugin_hash = sha256((stage / PLUGIN_ZIP).read_bytes())
        combined_hash = sha256((stage / COMBINED_ZIP).read_bytes())
        checksum = replace_once(originals["SHA256.txt"],
                                EXPECTED_ASSETS[PLUGIN_ZIP]["digest"].split(":", 1)[1].encode("ascii"),
                                plugin_hash.encode("ascii"), "plugin ZIP checksum")
        checksum = replace_once(checksum, OLD_DLL_SHA256.encode("ascii"), dll_hash.encode("ascii"), "DLL checksum")
        (stage / "SHA256.txt").write_bytes(checksum)
        combined_checksum = replace_once(originals[COMBINED_CHECKSUM],
                                         EXPECTED_ASSETS[COMBINED_ZIP]["digest"].split(":", 1)[1].encode("ascii"),
                                         combined_hash.encode("ascii"), "combined ZIP checksum")
        (stage / COMBINED_CHECKSUM).write_bytes(combined_checksum)
        (stage / "release-notes.md").write_bytes(make_notes(release.get("body"), dll_hash, combined_hash).encode("utf-8"))
        manifest = {
            "schema_version": 1,
            "source_commit": SOURCE_COMMIT,
            "plugin_author": "losa",
            "dll_sha256": dll_hash,
            "release_id": RELEASE_ID,
            "tag_name": TAG_NAME,
            "prerelease": True,
            "assets": [
                {"name": name, "sha256": sha256((stage / name).read_bytes()), "size": (stage / name).stat().st_size}
                for name in EXPECTED_ASSETS
            ],
            "expected_original_assets": [{"name": name, **expected} for name, expected in EXPECTED_ASSETS.items()],
            "archive_changes": changes,
            "source_entries_verified": len(references),
            "source_line_ending_only_differences": eol_only,
            "release_notes": "release-notes.md",
        }
        (stage / "manifest.json").write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        out.mkdir(exist_ok=True)
        require(not any(out.iterdir()), "Output directory changed during repackaging")
        # Publish the manifest last so a partial filesystem write cannot look complete.
        for name in [*EXPECTED_ASSETS, "release-notes.md", "manifest.json"]:
            (stage / name).replace(out / name)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-dir", type=Path, required=True)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--release-json", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = repackage(args)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as error:
        print(f"Repackaging failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"out": str(args.out.resolve()), "dll_sha256": manifest["dll_sha256"],
                      "assets": manifest["assets"], "archive_changes": manifest["archive_changes"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
