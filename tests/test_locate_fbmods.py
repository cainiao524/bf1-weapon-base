"""Synthetic packages exercise location, ordering and full-byte comparisons."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_audit_fbmod import SCRIPT, package


class LocationChecks(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        root = Path(sandbox.name)
        self.out, self.mods = root / "当前使用", root / "bf1"
        self.out.mkdir()
        self.mods.mkdir()
        self.manifest = root / "mods.json"
        for folder in (self.out, self.mods):
            (folder / "A.fbmod").write_bytes(package())
            (folder / "B.FBMOD").write_bytes(package("b"))
        (self.out / "旧版").mkdir()
        (self.out / "旧版" / "A.fbmod").write_bytes(b"older")
        (self.mods / "unused.fbmod").write_bytes(b"unrelated")
        self.entries = [dict(file_name=x, name="Example", version="1.0")
                        for x in ("B.FBMOD", "A.fbmod")]

    def run_tool(self, *args, status=0, with_profile=True):
        self.manifest.write_text(json.dumps(self.entries), encoding="utf-8-sig")
        cmd = [sys.executable, "-B", str(SCRIPT.with_name("locate_fbmods.py")),
               "--output-dir", str(self.out), *args]
        if with_profile:
            cmd += ["--mods-dir", str(self.mods), "--manifest", str(self.manifest)]
        r = subprocess.run(cmd, encoding="utf8", capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "cp950"})
        self.assertEqual(r.returncode, status, r.stdout + r.stderr)
        if status == 2:
            self.assertIn("Locate failed:", r.stderr)
            return
        return json.loads(r.stdout)["files"]

    def test_selected_different_order_and_disabled(self):
        self.entries[0]["file_name"] = str(self.mods / "B.FBMOD")
        (self.out / "另选.fbmod").write_bytes(package())
        rows = self.run_tool("--verify")
        self.assertEqual([r["order"] for r in rows], [1, 2, None])
        self.assertEqual([Path(r["output"]["path"]).name for r in rows],
                         ["B.FBMOD", "A.fbmod", "另选.fbmod"])
        self.assertIsNone(rows[2]["imported"])
        self.assertTrue(all(not r["issues"] for r in rows))
        self.assertEqual(rows[0]["imported"]["sha256"], rows[0]["output"]["sha256"])

    def test_unselected_import_and_selected_extra(self):
        self.entries = self.entries[1:]
        (self.out / "A.fbmod").unlink()
        rows = self.run_tool()
        self.assertIsNone(rows[0]["output"])
        self.assertEqual(rows[0]["order"], 1)
        self.assertIsNone(rows[1]["order"])
        self.assertTrue(rows[1]["imported"])

    def test_all_imports_and_relative_basename(self):
        self.entries[1]["file_name"] = r".\A.fbmod"
        (self.mods / "unused.fbmod").write_bytes(package("unused"))
        rows = self.run_tool("--all-imports")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[2]["file"], "unused.fbmod")
        self.assertIsNone(rows[2]["order"])
        self.assertIsNone(rows[2]["output"])
        self.assertEqual(rows[2]["imported"]["version"], "1.0")
        self.run_tool("--all-imports", with_profile=False, status=2)

    def test_same_version_changed_bytes_and_missing_import(self):
        (self.mods / "B.FBMOD").write_bytes(package("b", b"change"))
        (self.mods / "A.fbmod").unlink()
        rows = self.run_tool(status=1)
        self.assertEqual(rows[0]["issues"], ["different_bytes"])
        self.assertEqual(rows[1]["issues"], ["missing_import"])

    def test_wrong_manifest_version_and_path(self):
        self.entries[0]["version"] = "9.9"
        self.entries[1]["file_name"] = r"..\other\A.fbmod"
        rows = self.run_tool(status=1)
        self.assertEqual(rows[0]["issues"], ["manifest_metadata_differs"])
        self.assertEqual(rows[1]["issues"], ["manifest_path_differs"])

    def config(self, value, selected="Default"):
        path = self.out.parent / "manager_config.json"
        data = dict(Options=dict(SelectedPack=selected), Packs={"Default": value, "空组合": ""})
        path.write_text(json.dumps(dict(Games=dict(bf1=data))), encoding="utf-8-sig")
        return ["--config", str(path)]

    def test_config_uses_enabled_order_and_keeps_disabled_visible(self):
        args = self.config("b.fbmod:True|未用.fbmod:False|A.fbmod:true")
        rows = self.run_tool(*args)
        self.assertEqual([r["config_order"] for r in rows], [1, 2, None])
        self.assertEqual([r["enabled"] for r in rows], [True, True, False])
        self.assertIsNone(rows[-1]["imported"])
        rows = self.run_tool(*args, "--pack", "空组合", status=1)
        self.assertTrue(all(r["issues"] == ["not_enabled_in_config"] for r in rows))

    def test_config_diff_and_missing_active_import(self):
        rows = self.run_tool(*self.config("A.fbmod:True|B.fbmod:False|C.fbmod:True"), status=1)
        self.assertEqual(rows[0]["issues"], ["not_enabled_in_config"])
        self.assertEqual(rows[1]["issues"], ["order_differs"])
        self.assertEqual(rows[2]["issues"], ["missing_from_manifest", "missing_import"])
        self.assertIsNone(rows[2]["order"])
        self.assertEqual(rows[2]["file"], "C.fbmod")

    def test_config_without_manifest_and_invalid_rows(self):
        rows = self.run_tool(*self.config("A.fbmod:True"), "--mods-dir", str(self.mods), with_profile=False)
        self.assertIsNone(rows[0]["order"])
        self.assertEqual(rows[0]["config_order"], 1)
        for value in ("..\\A.fbmod:True", "A.fbmod:yes", "A.fbmod:True|a.fbmod:False", "a.fbcollection:True"):
            with self.subTest(value=value):
                self.run_tool(*self.config(value), status=2)
        self.run_tool(*self.config("", selected="missing"), status=2)
        self.run_tool("--pack", "Default", status=2)

    def test_strict_delivery_and_explicit_extra_directory(self):
        other = self.out.parent / "配套"
        other.mkdir()
        (self.out / "A.fbmod").rename(other / "A.fbmod")
        rows = self.run_tool("--require-output", status=1)
        self.assertEqual(rows[1]["issues"], ["missing_output"])
        args = ["--extra-output-dir", str(other), "--require-output"]
        rows = self.run_tool(*args)
        self.assertEqual(Path(rows[1]["output"]["path"]), other / "A.fbmod")
        (self.out / "a.fbmod").write_bytes(package())
        self.run_tool(*args, status=2)
        self.run_tool("--require-output", with_profile=False, status=2)

    def test_unknown_profile_and_bad_input(self):
        rows = self.run_tool(with_profile=False)
        self.assertTrue(all(r["order"] is None and not r["imported"] for r in rows))
        self.entries.append(self.entries[0])
        self.run_tool(status=2)
        (self.out / "broken.fbmod").write_bytes(b"bad")
        self.run_tool(status=2, with_profile=False)


if __name__ == "__main__":
    unittest.main()
