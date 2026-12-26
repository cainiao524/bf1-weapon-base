"""Engine rules checked on invented bytes only."""
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/bf1-weapon-mod/scripts"))
import audit_engine as e


def key(n):
    return bytes([n])*16


def ebx(file, refs=()):
    """Header plus import table, enough for the reference checks."""
    raw = bytearray(64+32*len(refs))
    struct.pack_into("<I", raw, 12, len(refs))
    raw[40:56] = file
    for i, ref in enumerate(refs):
        raw[64+32*i:96+32*i] = ref
    return bytes(raw)


class Order(unittest.TestCase):
    def lost(self, *order):
        raw = ebx(key(9))
        rows = [("A", key(9)+key(n), {}) for n in order]+[("Local", None, {})]
        with patch.object(e, "decode", return_value=rows):
            return {ref[16] for ref in e.unsorted_objects(raw)}

    def test_first_object_may_have_any_id(self):
        self.assertEqual(self.lost(8, 1, 2, 3), set())

    def test_unsorted_objects_are_lost(self):
        self.assertTrue(self.lost(8, 3, 2, 1))

    def test_only_objects_used_elsewhere_count(self):
        broken = key(1)+key(5)
        files = {"a": ((7,), ebx(key(1))), "b": ((7,), ebx(key(2), [broken]))}
        with patch.object(e, "unsorted_objects", side_effect=lambda raw: {broken} if raw[40:56] == key(1) else set()):
            self.assertEqual(e.lost_references(files), {"a": 1})
            files["b"] = ((7,), ebx(key(2)))
            self.assertEqual(e.lost_references(files), {})


class Tables(unittest.TestCase):
    def test_listed_mesh_must_share_every_bundle(self):
        table = ebx(key(1), [key(2)+key(3)])
        for bundles, faults in (((5, 6), 0), ((5,), 1), ((8,), 1)):
            files = {"x/meshvariationdb_win32": ((5, 6), table), "x/part1p": (bundles, ebx(key(2)))}
            self.assertEqual(len(e.absent_table_files(files)), faults)
        self.assertFalse(e.absent_table_files({"x/weapon": ((5,), table), "x/part1p": ((8,), ebx(key(2)))}))


class Textures(unittest.TestCase):
    def state(self, size, first):
        head = bytearray(32)
        struct.pack_into("<2H", head, 18, size, size)
        head[27] = first
        found = e.texture_problem(bytes(head))
        return found and found[0]

    def test_streamed_levels(self):
        self.assertEqual([self.state(2048, n) for n in range(5)], [None, None, None, "bad", "bad"])
        self.assertEqual([self.state(4096, n) for n in (0, 2)], [None, "look"])


class Reverb(unittest.TestCase):
    def rows(self, gain=-120.0, send=None, target=e.REVERB):
        info = dict(Voices=[dict(Plugins=[dict(ConnectionIndex=0), dict(ConnectionIndex=1), dict(ConnectionIndex=2)])],
                    Connections=[dict(Context=target+key(1)), dict(Context=key(4)+key(4))])
        out = dict(ReverbSend=send, ReverbGain=dict(UnconnectedValue=gain), MainSendPlugin=dict(VoiceIndex=0), OutputName="3p")
        return [("SoundGraphData", None, dict(Info=info)), ("FlatOutputNodeData", None, out)]

    def test_silent_gain_with_a_live_connection(self):
        self.assertEqual(e.wet_outputs(self.rows()), ["3p"])

    def test_normal_reverb_and_cut_connection_are_fine(self):
        self.assertEqual(e.wet_outputs(self.rows(gain=-26.0)), [])
        self.assertEqual(e.wet_outputs(self.rows(target=key(3))), [])


class Arrays(unittest.TestCase):
    def test_both_lengths_must_agree(self):
        for kept, faults in ((3, []), (4, [(1, 3, 4)])):
            raw = bytearray(64+32+24)  # header, padded table of two arrays, data: length word + 3 values
            struct.pack_into("<4I6H3I", raw, 0, 0xfb2d1ce, 96, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0)
            struct.pack_into("<3I", raw, 64+12, 4, 3, 0)
            struct.pack_into("<I", raw, 96, kept)
            self.assertEqual(e.array_counts(bytes(raw)), faults)


class Sounds(unittest.TestCase):
    def test_only_resident_chunks_count(self):
        rows = {"a": dict(size=5, bundles=[1, e.CATALOG]), "b": dict(size=7, bundles=[e.CATALOG]), "c": dict(size=9, bundles=[1])}
        self.assertEqual(e.resident_bytes(rows, {"a", "b"}), 5)


if __name__ == "__main__":
    unittest.main()
