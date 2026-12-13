"""Fully synthetic Frosty v5 fixtures. No game or Frosty installation required."""
from hashlib import sha1
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "bf1-weapon-mod" / "scripts" / "audit_fbmod.py"


def package(key="example", payload=b"sample", kind=1, index=0):
    meta = b"\x03bf1" + struct.pack("<I", 42)
    meta += b"\0".join([b"Example", b"Tester", b"Test", b"1.0", b"Description", b"", b""])
    meta += struct.pack("<IBi", 1, kind, index) + key.encode() + b"\0"
    if index >= 0:
        meta += sha1(payload).digest() + struct.pack("<QBI", len(payload), 0, 0) + b"\0"
    meta += struct.pack("<I", 0)
    if kind == 2:
        meta += struct.pack("<IQI", 0x51A3C853, 8, 0)
    table = struct.pack("<QQ", 0, len(payload)) if index >= 0 else b""
    header = struct.pack("<8sIQI", b"FROSTY\0\1", 5, 24 + len(meta), int(index >= 0))
    return header + meta + table + (payload if table else b"")


class PackageChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a = self.root / "01.fbmod"
        self.b = self.root / "02.fbmod"
        self.a.write_bytes(package())
        self.b.write_bytes(package("other"))

    def check(self, *arguments, code=0):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *map(str, arguments)],
            text=True, capture_output=True, encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "cp950"})
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        if code != 2:
            return json.loads(result.stdout)
        self.assertIn("Audit failed:", result.stderr)
        return result.stderr

    def test_pair_and_manifest_order(self):
        z = self.root / "pair.zip"
        m = self.root / "mods.json"
        with zipfile.ZipFile(z, "w") as archive:
            archive.writestr("说明.txt", "test")
            for p in (self.a, self.b):
                archive.write(p, "folder/" + p.name)
        m.write_text(json.dumps([dict(file_name=p.name, name="Example", version="1.0")
                                 for p in (self.a, self.b)]), encoding="utf-8-sig")
        result = self.check("--manifest", m, "--zip", z, "--disjoint", self.a, self.b)
        self.assertEqual(result["zip"]["other_files_not_checked"], ["说明.txt"])
        self.assertTrue(all(p["packed_sha1_checked"] for p in result["packages"]))
        self.assertIn("order", self.check("--manifest", m, self.b, self.a, code=2))
        self.b.write_bytes(package("other", b"change"))
        self.assertIn("SHA-256", self.check("--zip", z, self.a, self.b, code=2))

    def test_overlaps_and_references(self):
        for version, status in ((package("EXAMPLE"), "same_payload"),
                                (package("example", b"other"), "different_payloads"),
                                (package(index=-1), "shared_reference")):
            self.b.write_bytes(version)
            report = self.check("--disjoint", self.a, self.b, code=1)
            self.assertEqual(report["overlaps"][0]["status"], status)

    def test_map_bank_and_independent_resource(self):
        self.a.write_bytes(package("levels/mp/test_win32_antstate", kind=2))
        self.b.write_bytes(package("weapons/test_win32_antstate", kind=2))
        report = self.check("--verify", "--no-map-ant", self.a, self.b, code=1)
        self.assertEqual([p["level_ant_resources"] for p in report["packages"]], [1, 0])
        self.assertEqual(report["packages"][0]["level_ant_stored_bytes"], 6)

    def test_reject_corruption(self):
        for bad in (package()[:15], package()[:-1], package(index=1),
                    package()[:-1] + b"!", package().replace(b"bf1", b"bf4", 1)):
            self.a.write_bytes(bad)
            self.check("--verify", self.a, code=2)


if __name__ == "__main__":
    unittest.main()
