"""Build and inspect the animation registration that bf1 weapon base reads.

pack  registration.txt stream.ant out.bin   text + one zero byte + deflate(clips)
show  out.bin                               list fields and clips, and check that every key has its clip
"""
import argparse
import struct
import sys
import uuid
import zlib

GID = {0xE614683A: 152, 0x13FC15F6: 88, 0xF8FF03E3: 200, 0x5554E672: 184}
KIND = {0xE614683A: "RAW", 0x13FC15F6: "FRAM", 0xF8FF03E3: "DCT", 0x5554E672: "CURV"}
SINGLE = {"format", "name", "template", "root", "preview", "class", "rounds", "exempt"}
PREFIX = ("clip.", "alt.", "use.", "loop.", "warp.", "tag.", "mute.", "copy.", "pick.", "stage.", "ammo.")


def u32(data, at):
    return struct.unpack_from(">I", data, at)[0]


def clips(stream):
    """{key as written in the registration: (codec, record bytes)}"""
    if stream[28:36] != b"GD.STRMb" or stream[44:52] != b"GD.REFLb" or u32(stream, 36) != len(stream) - 28:
        raise ValueError("not a first-person clip stream")
    at, out = 44 + u32(stream, 52), {}
    while at < len(stream):
        size = u32(stream, at + 8)
        record = stream[at:at + size]
        if record[:8] != b"GD.DATAb" or len(record) != size or size < 208:
            raise ValueError(f"bad record at {at}")
        kind = u32(record, 36)
        if kind not in GID:
            raise ValueError(f"unsupported clip type 0x{kind:08x}")
        key = uuid.UUID(bytes=record[GID[kind]:GID[kind] + 16]).bytes_le
        if key in out:
            raise ValueError("two clips share a key")
        out[key] = (KIND[kind], record)
        at += size
    return out


def fields(text):
    out = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {number}: expected name=value")
        name, value = (x.strip() for x in line.split("=", 1))
        if name not in SINGLE and not name.startswith(PREFIX):
            raise ValueError(f"line {number}: unknown field {name}")
        if name == "exempt" and not value:
            raise ValueError(f"line {number}: empty exempt")
        if name in out:
            raise ValueError(f"line {number}: {name} appears twice")
        out[name] = value
    for need in ("name", "template", "root"):
        if need not in out:
            raise ValueError(f"missing field {need}")
    if len(bytes.fromhex(out["root"])) != 16:
        raise ValueError("root must be 32 hex digits")
    return out


def check(data, found):
    ammo = {k[5:]: v for k, v in data.items() if k.startswith("ammo.")}
    if ammo:
        bones = [b.strip() for b in ammo.pop("bones", "").split(",")]
        if len(set(bones)) != len(bones) or any(not b.startswith("Wep_") or b == "Wep_Root" for b in bones):
            raise ValueError("ammo.bones requires distinct WeaponParts names")
        if not 2 <= len(ammo) <= 16 or set(ammo) != {str(x) for x in range(len(ammo))}:
            raise ValueError("expected consecutive ammo.0 through ammo.N (1 <= N <= 15)")
        for count, label in ammo.items():
            key, _, duration = data.get("clip." + label, "").partition(",")
            if duration != "1" or len(key) != 32 or bytes.fromhex(key) not in found:
                raise ValueError(f"ammo.{count} requires clip.{label}=<32 hex digits>,1 and a pose record")
            codec = found[bytes.fromhex(key)][0]
            if codec != "RAW" and (codec != "FRAM" or "alt." + label not in data):
                raise ValueError(f"ammo.{count} needs RAW or FRAM with a RAW alternate")
    for name in data:
        if name.startswith("copy.") and "clip." + name[5:] not in data:
            raise ValueError(f"{name} has no clip.{name[5:]}")
    for name, value in data.items():
        if name.startswith(("clip.", "alt.")) and bytes.fromhex(value.split(",")[0]) not in found:
            raise ValueError(f"{name} has no clip in the stream")
        if name.startswith("alt."):
            if "clip." + name[4:] not in data:
                raise ValueError(f"{name} has no clip.{name[4:]}")
            if found[bytes.fromhex(value)][0] != "RAW":
                raise ValueError(f"{name} must be a RAW clip")
    return [n[5:] for n, v in data.items() if n.startswith("clip.")
            and found[bytes.fromhex(v.split(",")[0])][0] != "RAW" and "alt." + n[5:] not in data]


def pack(text, stream):
    if b"\0" in text.encode():
        raise ValueError("zero byte in the text")
    check(fields(text), clips(stream))
    squeeze = zlib.compressobj(9, zlib.DEFLATED, -15)
    return text.encode() + b"\0" + squeeze.compress(stream) + squeeze.flush()


def unpack(payload):
    cut = payload.index(0)
    return payload[:cut].decode(), zlib.decompress(payload[cut + 1:], -15)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pack")
    p.add_argument("text"), p.add_argument("stream"), p.add_argument("out")
    p = sub.add_parser("show")
    p.add_argument("payload")
    a = parser.parse_args()
    if a.command == "pack":
        with open(a.text, encoding="utf-8") as f, open(a.stream, "rb") as s:
            payload = pack(f.read(), s.read())
        with open(a.out, "wb") as o:
            o.write(payload)
        print(len(payload), "bytes")
        return 0
    with open(a.payload, "rb") as f:
        text, stream = unpack(f.read())
    data, found = fields(text), clips(stream)
    bare = check(data, found)
    for name, value in data.items():
        tail = ""
        if name.startswith(("clip.", "alt.")):
            kind, record = found[bytes.fromhex(value.split(",")[0])]
            tail = f"   [{kind}, {len(record)} bytes]"
        print(f"{name}={value}{tail}")
    if bare:
        print("warning: MP_Giant, MP_Alps, MP_Blitz and MP_London may not hold", ", ".join(bare), "- add alt. clips", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
