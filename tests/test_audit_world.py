"""Synthetic BF1 mesh, sound, BC3, and CAS regression cases. No game data."""
import io
from pathlib import Path
import struct
import sys
import unittest
import uuid
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "bf1-weapon-mod" / "scripts"))
from audit_world import check_variations, exported_slots, lineart, match_slots, mesh, outer_faces, sections
from audit_world import INVENTORY, REGISTRIES, TABLE_HANDLER, check_unlocks, read_unlock_tables
from bf1_payload import h32, lz4_block, objects, payload, root_fields


def silhouette(first, last):
    # Each solid BC3 block is 4x4. The right/left ends deliberately differ.
    buf = bytearray()
    for y in range(16):
        for x in range(64):
            height = first if x < 32 else last
            alpha = 255 if 2 <= x < 62 and abs(y-7.5) < height else 0
            buf.extend(bytes([alpha, 0]) + bytes(14))
    return bytes(buf)


def mesh_header():
    h = bytearray(1024)
    struct.pack_into("<Q", h, 32, 144)
    for addr, s, loc in [(88, b"mesh3p", 800), (96, b"mesh3p", 800),
                         (272, b"Mesh:mesh3p_lod0", 840), (280, b"mesh3p_lod0", 845),
                         (288, b"mesh3p_lod0", 845)]:
        struct.pack_into("<Q", h, addr, loc)
        h[loc:loc+len(s)] = s
    struct.pack_into("<I", h, 104, h32("mesh3p"))
    struct.pack_into("<I", h, 296, h32("mesh3p_lod0"))
    struct.pack_into("<IQ", h, 152, 1, 336)
    struct.pack_into("<III", h, 228, 33, 6, 24)
    struct.pack_into("<IIII", h, 368, 1, 0, 0, 3)
    h[476] = 8
    return h


def ebx():
    # Two classes, one group. The root inherits its tagged reference.
    data = bytearray(256)
    struct.pack_into("<4I6H3I", data, 0, 0x0fb2d1ce, 208, 48, 1, 1, 1, 0, 2, 4, 0, 0, 0, 48)
    data[64:96] = bytes(range(32))
    for i, (key, kind, offset) in enumerate([("MeshSetResource", 23, 8), ("$", 0, 0),
                                             ("Sound", 3, 16), ("SoundRemotePlayer", 3, 20)]):
        struct.pack_into("<IHHII", data, 96+16*i, h32(key), kind<<4, 0, offset, 0)
    struct.pack_into("<IIBBHHH", data, 160, 0, 0, 1, 8, 0, 16, 0)
    struct.pack_into("<IIBBHHH", data, 176, h32("FiringFunctionData"), 1, 3, 8, 0, 32, 0)
    struct.pack_into("<HH", data, 192, 1, 1)
    struct.pack_into("<QII", data, 232, 123, 0x80000000, 0)
    return data


def material_ebx():
    # Rigid mesh with one-based, non-monotonic internal pointers into three exported materials.
    start, body = 240, 128
    data = bytearray(start + body + 16)
    struct.pack_into("<4I6H3I", data, 0, 0x0fb2d1ce, start, body + 16, 0, 2, 2, 0, 3, 2, 0, 0, 2, body)
    data[40:56] = b"F" * 16
    for i, (field, kind, target, offset) in enumerate([("Materials", 4, 2, 8), ("member", 3, 0, 0)]):
        struct.pack_into("<IHHII", data, 64+16*i, h32(field), kind << 4, target, offset, 0)
    for i, (name, first, count, size) in enumerate([("RigidMeshAsset", 0, 1, 16),
                                                    ("MeshMaterial", 0, 0, 16), ("array", 1, 1, 4)]):
        struct.pack_into("<IIBBHHH", data, 96+16*i, h32(name), first, count, 8, 0, size, 0)
    struct.pack_into("<4H", data, 144, 0, 1, 1, 3)
    struct.pack_into("<3I", data, 172, 4, 3, 2)
    for i in range(4):
        data[start+32*i:start+32*i+16] = bytes([10+i])*16
    struct.pack_into("<I", data, start+24, 1)
    struct.pack_into("<4I", data, start+body, 3, 2, 4, 3)
    return data


