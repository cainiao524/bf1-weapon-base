"""Read-only 1P + 3P magazine reload trace for BF1 Weapon Base's five-input prefab."""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import uuid
import zlib

from audio_ebx import decode
from audit_fbmod import require, scan
from bf1_payload import h32, payload

ERRORS = (OSError, ValueError, TypeError, IndexError, KeyError, struct.error, OverflowError,
          AttributeError, zlib.error, NotImplementedError)
SLOTS = (0xfa0099b2, 0xfa0099b1, 0xfa0099b0, 0xfa0099b7, 0xfa0099b6)
SOURCE = (0xf79143d4, 0xf79143d5, 0xf79143d6, 0xf79143d7, 0xf79143d0)
TIMERS = (0xb03fa2a1, 0x52e9d927)
TIMER_PREFAB = "4a12ec86-7967-11e4-af55-a9d7e1cb0ac9"
GLOBAL = "a80a0c6e-b693-11e3-8dfc-b477b8b14045"
PATCHES = ("c8f416bc-df5f-11e3-98b2-a3819a9ff7a3", "5322fcaa-afcf-4306-97c1-84e7df5189a7")
HELD = {"SoldierWeaponBlueprint", "LogicPrefabReferenceObjectData", "FiringFunctionData"}


def owner(pair):
    require(isinstance(pair, bytes) and len(pair) == 32, "Expected external EBX pointer")
    return str(uuid.UUID(bytes_le=pair[:16]))


def connections(row):
    data = row[0][2]

    def edge(q, event):
        def port(role):
            key = q[role+"Event"]["Id"] if event else q[role+"FieldId"]
            return q[role], key & 0xffffffff
        return port("Source")+port("Target")
    return tuple([edge(x, event) for x in data[k]] for k, event in
                 [("PropertyConnections", False), ("EventConnections", True)])


def db(amplitude):
    return round(20 * math.log10(max(1e-8, amplitude)), 2)


def pcm_info(data, channels, seconds):
    """Check header, PCM chunks, trailer and actual sample activity, with no audio output."""
    head, codec, layout, rate, size = struct.unpack_from(">IBBHI", data)
    require(head == 0x4800000c and codec == 0x12 and rate == 48000 and
            channels in (1, 2) and layout == 4*(channels-1), "Expected PCM16 SPS at 48 kHz")
    samples = size & 0x3fffffff
    require(samples > 0 and abs(seconds*rate - samples) < 0.51, "Wrong segment duration")
    offset = 12
    count = peak = squares = clipped = 0
    first = None
    while offset < len(data) and data[offset] == 0x44:
        total, n = struct.unpack_from(">II", data, offset)
        block = total & 0xffffff
        require(0 < n and block == 8+n*2*channels and offset+block <= len(data),
                "Invalid PCM block")
        values = array.array("h")
        values.frombytes(data[offset+8:offset+block])
        if sys.byteorder != "big":
            values.byteswap()
        for i, x in enumerate(values):
            if first is None and abs(x) >= 104:  # -50 dBFS measurement, not audibility.
                first = count + i//channels
            peak = max(peak, abs(x))
            squares += x*x
            clipped += x in (-32768, 32767)
        offset += block
        count += n
    require(data[offset:] in (b"\x45\0\0\x04", b"\x45\0\0\x06\0\0")
            and count == samples, "Missing end marker or wrong sample count")
    require(peak > 0, "Entirely silent SPS")
    return dict(samples=samples, peak_dbfs=db(peak/32768),
                rms_dbfs=db(math.sqrt(squares/(samples*channels))/32768),
                full_scale_samples=clipped, onset_ms=None if first is None else round(first/48, 3),
                sps_sha256=hashlib.sha256(data).hexdigest())


