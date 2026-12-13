"""Synthetic binary fixtures for audit_ant.py. No game files required."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import uuid

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "bf1-weapon-mod" / "scripts" / "audit_ant.py"
SPEC = importlib.util.spec_from_file_location("audit_ant", SCRIPT)
ant = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ant)

CLIP = uuid.UUID("00112233-4455-6677-8899-aabbccddeeff")
CHANNEL = uuid.UUID("ffeeddcc-bbaa-9988-7766-554433221100")


def sample(value=0.0):
    """One invented scalar pose with a minimal reflection wrapper."""
    r = bytearray(248)
    struct.pack_into(">8sII", r, 0, b"GD.DATAb", len(r), 232)
    struct.pack_into(">I", r, 36, 0x13FC15F6)
    struct.pack_into(">IIQIIQQ", r, 48, 1, 1, 108, 5, 5, 100, 112)
    r[88:104] = CLIP.bytes_le
    struct.pack_into(">III", r, 104, 1, 0, 0)
    r[116:121] = b"Pose\0"
    struct.pack_into(">f", r, 124, value)
    struct.pack_into(">I", r, 148, 0x709EFCCA)
    r[200:216] = CHANNEL.bytes_le
    r[216:220] = b"FRAM"
    struct.pack_into(">4I", r, 232, 3, 40, 56, 64)
    return bytes(r)


def bank(*records):
    body = b"".join(records)
    h = bytearray(72)
    struct.pack_into(">7I", h, 0, 0, 24, 0, len(records), len(records), len(body), 0)
    struct.pack_into(">8sII", h, 28, b"GD.STRMb", 44 + len(body), 512)
    struct.pack_into(">8sII", h, 44, b"GD.REFLb", 28, 24)
    return bytes(h) + body


class AuditTests(unittest.TestCase):
    def test_guid_order_and_static_span(self):
        r = ant.audit(bank(sample()))["clips"][0]
        self.assertEqual(r["clip_key"], str(CLIP))
        self.assertEqual(r["clip_storage_hex"], CLIP.bytes_le.hex())
        self.assertEqual(r["channel_key"], str(CHANNEL))
        self.assertEqual((r["channels"], r["nominal_span_seconds"]), (1, 0))

    def test_sample_change_but_fixed_identity(self):
        left = ant.audit(bank(sample(1.0)))
        right = ant.audit(bank(sample(0.5)))
        self.assertEqual(ant.compare(left, right)["changed_records"], 1)
        altered = bytearray(bank(sample()))
        altered[72 + 88] ^= 1
        with self.assertRaisesRegex(ValueError, "keys differ"):
            ant.compare(ant.audit(altered), right)

    def test_structural_failures(self):
        for pos, value in [(0, 3), (12, 2), (36, 0), (40, 100), (52, 20), (56, 60),
                           (72 + 8, 0), (72 + 12, 2), (72 + 60, 1000),
                           (72 + 124, 0x7F800000), (72 + 232, 8)]:
            with self.subTest(pos=pos):
                data = bytearray(bank(sample()))
                struct.pack_into(">I", data, pos, value)
                with self.assertRaises(ValueError):
                    ant.audit(data)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ant.audit(bank(sample(), sample()))
        self.assertTrue(ant.audit(bank())["warnings"])

    def test_cli_checks_map_and_baseline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chunk = root / "sample.chunk"
            chunk.write_bytes(bank(sample()))
            path = root / "routes.csv"
            path.write_text("map,clip_id,clip_key,clip_name,channel_key,channels,ticks\n"
                            f"level,7,{CLIP},Pose,{CHANNEL},1,1\n", encoding="utf-8")
            args = [str(chunk), "--baseline", str(chunk), "--routes", str(path)]
            for extra, expected in [([], 1), (["--expect-maps", "1"], 0)]:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(ant.main(args + extra), expected)
                self.assertEqual(json.loads(out.getvalue())["ok"], not expected)
            self.assertEqual(chunk.read_bytes(), bank(sample()))


if __name__ == "__main__":
    unittest.main()