def variation_ebx():
    # One default entry and three material pointers, matching the mesh slot order.
    start, body = 480, 32
    data = bytearray(start + body + 48)
    struct.pack_into("<4I6H3I", data, 0, 0x0fb2d1ce, start, body + 48, 4, 1, 1, 0, 5, 8, 0, 0, 3, body)
    for i, guid in enumerate((10, 11, 13, 12)):
        data[64 + 32*i:96 + 32*i] = b"F"*16 + bytes([guid])*16
    schema = [("Entries", 4, 1, 8), ("member", 2, 2, 0), ("Mesh", 3, 0, 0),
              ("VariationAssetNameHash", 16, 0, 4), ("Materials", 4, 3, 8),
              ("member", 2, 4, 0), ("Material", 3, 0, 0), ("MaterialVariation", 3, 0, 4)]
    for i, (field, kind, ref, offset) in enumerate(schema):
        struct.pack_into("<IHHII", data, 192+16*i, h32(field), kind << 4, ref, offset, 0)
    types = [("MeshVariationDatabase", 0, 1, 16), ("array", 1, 1, 4),
             ("MeshVariationDatabaseEntry", 2, 3, 12), ("array", 5, 1, 4),
             ("MeshVariationDatabaseMaterial", 6, 2, 8)]
    for i, (name, first, count, size) in enumerate(types):
        struct.pack_into("<IIBBHHH", data, 320+16*i, h32(name), first, count, 8, 0, size, 0)
    struct.pack_into("<HH", data, 400, 0, 1)
    struct.pack_into("<6I", data, 428, 4, 3, 3, 36, 1, 1)
    struct.pack_into("<I", data, start+24, 2)
    struct.pack_into("<7I", data, 512, 3, 0x80000001, 0, 0x80000002, 0, 0x80000003, 0)
    struct.pack_into("<4I", data, 544, 1, 0x80000000, 0, 1)
    return bytes(data)


class UnlockRegistryAudit(unittest.TestCase):
    def setUp(self):
        self.weapon = b"W" * 16 + b"A" * 16
        self.sight = b"S" * 16 + b"B" * 16
        self.roots = {
            "weapon": (self.weapon, {"DebugUnlockId": "U_W", "Identifier": 11}),
            "optic": (self.sight, {"DebugUnlockId": "U_W_OPT", "Identifier": 0xF1234567}),
        }
        self.tables = {INVENTORY: []}
        for ref, fields in self.roots.values():
            data = struct.pack("<16sI32x", ref[16:], fields["Identifier"])
            self.tables[INVENTORY].append(f"row=3,52,{data.hex()},44:{fields['DebugUnlockId']}")
        for path, size in REGISTRIES.values():
            self.tables[path] = [f"refs=1,{size},{self.weapon.hex()},{self.sight.hex()}"]

    def encoded(self):
        body, records = bytearray(), []
        for name, lines in self.tables.items():
            raw = ("\n".join(["format=1", "name=TEST", *lines]) + "\n").encode()
            records.append(dict(name=name, kind="ebx", index=len(records), handler=TABLE_HANDLER,
                                offset=len(body), stored_bytes=len(raw)))
            body.extend(raw)
        return io.BytesIO(body), records

    def test_both_tables_with_unmodified_unsigned_id(self):
        errors = []
        data = read_unlock_tables(*self.encoded())
        self.assertEqual(check_unlocks(self.roots, data, errors),
                         dict(unlocks=2, inventory=2, battle=2, frontend=2))
        self.assertEqual(errors, [])

    def test_selectable_sight_only_in_inventory(self):
        for path, _ in REGISTRIES.values():
            self.tables[path][0] = self.tables[path][0].rsplit(",", 1)[0]
        errors = []
        stats = check_unlocks(self.roots, self.tables, errors)
        self.assertEqual(stats, dict(unlocks=2, inventory=2, battle=1, frontend=1))
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("U_W_OPT" in s for s in errors))

    def test_wrong_instance_and_duplicate(self):
        a, b = [item[0] for item in REGISTRIES.values()]
        self.tables[a][0] = self.tables[a][0][:-32] + "11" * 16
        self.tables[b][0] += "," + self.sight.hex()
        errors = []
        check_unlocks(self.roots, self.tables, errors)
        self.assertEqual(len(errors), 2)

    def test_duplicate_inventory_and_different_id(self):
        rows = self.tables[INVENTORY]
        rows.append(rows[0])
        rows[1] = rows[1].replace("674523f1", "67452371")
        errors = []
        stats = check_unlocks(self.roots, self.tables, errors)
        self.assertEqual(stats["inventory"], 0)
        self.assertEqual(len(errors), 2)

    def test_absent_or_duplicate_handler(self):
        stream, rows = self.encoded()
        for bad in [rows[:-1], rows + [rows[1]], [dict(rows[0], handler=0), *rows[1:]]]:
            with self.assertRaises(ValueError):
                read_unlock_tables(stream, bad)

    def test_invalid_patch_and_duplicate_root(self):
        with self.assertRaises(ValueError):
            check_unlocks(dict(self.roots, extra=self.roots["optic"]), self.tables, [])
        self.tables[REGISTRIES["frontend"][0]] = ["refs=1,3154,abcd"]
        with self.assertRaises(ValueError):
            check_unlocks(self.roots, self.tables, [])

    def test_read_ebx_unlock_root(self):
        data = bytearray(216)
        struct.pack_into("<4I6H3I", data, 0, 0x0fb2d1ce, 160, 56, 0, 1, 1, 0, 1, 2, 0, 8, 0, 48)
        data[40:56] = self.sight[:16]
        for i, (field, kind) in enumerate([("DebugUnlockId", 7), ("Identifier", 16)]):
            struct.pack_into("<IHHII", data, 64+i*16, h32(field), kind << 4, 0, 8+4*i, 0)
        struct.pack_into("<IIBBHHH", data, 96, h32("BFUnlockAsset"), 0, 2, 8, 0, 32, 0)
        struct.pack_into("<HH", data, 112, 0, 1)
        data[160:168] = b"U_W_OPT\0"
        data[168:184] = self.sight[16:]
        struct.pack_into("<II", data, 192, 0, 0xF1234567)
        self.assertEqual(next(objects(bytes(data), unlock_fields=True)),
                         ("BFUnlockAsset", self.sight, self.roots["optic"][1]))


