"""Offline checks of the one-command gate, using invented bytes only."""
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]/"skills/bf1-weapon-mod"
sys.path.insert(0, str(ROOT/"scripts"))
import audit_gate as g


def table(rows):
    body = b"".join(struct.pack("<I", k)+v.encode("utf-16-le")+b"\0\0" for k, v in rows.items())
    return b"Handler, PublicKeyToken=null\0"+struct.pack("<HHI", 1, 0xabcd, len(rows))+body


class Text(unittest.TestCase):
    def test_hash_and_table(self):
        self.assertEqual(g.text_id("ID_SP4_JK1"), 0xf2c36ca7)
        self.assertEqual(g.text_table(table({5: "枪", 6: "A"})), {5: "枪", 6: "A"})

    def test_damaged_table(self):
        good = table({5: "AB"})
        for bad in (good+b"x", good[:-2], good.replace(b"\xcd\xab", b"\0\0")):
            with self.assertRaises((ValueError, struct.error)):
                g.text_table(bad)


class Facts(unittest.TestCase):
    def test_version_must_match_everywhere(self):
        info = dict(version="0.4.13", title="[0.4.13] Gun")
        self.assertFalse(g.names_check(Path("Gun-0.4.13.fbmod"), info))
        self.assertTrue(g.names_check(Path("Gun-0.4.12.fbmod"), info))
        self.assertTrue(g.names_check(Path("Gun-0.4.13.fbmod"), dict(info, title="[0.4.12] Gun")))
        self.assertFalse(g.names_check(Path("Gun-0.4.13.fbmod"), dict(info, title="Gun")))

    def test_kit_item_uses_melee_keys(self):
        line = "item=1,3,100,144,{},12:ID_P_INAME_DEMO,20:ID_P_IDESC_DEMO;0/6/4/00"
        blob = line.format(bytes(144).hex()).encode()
        self.assertEqual(g.menu_check(blob, kit_item=True), ({"ID_P_INAME_DEMO", "ID_P_IDESC_DEMO"}, 0, 1))
        with self.assertRaises(ValueError):
            g.menu_check(line.format("00").encode(), kit_item=True)

    def test_distinct_owner_is_reported(self):
        self.assertEqual(g.classify("Inconsistent table and animation owners: tables=A, animations=B"), "J2")

    def test_edit_button_and_text_keys(self):
        row = bytearray(144)
        line = "format=1\nname=SP4_ABC\nitem=1,2,60,144,{},12:ID_SP4_ABC,32:ID_P_CAT_SMG;0/6/4/00\n"
        self.assertEqual(g.menu_check(line.format(row.hex()).encode()), ({"ID_SP4_ABC"}, 1, 1))
        row[127] = 1
        self.assertEqual(g.menu_check(line.format(row.hex()).encode())[1], 0)

    def test_old_manager_plugin_and_same_gun(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"Plugins").mkdir()
            (root/"Mods/bf1").mkdir(parents=True)
            config = root/"c.json"
            config.write_text('{"Games":{"bf1":{"Options":{"SelectedPack":"D"},"Packs":{"D":"old.fbmod:True|off.fbmod:False"}}}}')
            for name in ("BF1WeaponBase.dll", "BF1WeaponLink.dll", "FsLocalizationPlugin.dll"):
                (root/"Plugins"/name).write_bytes(b"MZ")
            (root/"Mods/bf1/old.fbmod").write_bytes(b"name=SP4_ABC\n\0")
            bank = dict(index=0, kind="res", handler=g.wc.REGISTER, offset=0, stored_bytes=14)
            with patch.object(g.wc, "scan", return_value=({}, [bank])):
                found = g.environment(root, config, {"SP4_ABC"}, [Path("new.fbmod")])
                other = g.environment(root, config, {"SP4_XYZ"}, [Path("new.fbmod")])
            self.assertIn(("A2", "bad"), [x[:2] for x in found])
            self.assertIn(("J1", "bad"), [x[:2] for x in found])
            self.assertIn(("J1", "ok"), [x[:2] for x in other])


class Meshes(unittest.TestCase):
    ID = "01020304-0506-0708-090a-0b0c0d0e0f10"

    def lod(self, flag, bundles, flags=2, name="ports/abc/mesh3p"):
        head = bytes(24)+struct.pack("<I", flag)+bytes(16)+g.uuid.UUID(self.ID).bytes_le+bytes(8)
        return g.mesh_check([(name, head)], {self.ID: dict(bundles=bundles, flags=flags, size=3 << 20)})

    def test_flag_must_match_storage(self):
        self.assertEqual(self.lod(0x40, [g.CATALOG]), ([], {}, 1))
        self.assertEqual(self.lod(0x41, [7], 0), ([], {"abc/mesh3p": 3.0}, 1))
        for flag, bundles in ((0x40, [7]), (0x40, [7, g.CATALOG]), (0x41, [g.CATALOG]), (0x99, [7])):
            self.assertEqual(len(self.lod(flag, bundles)[0]), 1)

    def test_catalog_only_chunk_needs_its_data_written(self):
        self.assertEqual(len(self.lod(0x40, [g.CATALOG], 0)[0]), 1)

    def test_first_person_is_not_counted_as_world_memory(self):
        self.assertFalse(self.lod(0x41, [7], 0, "ports/abc/mesh1p")[1])