def wave_info(wave, raw):
    chunks, variations, segments = (wave[k] for k in ("Chunks", "RuntimeVariations", "Segments"))
    require(len(chunks) == 1 and chunks[0]["ChunkSize"] == len(raw), "Bad sound chunk size")
    require(variations and segments and segments[0]["SamplesOffset"] == 0, "No initial sound segment")
    seen = []
    for v in variations:
        first, count = v["FirstSegmentIndex"], v["SegmentCount"]
        require(v["ChunkIndex"] == 0 and v["Weight"] > 0 and count > 0 and first >= 0
                and first+count <= len(segments), "Bad runtime variation")
        seen.extend(range(first, first+count))
    require(sorted(seen) == list(range(len(segments))), "Orphaned or reused wave segment")
    offsets = [s["SamplesOffset"] for s in segments] + [len(raw)]
    require(all(0 <= x < y for x, y in zip(offsets, offsets[1:])), "Unordered wave segments")
    return [pcm_info(memoryview(raw)[x:y], wave["ChannelCount"], s["SegmentLength"])
            for x, y, s in zip(offsets, offsets[1:], segments)]


def trace(weapon, prefab, configurations):
    """Resolve actual links. These numeric ports describe a specific stock graph, not all BF1 weapons."""
    props, events = connections(weapon)
    links, signals = connections(prefab)
    refs = {i: d["Blueprint"] for i, (typ, _, d) in enumerate(weapon)
            if typ == "LogicPrefabReferenceObjectData" and isinstance(d.get("Blueprint"), bytes)}
    current, = [i for i, pair in refs.items() if pair == prefab[0][1]]
    common, = [i for i, pair in refs.items() if owner(pair) == GLOBAL]
    require(not weapon[current][2]["Excluded"] and weapon[current][2]["SubRealm"] == 0,
            "Reload reference disabled or wrong realm")
    for idx, src in enumerate((0x07dbe146, 0x1c68d900)):
        require(props.count((common, src, current, TIMERS[idx])) == 1, "Missing weapon timer path")
    require(prefab[4][0] == "InterfaceDescriptorData" and
            owner(prefab[6][2]["Blueprint"]) == TIMER_PREFAB and
            prefab[6][2]["SubRealm"] == 0 and not prefab[6][2]["Excluded"], "Missing active time index")
    for signal in ("Enable", "Disable"):
        key = h32(signal)
        require(events.count((common, key, current, key)) == 1 and
                signals.count((4, key, 15, key)) == 1, f"Missing {signal} path")
    settings = {}
    for entry in prefab[4][2]["Fields"]:
        if entry["Value"].startswith("Float32 "):
            k = entry["Id"] & 0xffffffff
            require(k not in settings, "Duplicate threshold")
            settings[k] = float(entry["Value"].split()[1])
    for n, table in enumerate(configurations):
        dest = prefab[15-n][2]
        require(dest["Sound"] == table[0][1] and dest["Amplitude"] > 0 and
                owner(table[0][2]["Sound"]) == PATCHES[n], "Unsupported or disconnected sound patch")
    ticks = {}
    for i, (src, slot) in enumerate(zip(SOURCE, SLOTS)):
        branch = int(i >= 3)
        gate = 7 + branch
        timer = TIMERS[branch]
        key = h32(str(i+1))
        row = prefab[gate][2]["Events"][i-(3 if branch else 0)]
        port = (0x9093fda4, 0xca369abf)[branch]
        for edge in ((4, timer, 6, timer), (4, src, 6, slot), (6, port, gate, h32("Open"))):
            require(links.count(edge) == 1, f"Channel {i+1} timer/gate property missing or doubled")
        for edge in ((6, key, gate, row["InEventHash"] & 0xffffffff),
                     (gate, row["OutEventHash"] & 0xffffffff, 15, key)):
            require(signals.count(edge) == 1, f"Channel {i+1} event missing or doubled")
        require(0 < settings[src] < 60000, "Invalid time index")
        ticks[i+1] = settings[src]
    seq = prefab[12][2]
    require(seq["PlaybackSpeed"] == 60 and not seq["Looping"] and not seq["AutoStart"],
            "Unexpected third-person sequence clock")
    world = {}
    for event in seq["Events"]:
        key = event["Event"]["Id"] & 0xffffffff
        number, = [i for i in ticks if h32(str(i)) == key]
        require(number not in world and 0 < event["Time"] < seq["SequenceLength"] and
                signals.count((12, key, 14, key)) == 1, "Third-person event missing or doubled")
        world[number] = event["Time"]/1000
    require(world and list(world.values()) == sorted(set(world.values())), "Invalid 3P sequence")
    return ticks, world