class WindingAudit(unittest.TestCase):
    # One closed shell in the positive octant with unequal extents.
    points = [(2, 3, 4), (3, 3, 4), (2, 8, 4), (2, 3, 4.25)]
    faces = [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3]

    def test_outside_and_inside(self):
        self.assertEqual(outer_faces(self.points, self.faces), {"front_percent": 100., "views": 6})
        self.assertEqual(outer_faces(self.points, self.faces[::-1]), {"front_percent": 0., "views": 6})

    def test_open_sheet_is_inconclusive(self):
        self.assertEqual(outer_faces(self.points[:3], self.faces[:3]),
                         {"front_percent": 50., "views": 2})

    def test_collapsed_mesh_is_unclassified(self):
        result = outer_faces([(1, 1, 1)]*4, self.faces)
        self.assertEqual(result, {"front_percent": None, "views": 0})

    def test_nonfinite_vertex(self):
        with self.assertRaises(ValueError):
            outer_faces([(float("nan"), 1, 2)] + self.points[1:], self.faces)

    def test_section_opt_in(self):
        for stride in (28, 40):
            for width, fmt, code in [(2, 33, "H"), (4, 46, "I")]:
                header = bytearray(512)
                struct.pack_into("<IQ", header, 8, 1, 192)
                struct.pack_into("<III", header, 84, fmt, 12*width, 4*stride)
                struct.pack_into("<IIII", header, 224, 4, 0, 0, 4)
                header[332] = stride
                vertices = b"".join(struct.pack("<3e", *p) + bytes(stride-6) for p in self.points)
                data = vertices + struct.pack("<12"+code, *self.faces)
                self.assertNotIn("winding", sections(header, 0, len(data), data)["sections"][0])
                row = sections(header, 0, len(data), data, True)["sections"][0]
                self.assertEqual(row["winding"]["front_percent"], 100.)