class Grade(unittest.TestCase):
    def test_only_serious_faults_block(self):
        for code in ("B3", "D4", "F1", "G2", "I2"):
            self.assertEqual(g.grade("a.fbmod", code, "bad", "x"), "bad")
        for code in ("F12", "G4", "I1", "D2"):
            self.assertEqual(g.grade("a.fbmod", code, "bad", "x"), "flaw")
        self.assertEqual(g.grade("整组", "F6", "bad", "weapon[2] Sound / SoundRemotePlayer mismatch"), "flaw")
        self.assertEqual(g.grade("a.fbmod", "F6", "ok", "x"), "ok")

    def test_unknown_layout_is_not_a_fault_but_an_unreadable_file_is(self):
        self.assertEqual(g.grade("整组", "B4", "bad", "ValueError: Unsupported vertex layout"), "look")
        self.assertEqual(g.grade("a.fbmod", "Z1", "bad", "读不出来：ValueError: Unknown header"), "bad")

    def test_problems_of_this_computer_do_not_block_the_file(self):
        self.assertEqual(g.grade("本机", "J1", "bad", "先停用旧版"), "flaw")
        text = "Inconsistent table and animation owners: tables=A, animations=B"
        self.assertEqual(g.grade("整组", "J2", "bad", text), "flaw")
        self.assertEqual(g.grade("整组", "J2", "bad", "shared handler writes"), "bad")

    def test_blocking_ids_are_in_the_table(self):
        ids = set(re.findall(r"^\| ([A-Z]\d+) \|", g.DOC.read_text(encoding="utf-8"), re.M))
        self.assertLessEqual(g.BLOCKING-{"Z1"}, ids)


class Wiring(unittest.TestCase):
    def test_unlisted_logic_object_is_found(self):
        rows = [("SoldierWeaponBlueprint", None, {}), ("LogicPrefabReferenceObjectData", None, {}),
                ("LogicPrefabReferenceObjectData", None, {}), ("SoldierWeaponData", None, {"Components": [1, bytes(32), None]})]
        with patch.object(g, "decode", return_value=rows):
            self.assertEqual(g.prefab_check(b""), [2])
        rows[3][2]["Components"].append(2)
        with patch.object(g, "decode", return_value=rows):
            self.assertEqual(g.prefab_check(b""), [])


class Layout(unittest.TestCase):
    def clip(self, **moved):
        import audit_motion as m
        return {b: moved.get(n, (0.0, 0.0)) for b, (n, _) in m.WEAPON_BONES.items()}

    def test_old_rig_is_reported(self):
        from audit_motion import layout_differences as diff
        base = {"ReloadClipEmpty": self.clip(Wep_Mag=(0, 900), Wep_Scope1=(300000, 300000))}
        good = {"Fast": self.clip(Wep_Mag=(0, 700), Wep_Scope1=(300000, 300000))}
        self.assertEqual(diff(base, good, [6, 8, 12, 16]), [])
        bad = {"Fast": self.clip(Wep_Mag=(29, 700))}
        lines = diff(base, bad, [6, 8, 12, 16])
        self.assertEqual(len(lines), 2)
        self.assertIn("Wep_Mag", lines[1]+lines[0])
        self.assertIn("Wep_Scope2", lines[1]+lines[0])
        self.assertEqual(diff(base, bad, [6, 8]), [])
        self.assertEqual(diff({}, bad, [12]), [])


class Document(unittest.TestCase):
    def test_table_and_gate_use_the_same_ids(self):
        text = g.DOC.read_text(encoding="utf-8")
        rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in text.splitlines() if re.match(r"\| [A-Z]\d+ \|", x)]
        self.assertTrue(all(len(r) == 5 and r[4].startswith(("自动", "合并", "人工", "规则")) for r in rows))
        ids = [r[0] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        source = (ROOT/"scripts/audit_gate.py").read_text(encoding="utf-8")
        used = set(re.findall(r'"([A-Y]\d+)"', source))
        self.assertLessEqual(used, set(ids))
        self.assertLessEqual({r[0] for r in rows if r[4] == "自动"}, used)
        self.assertEqual(len(g.manual_rows()), sum(r[4].startswith("人工") for r in rows))

    def test_every_id_in_the_workflow_exists(self):
        ids = set(re.findall(r"^\| ([A-Z]\d+) \|", g.DOC.read_text(encoding="utf-8"), re.M))
        steps = (ROOT/"references/step-by-step.md").read_text(encoding="utf-8")
        self.assertLessEqual(set(re.findall(r"(?<![\w-])([A-K]\d{1,2})(?![\w.])", steps)), ids)


if __name__ == "__main__":
    unittest.main()