def cue_warnings(group, slot, tick, pieces, limits):
    if tick is None:
        return []
    warnings = []
    label = f"{group}/{slot}"
    if tick < 6:
        warnings.append(f"{label}: early start {tick:g} ticks, verify gate opening")
    if group != "3p" and tick+5 > min(limits[group]):
        warnings.append(f"{label}: check real ANT timer range against firing branches")
    if any(x["onset_ms"] is None or x["full_scale_samples"] for x in pieces):
        warnings.append(f"{label}: low level or full scale PCM, review waveform")
    return warnings


def inspect(path, records=None):
    if records is None:
        _, records = scan(path, True, layout=True)
    ebx, chunks = {}, {}
    for r in records:
        if r["index"] < 0 or r.get("handler") or r["kind"] not in ("ebx", "chunk"):
            continue
        table = ebx if r["kind"] == "ebx" else chunks
        require(r["name"] not in table, "Duplicate asset key")
        table[r["name"]] = r
    base, = [key[:-len("reload_prefab")] for key in ebx if key.endswith("/audio/reload_prefab")]
    with path.open("rb") as stream:
        def read(name, only=None):
            return decode(payload(stream, ebx[name]), only)
        weapon = read(base[:-6]+"weapon", HELD)
        prefab = read(base+"reload_prefab")
        configs = [read(base+s) for s in ("reload_spc", "reload_3p_spc")]
        ticks, world = trace(weapon, prefab, configs)
        times = [d["FireLogic"]["ReloadInfoArray"][0] for t, _, d in weapon if t == "FiringFunctionData"
                 and d["FireLogic"]["ReloadInfoArray"]]
        require(times, "No firing clock")
        limits = {k: sorted(set(round(v[f]*60, 3) for v in times))
                  for k, f in (("empty", "ReloadTime"), ("tactical", "ReloadTimeBulletsLeft"))}
        files = {}
        for name in ebx:
            if not name.startswith(base) or name == base+"reload_prefab":
                continue
            if not ("wave" in name or name.endswith("/shot_1p")):
                continue
            kind, ref, fields = read(name)[0]
            require(kind == "SoundWaveAsset" and ref not in files, "Unsupported or duplicate sound wave")
            files[ref] = (name, fields)
        cues, warnings = [], []
        for branch, group in [("empty", (1, 2, 3)), ("tactical", (4, 5))]:
            values = [ticks[k] for k in group]
            if values != sorted(set(values)):
                warnings.append(f"{branch}: simultaneous or out-of-order thresholds, verify the expected sequence")
        for idx, config in enumerate(configs):
            for slot in range(1, 6):
                ref, = [d["Asset"] for typ, _, d in config if typ == "AudioGraphAssetParameterConfigData"
                        and d["NameHash"] == h32(f"{slot}_Wave")]
                require(ref in files and ref in prefab[13][2]["DataAssets"], f"Missing wave slot {slot}")
                name, field = files[ref]
                ch = str(uuid.UUID(bytes_le=field["Chunks"][0]["ChunkId"]))
                require(ch in chunks, "Missing SPS chunk")
                pieces = wave_info(field, payload(stream, chunks[ch]))
                group = "3p" if idx else ("empty" if slot <= 3 else "tactical")
                tick = (world if idx else ticks).get(slot)
                warnings.extend(cue_warnings(group, slot, tick, pieces, limits))
                cues.append(dict(branch=group, slot=slot, tick=tick, scheduled=tick is not None,
                                 name=name, chunk=ch, channels=field["ChannelCount"], segments=pieces))
    return dict(file=path.name, firing_ticks=limits, events_1p=ticks, events_3p=world, cues=cues,
                warnings=warnings, scope="Known five-slot magazine prefab. No ANT, live gate or audibility claim.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", nargs="+", type=Path)
    cli.add_argument("--strict", action="store_true", help="Return 1 on timing or level warnings")
    opts = cli.parse_args()
    rows = []
    for path in opts.files:
        try:
            rows.append(inspect(path))
        except ERRORS as e:
            rows.append(dict(file=path.name, error=f"{type(e).__name__}: {e}"))
    print(json.dumps(rows, indent=2, ensure_ascii=True))
    return int(any(x.get("error") or (opts.strict and x.get("warnings")) for x in rows))


if __name__ == "__main__":
    raise SystemExit(main())
