"""Bounded readers for the BF1 v5 weapon-package audit. No Frosty or game needed."""
from __future__ import annotations

import struct
import zlib

from audit_fbmod import Cursor, require

# Only small mesh streams, metadata and line art are materialized.
MAX_BYTES = 64 << 20


def h32(text):
    value = 5381
    for char in text.encode("utf-8"):
        value = (value * 33 ^ char) & 0xffffffff
    return value


def lz4_block(src, size):
    """Raw LZ4 block, without a frame header. Support overlapping copies."""
    cur = Cursor(src)
    dst = bytearray()

    def length(n):
        if n == 15:
            while True:
                more = cur.number("B")
                n += more
                if more != 255:
                    break
        return n

    while cur.at < len(src):
        token = cur.number("B")
        literals = length(token >> 4)
        require(len(dst) + literals <= size, "LZ4 literal overrun")
        dst.extend(cur.take(literals))
        if cur.at == len(src):
            break
        distance = cur.number("H")
        count = length(token & 15) + 4
        require(0 < distance <= len(dst) and len(dst) + count <= size, "Bad LZ4 match")
        start = len(dst) - distance
        if count <= distance:
            dst.extend(dst[start:start + count])
        else:
            dst.extend((dst[start:] * ((count + distance - 1) // distance))[:count])
    require(len(dst) == size, "Wrong LZ4 output size")
    return dst


def payload(stream, row):
    size, packed = row["size"], row["stored_bytes"]
    require(0 < size <= MAX_BYTES and 0 < packed <= MAX_BYTES, "Payload outside audit limit")
    stream.seek(row["offset"])
    cur = Cursor(stream.read(packed))
    require(len(cur.data) == packed, "Truncated CAS")
    output = bytearray()
    while cur.at < packed:
        expected, codec, flags, low = struct.unpack(">IBBH", cur.take(8))
        require(0 < expected <= min(1 << 20, size - len(output)), "Bad CAS size")
        block = cur.take(low + ((flags & 15) << 16))
        if codec == 9:
            block = lz4_block(block, expected)
        elif codec == 2:
            inflater = zlib.decompressobj()
            block = inflater.decompress(block, expected + 1)
            require(inflater.eof and not inflater.unused_data, "Bad CAS zlib stream")
        else:
            require(codec == 0, f"Unsupported CAS codec {codec}")
        require(len(block) == expected, "Wrong CAS block length")
        output.extend(block)
    require(len(output) == size, "Wrong CAS resource length")
    return bytes(output)


def string_at(data, offset):
    require(0 <= offset < len(data), "String pointer outside resource")
    return data[offset:data.index(b"\0", offset)].decode("utf-8")


def objects(data, *, material_arrays=False, unlock_fields=False):
    """Yield selected BF1 EBX fields, following the actual class and instance tables."""
    (magic, start, size, imports, groups, exported, _, nc, nf,
     strings, pool, array_count, body) = struct.unpack_from("<4I6H3I", data)
    require(magic == 0x0fb2d1ce and start + size == len(data) and groups, "Unsupported BF1 EBX")
    fields = 64 + 32 * imports + strings
    classes = fields + nf * 16
    group = classes + nc * 16
    require(group + groups * 4 <= start and pool + body <= size, "Bad EBX tables")
    want = {h32(k): k for k in ("Name", "MeshSetResource", "Resource", "NameHash", "Sound",
                                "SoundRemotePlayer", "WeaponData", "Ammo", "MagCapacity",
                                "MagazineCapacity", "ClosedBolt", "FireLogic", "$")}
    types = {h32(k): k for k in ("FiringFunctionData", "WeaponSoundModifier", "SoldierWeaponUnlockAsset")}
    body_end = start + pool + body
    if unlock_fields:
        want.update({h32(k): k for k in ("DebugUnlockId", "Identifier")})
        types.update({h32(k): k for k in ("BFUnlockAsset", "UnlockAsset")})
    if material_arrays:
        want.update({h32(k): k for k in ("Entries", "Materials")})
        types.update({h32(k): k for k in ("MeshVariationDatabase", "MeshMaterial",
                                          "SkinnedMeshAsset", "RigidMeshAsset")})
    directory = (group + groups * 4 + 15) & ~15
    remaining = 1 << 19

    def external(ptr):
        idx = ptr & 0x7fffffff
        require(ptr >> 31 and idx < imports, "Null or invalid mesh/material import")
        return data[64 + 32 * idx:96 + 32 * idx]

    def array_rows(i, stride, member_kind, struct_name=None):
        nonlocal remaining
        if not i:
            return ()
        require(i < array_count and directory + 12 * array_count <= start, "Bad EBX array index")
        off, length, ci = struct.unpack_from("<III", data, directory + 12 * i)
        require(ci < nc and length <= remaining, "Invalid EBX array type or count")
        remaining -= length
        tag, first, count = struct.unpack_from("<IIB", data, classes + 16 * ci)
        require(tag == h32("array") and count == 1 and first < nf, "Unsupported EBX array class")
        _, encoded, ref = struct.unpack_from("<IHH", data, fields + 16 * first)
        require((encoded >> 4) & 31 == member_kind, "Unexpected EBX array element kind")
        if struct_name:
            require(ref < nc, "Invalid EBX array structure")
            tag, first, count, _, _, step = struct.unpack_from("<IIBBHH", data, classes + 16 * ref)
            schema = ("Mesh", "VariationAssetNameHash", "Materials") if stride == 12 else ("Material", "MaterialVariation")
            require(tag == h32(struct_name) and step == stride and count == len(schema)
                    and first + count <= nf, "Unsupported mesh variation structure")
            for index, field in enumerate(schema):
                tag, _, _, offset = struct.unpack_from("<IHHI", data, fields + 16 * (first + index))
                require(tag == h32(field) and offset == index * 4, "Unexpected mesh variation field")
        base = body_end + off
        require(off >= 4 and base + length * stride <= len(data)
                and struct.unpack_from("<I", data, base - 4)[0] == length, "Invalid EBX array extent")
        return range(base, base + length * stride, stride)

    def read_fields(index, base, prefix, object_kind, depth=0):
        require(index < nc and depth < 32, "Invalid EBX inheritance")
        _, begin, length = struct.unpack_from("<IIB", data, classes + index * 16)
        require(begin + length <= nf, "Bad EBX field range")
        for slot in range(begin, begin + length):
            key, raw_type, ref, offset = struct.unpack_from("<IHHI", data, fields + slot * 16)
            if key not in want:
                continue
            name = want[key]
            kind = (raw_type >> 4) & 31
            at = base + offset
            require(at <= body_end, "EBX field exceeds body")
            if name == "$":
                read_fields(ref, base, prefix, object_kind, depth + 1)
            elif material_arrays and kind == 4 and name in ("Materials", "Entries"):
                require(at + 4 <= body_end, "Truncated mesh array index")
                ai = struct.unpack_from("<I", data, at)[0]
                if name == "Materials" and object_kind in ("SkinnedMeshAsset", "RigidMeshAsset"):
                    result[name] = tuple(struct.unpack_from("<I", data, a)[0] - 1
                                         for a in array_rows(ai, 4, 3))
                if name == "Entries" and object_kind == "MeshVariationDatabase":
                    entries = []
                    for a in array_rows(ai, 12, 2, "MeshVariationDatabaseEntry"):
                        mesh, variation, mi = struct.unpack_from("<III", data, a)
                        slots = tuple(external(struct.unpack_from("<I", data, m)[0])
                                      for m in array_rows(mi, 8, 2, "MeshVariationDatabaseMaterial"))
                        entries.append((external(mesh), variation, slots))
                    result[name] = entries
            elif name in ("WeaponData", "Ammo", "FireLogic") and kind == 2:
                read_fields(ref, at, name + ".", object_kind, depth + 1)
            elif name == "ClosedBolt" and kind == 10:
                result[prefix+name] = data[at]
            elif name in ("Name", "DebugUnlockId") and kind == 7:
                require(at + 4 <= body_end, "Truncated string offset")
                pos = struct.unpack_from("<I", data, at)[0]
                if pos < pool:
                    text = string_at(data, start + pos)
                    require(pos + len(text.encode("utf8")) < pool, "String outside EBX pool")
                    result[prefix+name] = text
            elif name in ("NameHash", "MagazineCapacity", "MagCapacity", "Identifier") and kind in (15, 16):
                require(at + 4 <= body_end, "Truncated 32-bit field")
                result[prefix+name] = struct.unpack_from("<I", data, at)[0]
            elif name in ("MeshSetResource", "Resource") and kind == 23:
                result[prefix+name] = struct.unpack_from("<Q", data, at)[0]
            elif name in ("Sound", "SoundRemotePlayer") and kind == 3:
                ptr = struct.unpack_from("<I", data, at)[0]
                if ptr >> 31:
                    idx = ptr & 0x7fffffff
                    require(idx < imports, "Invalid sound import")
                    result[prefix+name] = data[64+32*idx:96+32*idx]
                else:
                    result[prefix+name] = None

    cursor = 0
    for n in range(groups):
        index, count = struct.unpack_from("<HH", data, group + n * 4)
        require(count and index < nc, "Invalid EBX group")
        tag, _, _, align, _, step = struct.unpack_from("<IIBBHH", data, classes + index*16)
        require(align in (1, 2, 4, 8, 16, 32) and step > 0, "Invalid EBX class layout")
        for _ in range(count):
            cursor += -cursor % align
            address = start + pool + cursor
            uid = data[40:56] + data[address:address+16] if n < exported else None
            base = address + (16 if uid else 0) - (8 if align == 4 else 0)
            require(address < base+step <= body_end, "Invalid EBX object extent")
            result = {}
            read_fields(index, base, "", types.get(tag))
            yield types.get(tag), uid, result
            cursor = base + step - start - pool


def root_fields(data):
    return next(objects(data))[2]
