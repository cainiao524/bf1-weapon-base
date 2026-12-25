"""Bounded BF1 EBX traversal for sound/timing inspection. External pointers stay opaque."""
from __future__ import annotations

import math
import struct

from audit_fbmod import require
from bf1_payload import MAX_BYTES, h32

SCALARS = {8: "i", 10: "B", 11: "b", 12: "B", 13: "h", 14: "H",
           15: "i", 16: "I", 17: "q", 18: "Q", 19: "f", 20: "d", 23: "Q"}
WIDTH = {kind: struct.calcsize("<" + code) for kind, code in SCALARS.items()}
WIDTH.update({3: 4, 7: 4, 21: 16})


def decode(raw, only=None):
    """Return (type, file+instance ref, fields) per object. Do not follow external refs."""
    require(64 <= len(raw) <= MAX_BYTES, "EBX length outside limits")
    (magic, start, size, ni, ng, ne, _, nc, nf, ns, pool, na, nb) = struct.unpack_from("<4I6H3I", raw)
    require(magic == 0x0FB2D1CE and start + size == len(raw) and ne <= ng, "Not a BF1 EBX")
    fields = 64 + ni*32 + ns
    classes = fields + nf*16
    groups = classes + nc*16
    arrays = (groups + 4*ng + 15) & ~15
    body = start + pool
    end = body + nb
    require(arrays + 12*na <= start <= body <= end <= len(raw), "Invalid EBX ranges")
    names = {}
    for s in raw[fields-ns:fields].split(b"\0"):
        if s:
            label = s.decode("utf-8")
            key = h32(label)
            require(names.setdefault(key, label) == label, "EBX label hash collision")

    def schema(i):
        require(0 <= i < nc, "Invalid EBX class index")
        key, first, count, align, _, step = struct.unpack_from("<IIBBHH", raw, classes + i*16)
        require(first + count <= nf, "Invalid member range")
        return names.get(key, hex(key)), range(first, first+count), align, step

    def member(j):
        key, tag, ref, at = struct.unpack_from("<IHHI", raw, fields + j*16)
        return names.get(key, hex(key)), (tag >> 4) & 31, ref, at

    def scalar(kind, offset, limit):
        require(0 <= offset <= limit - WIDTH[kind], "Field out of bounds")
        if kind == 21:
            return raw[offset:offset+16]
        if kind in SCALARS:
            value = struct.unpack_from("<"+SCALARS[kind], raw, offset)[0]
            require(not isinstance(value, float) or math.isfinite(value), "Non-finite scalar")
            return value
        value = struct.unpack_from("<I", raw, offset)[0]
        if kind == 7:
            if value == 0xffffffff:
                return ""
            require(value < pool, "String outside EBX pool")
            term = raw.find(b"\0", start+value, min(body, start+value+4096))
            require(term >= 0, "Missing or oversized EBX string")
            return raw[start+value:term].decode("utf-8")
        if value >> 31:
            idx = value & 0x7fffffff
            require(idx < ni, "Invalid external EBX pointer")
            return raw[64+idx*32:96+idx*32]
        return value-1 if value else None

    budget = 262144

    def array(i, depth):
        nonlocal budget
        if not i:
            return []
        require(i < na, "Invalid EBX array")
        offset, count, ci = struct.unpack_from("<3I", raw, arrays + 12*i)
        typ, members, _, _ = schema(ci)
        require(typ == "array" and len(members) == 1, "Unsupported EBX array class")
        _, kind, ref, _ = member(members[0])
        step = schema(ref)[3] if kind == 2 else WIDTH.get(kind, 0)
        pos = end + offset
        require(step and offset >= 4 and pos + count*step <= len(raw)
                and count <= budget and struct.unpack_from("<I", raw, pos-4)[0] == count,
                "Unrecognized EBX array or bad bounds")
        budget -= count
        return [walk(ref, p, p+step, depth+1) if kind == 2 else scalar(kind, p, p+step)
                for p in range(pos, pos+count*step, step)]

    def walk(ci, pos, end_at, depth):
        nonlocal budget
        require(depth < 24, "Excessive EBX nesting")
        _, members, _, _ = schema(ci)
        budget -= len(members)
        require(budget >= 0, "Excessive EBX field count")
        out = {}
        for j in members:
            name, kind, ref, offset = member(j)
            at = pos+offset
            require(0 <= at <= end_at, "Out of bounds EBX field")
            if name == "$":
                out.update(walk(ref, pos, end_at, depth+1))
            elif kind == 2:
                out[name] = walk(ref, at, end_at, depth+1)
            elif kind == 4:
                require(at+4 <= end_at, "Array pointer out of bounds")
                out[name] = array(struct.unpack_from("<I", raw, at)[0], depth)
            elif kind in WIDTH:
                out[name] = scalar(kind, at, end_at)
        return out

    result = []
    cursor = 0
    for gi in range(ng):
        ci, count = struct.unpack_from("<HH", raw, groups + 4*gi)
        title, _, align, step = schema(ci)
        require(align in (1, 2, 4, 8, 16, 32) and step > 0 and count > 0
                and len(result)+count <= 65536, "Invalid object group")
        for _ in range(count):
            start_at = body + cursor + (-cursor % align)
            base = start_at + (16 if gi < ne else 0) - (8 if align == 4 else 0)
            require(start_at < base+step <= end, "Object outside EBX")
            ref = raw[40:56] + raw[start_at:start_at+16] if gi < ne else None
            result.append((title, ref, walk(ci, base, base+step, 0)
                           if only is None or title in only else {}))
            cursor = base+step-body
    require(result, "No EBX objects")
    return result
