"""Package a local 64-bit Frosty build and the tracked skill. Never upload or install it."""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[3]
VERSION = "0.3-lab3"
DLL = "BF1WeaponBase.dll"
ARCHIVE = f"bf1-weapon-base-{VERSION}-with-skill.zip"
SKILL = "skills/bf1-weapon-mod"
FILES = (
    "README.md",
    "plugin/BF1WeaponBase/README.md",
    "plugin/BF1WeaponBase/CHANGELOG.md",
    "plugin/BF1WeaponBase/REGISTRATION.md",
    f"{SKILL}/SKILL.md",
    f"{SKILL}/agents/openai.yaml",
    *(f"{SKILL}/references/{name}.md" for name in
      ("ak50-jak12", "animation", "assets", "capacity", "complete-build", "hd2-weapon", "menu", "pitfalls", "release",
       "reload-and-parts", "step-by-step", "task-card", "third-person-audio", "todo", "weapon-link",
       "world-qa")),
    *(f"{SKILL}/scripts/{name}.py" for name in
      ("audio_ebx", "audit_ant", "audit_engine", "audit_fbmod", "audit_gate", "audit_motion", "audit_reload",
       "audit_world", "bf1_payload", "locate_fbmods", "weapon_checks", "weapon_job", "weapon_plan")),
)


def validate_dll(data: bytes) -> None:
    if len(data) < 64 or not data.startswith(b"MZ"):
        raise ValueError("Expected a Windows DLL")
    pe = struct.unpack_from("<I", data, 60)[0]
    if data[pe:pe+6] != b"PE\0\0\x64\x86" or not struct.unpack_from("<H", data, pe+22)[0] & 0x2000:
        raise ValueError("Expected a 64-bit DLL")
    for marker in (b"BSJB", b"bf1 weapon base", b"cainiao524", VERSION.encode(), DLL.encode()):
        if marker not in data:
            raise ValueError(f"Missing assembly metadata: {marker!r}")


def collect(dll: Path) -> dict[str, bytes]:
    if dll.name != DLL:
        raise ValueError(f"Expected {DLL}")
    binary = dll.read_bytes()
    validate_dll(binary)
    files = {f"1-Plugin/{DLL}": binary}
    for name in FILES:
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or redirected release input: {name}")
        files[name] = path.read_bytes()
    for path in ("plugin/BF1WeaponBase/build.ps1", "plugin/BF1WeaponBase/templates.json",
                 "plugin/BF1WeaponBase/src", "plugin/BF1WeaponBase/tools"):
        relative = path.split("/", 2)[-1]
        url = f"https://github.com/cainiao524/bf1-weapon-base/blob/{VERSION}/" + path
        for name in ("plugin/BF1WeaponBase/README.md", "plugin/BF1WeaponBase/REGISTRATION.md"):
            files[name] = files[name].replace(("](" + relative).encode(), ("](" + url).encode())
        files["README.md"] = files["README.md"].replace(("](" + path).encode(), ("](" + url).encode())
    return files


def package(dll: Path, dest: Path) -> None:
    files = collect(dll)
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise FileExistsError("Use an empty release directory")
    with ZipFile(dest / ARCHIVE, "x") as archive:
        for name, payload in sorted(files.items()):
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
    with ZipFile(dest / ARCHIVE) as archive:
        if archive.testzip() is not None or sorted(archive.namelist()) != sorted(files):
            raise ValueError("Bad ZIP contents")
        for name, payload in files.items():
            if archive.read(name) != payload:
                raise ValueError(f"ZIP mismatch: {name}")
    (dest / DLL).write_bytes(files[f"1-Plugin/{DLL}"])
    lines = [hashlib.sha256((dest / n).read_bytes()).hexdigest() + "  " + n + "\n"
             for n in (DLL, ARCHIVE)]
    (dest / "SHA256SUMS.txt").write_text("".join(lines), encoding="ascii", newline="\n")
    print("".join(lines), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dll", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.dll, args.output)
