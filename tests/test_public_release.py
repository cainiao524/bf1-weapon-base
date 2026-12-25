"""Offline contract checks for the public plugin, links and release allowlist."""
import importlib.util
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin/BF1WeaponBase"
spec = importlib.util.spec_from_file_location("release", PLUGIN / "tools/package_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class PublicReleaseTest(unittest.TestCase):
    def test_frosty_metadata(self):
        text = (PLUGIN / "src/Plugin.cs").read_text("utf-8-sig")
        for key, value in (("DisplayName", "bf1 weapon base"), ("Author", "cainiao524"),
                           ("Version", release.VERSION)):
            self.assertEqual(re.findall(r'Plugin'+key+r'\("([^"]+)"\)', text), [value])
        self.assertIn(release.DLL, (PLUGIN / "build.ps1").read_text("utf-8-sig"))
        self.assertEqual(text.count("RegisterCustomHandler("), 3)

    def test_release_names(self):
        root = (ROOT / "README.md").read_text("utf-8")
        for name in (release.DLL, release.ARCHIVE, "SHA256SUMS.txt"):
            self.assertIn(f"/releases/download/{release.VERSION}/{name}", root)

    def test_local_links(self):
        for name in release.FILES:
            if not name.endswith(".md"):
                continue
            page = ROOT / name
            for target in re.findall(r'\]\(([^)]+)\)', page.read_text("utf-8")):
                if "://" in target or target.startswith("#"):
                    continue
                path = (page.parent / unquote(target.split("#")[0])).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.exists(), (name, target))

    def test_skill_is_self_contained(self):
        names = set(release.FILES)
        self.assertEqual(len(names), len(release.FILES))
        for name in names:
            self.assertIn(Path(name).suffix, {".py", ".md", ".yaml"})
            self.assertTrue((ROOT / name).is_file(), name)
        for item in (ROOT / release.SKILL).rglob("*"):
            if item.suffix in {".py", ".yaml", ".md"} and item.name != "local.md":   # machine notes, git-ignored
                self.assertIn(item.relative_to(ROOT).as_posix(), names)

    def test_incorrect_binary_is_rejected(self):
        for data in (b"", b"MZ"+b"\0"*80):
            with self.assertRaises(ValueError):
                release.validate_dll(data)


if __name__ == "__main__":
    unittest.main()
