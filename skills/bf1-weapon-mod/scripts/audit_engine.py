"""Engine rules that merge cleanly and still break in game. Pure functions on package bytes, no Frosty or game needed.

Every rule here was found from a real crash or fault and compared with stock files. IDs refer to references/pitfalls.md.
"""
from __future__ import annotations

import struct
import uuid

from audio_ebx import decode

EBX = b"\xce\xd1\xb2\x0f"
TEXTURE = 0x6bde20ba
CATALOG = 0x5c4c462d
REVERB = uuid.UUID("07b276bc-c047-4f28-881d-23221d662e54").bytes_le  # sound/master, the reverb bus
OUTPUTS = ("FlatOutputNodeData", "ObjectOutputNodeData")
SILENT = -100.0  # dB. Lower values mean the author wanted this output dry.
MAX_STREAMED = 2  # The texture header stores two compressed offsets. 38,290 stock textures: 13 use 3, none 4.


def unsorted_objects(raw):
    """I8. Exported objects after the first are found by binary search on raw GUID bytes. Return the 32-byte references that fail."""
    ids = [ref[16:32] for _, ref, _ in decode(raw, set()) if ref][1:]

    def found(key):
        low, count = 0, len(ids)
        while count:
            half = count//2
            if ids[low+half] < key:
                low, count = low+half+1, count-half-1
            else:
                count = half
        return low < len(ids) and ids[low] == key
    return {raw[40:56]+key for key in ids if not found(key)}


def array_counts(raw):
    """I10. Every array stores its length twice: in the array table and right before its data. Return the pairs that differ."""
    (start, _, ni, ng, _, _, nc, nf, ns, pool, na, nb) = struct.unpack_from("<3I6H3I", raw, 4)
    table = (64 + ni*32 + ns + nf*16 + nc*16 + 4*ng + 15) & ~15
    data = start + pool + nb
    out = []
    for i in range(1, na):
        offset, count, _ = struct.unpack_from("<3I", raw, table+12*i)
        if offset >= 4 and count and data+offset <= len(raw):
            kept, = struct.unpack_from("<I", raw, data+offset-4)
            if kept != count:
                out.append((i, count, kept))
    return out


def imports(raw):
    """File + object references an EBX points at."""
    count, = struct.unpack_from("<I", raw, 12)
    return {raw[64+32*i:96+32*i] for i in range(count)}


def lost_references(files):
    """I8 for a whole package: files whose unsorted objects are really used by another file. Unused ones are harmless."""
    wanted = {}
    for name, (_, raw) in files.items():
        for ref in imports(raw):
            wanted.setdefault(ref, set()).add(name)
    out = {}
    for name, (_, raw) in files.items():
        count = sum(bool(wanted.get(ref, set())-{name}) for ref in unsorted_objects(raw))
        if count:
            out[name] = count
    return out


def absent_table_files(files):
    """I9. files: name -> (bundles, raw EBX). A mesh variation table must share every bundle with the files it lists."""
    home = {raw[40:56]: (name, set(bundles)) for name, (bundles, raw) in files.items()}
    out = []
    for name, (bundles, raw) in files.items():
        if "meshvariationdb" not in name.rsplit("/", 1)[-1]:
            continue
        for key in {ref[:16] for ref in imports(raw)}:
            other = home.get(key)
            if other and set(bundles)-other[1]:
                out.append((name, other[0]))
    return sorted(out)


def texture_problem(head):
    """B13. Return (state, text) for a texture header, or None when it is fine."""
    width, height = struct.unpack_from("<2H", head, 18)
    first = head[27]
    if first > MAX_STREAMED:
        return "bad", f"{width}×{height} 有 {first} 级 mip 按需载入，最多 {MAX_STREAMED} 级"
    if first and min(width, height) >= 4096:
        return "look", f"{width}×{height} 按需载入"
    return None


def wet_outputs(rows):
    """F13. Outputs set to 'no reverb' whose compiled connection to the reverb bus is still there."""
    graphs = [f["Info"] for kind, _, f in rows if kind == "SoundGraphData" and "Info" in f]
    if len(graphs) != 1:
        return []
    links, voices = graphs[0]["Connections"], graphs[0]["Voices"]
    out = []
    for kind, _, f in rows:
        if kind not in OUTPUTS or f.get("ReverbSend") is not None:
            continue
        gain = f.get("ReverbGain", {}).get("UnconnectedValue", 0.0)
        voice = f.get("MainSendPlugin", {}).get("VoiceIndex", -1)
        if gain > SILENT or not 0 <= voice < len(voices):
            continue
        for plugin in voices[voice]["Plugins"]:
            at = plugin["ConnectionIndex"]
            if 0 < at <= len(links):
                target = links[at-1]["Context"]
                if isinstance(target, bytes) and REVERB in (target[:16], target[16:]):
                    out.append(f.get("OutputName") or kind)
                    break
    return out


def resident_bytes(chunks, used):
    """F11. Size of the sound chunks that sit in an always-loaded bundle. chunks: name -> row, used: chunk names."""
    return sum(chunks[n]["size"] for n in used if any(b != CATALOG for b in chunks[n]["bundles"]))