class WorldAudit(unittest.TestCase):
    def test_mesh_registry_cross_check(self):
        mesh_data = bytes(material_ebx())
        root = next(objects(mesh_data))[1]
        def check(table):
            errors, warnings = [], []
            refs = {"scope": mesh_data, "scope/meshvariationdb_win32": table}
            stats = check_variations(["scope"], {"scope": root}, refs, lambda r: r, errors, warnings)
            return stats, errors, warnings
        table = variation_ebx()
        stats, errors, warnings = check(table)
        self.assertEqual(stats, dict(default_meshes=1, entries=1, slots=3, other_meshes=0))
        self.assertEqual((errors, warnings), ([], []))
        for offset, ptr in ((516, 0), (524, 0x80000000), (532, 0x80000004), (552, 1)):
            invalid = bytearray(table)
            struct.pack_into("<I", invalid, offset, ptr)
            self.assertTrue(check(bytes(invalid))[1])
    def test_materials_in_declared_order(self):
        slots = exported_slots(material_ebx())
        self.assertEqual([p[16] for p in slots], [11, 13, 12])
        self.assertEqual(match_slots("scope", slots, slots), [])
        self.assertEqual(len(match_slots("scope", slots, sorted(slots))), 2)
        self.assertEqual(len(match_slots("scope", slots, (b"X"*16 + slots[0][16:], *slots[1:]))), 1)
        with self.assertRaisesRegex(ValueError, "count"):
            match_slots("scope", slots, slots[:-1])

    def test_null_or_dangling_material(self):
        for ptr in (0, 1, 5, 0x80000000):
            data = material_ebx()
            struct.pack_into("<I", data, len(data)-12, ptr)
            with self.assertRaisesRegex(ValueError, "material"):
                exported_slots(data)

    def test_bad_material_array(self):
        data = material_ebx()
        struct.pack_into("<I", data, 172, 999)
        with self.assertRaisesRegex(ValueError, "array extent"):
            exported_slots(data)
        data = material_ebx()
        struct.pack_into("<I", data, 264, 12)
        with self.assertRaisesRegex(ValueError, "array index"):
            exported_slots(data)

    def test_bc3_estimate_and_mirror(self):
        self.assertEqual(lineart(silhouette(1, 5), 256, 64)["estimated_muzzle"], "left")
        self.assertEqual(lineart(silhouette(6, 2), 256, 64)["estimated_muzzle"], "right")
        self.assertEqual(lineart(silhouette(4, 4), 256, 64)["estimated_muzzle"], "unknown")
        with self.assertRaises(ValueError):
            lineart(bytes(16384), 256, 64)

    def test_ebx_inheritance_and_empty_remote(self):
        data = ebx()
        fields = root_fields(data)
        self.assertEqual(fields["MeshSetResource"], 123)
        self.assertEqual(fields["Sound"], bytes(range(32)))
        self.assertIsNone(fields["SoundRemotePlayer"])
        struct.pack_into("<I", data, 244, 0x80000000)
        kind, _, fields = next(objects(data))
        self.assertEqual(kind, "FiringFunctionData")
        self.assertEqual(fields["Sound"], fields["SoundRemotePlayer"])
        struct.pack_into("<I", data, 244, 0x80000001)
        with self.assertRaises(ValueError):
            root_fields(data)

    def test_ammo_and_bolt_are_independent(self):
        data = ebx()
        # Use one nested structure per pass. A 71-round entry with ClosedBolt=1
        # must not be treated as evidence for a 71-round open-bolt load.
        for parent, name, kind, value in (("Ammo", "MagazineCapacity", 15, 71),
                                          ("WeaponData", "MagCapacity", 16, 71),
                                          ("FireLogic", "ClosedBolt", 10, 0),
                                          ("FireLogic", "ClosedBolt", 10, 1)):
            struct.pack_into("<IHHII", data, 96, h32(name), kind << 4, 0, 0, 0)
            struct.pack_into("<IHHII", data, 112, h32(parent), 2 << 4, 0, 8, 0)
            struct.pack_into("<I", data, 232, value)
            self.assertEqual(root_fields(data)[parent+"."+name], value)

    def test_lod_metadata_and_chunk_identity(self):
        h = mesh_header()
        chunks = {str(uuid.UUID(int=0)): dict(h32=h32("mesh3p"), size=30)}
        lod = mesh("mesh3p", h, chunks, None, False)[0]
        self.assertEqual(lod["sections"][0]["vertices"], 3)
        self.assertEqual(lod["index_bits"], 16)
        with self.assertRaisesRegex(ValueError, "foreign LOD"):
            mesh("mesh3p", h, {}, None, False)
        h[296] ^= 1
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            mesh("mesh3p", h, chunks, None, False)

    def test_actual_index_range(self):
        h = mesh_header()
        sections(h, 144, 30, bytes(24)+struct.pack("<3H", 0, 1, 2))
        with self.assertRaisesRegex(ValueError, "index out of range"):
            sections(h, 144, 30, bytes(24)+struct.pack("<3H", 0, 1, 3))
        with self.assertRaisesRegex(ValueError, "size/format"):
            sections(h, 144, 29)
        struct.pack_into("<III", h, 228, 46, 12, 24)
        self.assertEqual(sections(h, 144, 36, bytes(24)+struct.pack("<3I", 0, 1, 2))["index_bits"], 32)

    def test_lz4_overlap_and_truncation(self):
        self.assertEqual(lz4_block(b"\x23ab\x02\0\x10!", 10), b"ababababa!")
        for bad in (b"\x10", b"\x10b\0\0", b"\xf0\xff"):
            with self.assertRaises(ValueError):
                lz4_block(bad, 10)

    def test_cas_bounds_and_codecs(self):
        data = b"hello"
        def read(codec, block, size):
            cas = struct.pack(">IBBH", size, codec, 0x70, len(block)) + block
            return payload(io.BytesIO(cas), dict(stored_bytes=len(cas), size=size, offset=0))
        for k, packed in ((0, data), (2, zlib.compress(data)), (9, b"\x50" + data)):
            self.assertEqual(read(k, packed, 5), data)
        for k, packed in ((99, data), (2, zlib.compress(data*10)), (0, data+b"!")):
            with self.assertRaises(ValueError):
                read(k, packed, 5)


if __name__ == "__main__":
    unittest.main()
