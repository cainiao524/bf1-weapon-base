"""Run the actual CLI over synthetic packages. No game, external service, or product data."""
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1]/"skills/bf1-weapon-mod/scripts"
sys.path.insert(0, str(SCRIPTS))
import weapon_job as job
from test_audit_fbmod import package


class Job(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp=Path(folder.name)
        self.root=self.tmp/"项目"
        self.path=self.tmp/"one.fbmod"
        self.path.write_bytes(package())

    def cli(self,*args,code=0):
        out=io.StringIO()
        with redirect_stdout(out),redirect_stderr(out):
            result=job.main(list(map(str,args)))
        self.assertEqual(result,code,out.getvalue()[:1500])
        return out.getvalue()

    def start(self, *rest):
        return self.cli("init",self.root,"--route","replace","--name","Test","--version","1.0",
                        "--package",self.path,*rest)

    def write_sheet(self, entries, src="checks.csv"):
        p=self.root/src
        with p.open(encoding="utf-8-sig",newline="") as inp:
            rows=list(csv.reader(inp))
        with p.open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(rows[0])
            for row in rows[1:]:
                writer.writerow(row[:5]+entries.get(row[0],["","",""]))

    def test_utf8_help_on_traditional_windows(self):
        r=subprocess.run([sys.executable,"-B",str(SCRIPTS/"weapon_job.py"),"init","-h"],
                          capture_output=True,env={**os.environ,"PYTHONIOENCODING":"cp950"})
        self.assertEqual(r.returncode,0)
        self.assertIn("--plugin",r.stdout.decode("utf8"))

    def test_default_inspect_no_side_effects(self):
        baseline=self.path.read_bytes()
        data=json.loads(self.cli("inspect","--route","replace","--json",self.path))
        self.assertEqual(data["errors"],[])
        self.assertTrue(data["warnings"])
        self.assertEqual(self.path.read_bytes(),baseline)
        self.assertEqual(list(self.tmp.iterdir()),[self.path])
        self.cli("inspect","--route","replace","--strict",self.path,code=1)
        self.cli("inspect",self.path,code=1)

    def test_selective_checks_per_variant_and_sight(self):
        b=self.tmp/"two.fbmod"
        b.write_bytes(package("other"))
        self.start("--package",b,"--variant","普通","--variant","快手","--feature","fast",
                   "--sight","机械","--sight","A","--feature","aux")
        r=job.Review(self.root)
        self.assertEqual(len(r.gates),len(r.index))
        for key in ("v1.sight.02","v2.sight_live.02","v2.aux","v2.aux_live",
                    "v1.mag_out","v1.empty_audio","speed","combo"):
            self.assertIn(key,r.index)
        self.assertNotIn("v1.bayonet",r.index)
        self.assertEqual(r.index["v2.sight.01"].subject,"快手")
        self.assertIn("机械",r.index["v2.sight.01"].text)

    def test_missing_file_reports_first_gap_and_writes_only_explicit_report(self):
        self.start()
        self.path.unlink()
        out=self.tmp/"report"
        r=json.loads(self.cli("check",self.root,"--json","--report",out,code=1))
        self.assertEqual(r["pending"][0],"scope")
        self.assertTrue(r["errors"])
        self.assertEqual(r["level"],"merge")
        self.assertTrue((out/"report.md").is_file())
        self.cli("check",self.root,"--report",out,code=2)

    def test_missing_and_repeated_variant_and_unsafe_form(self):
        self.cli("init",self.root,"--name","X","--version","1","--variant","A","--variant","a",code=2)
        self.assertFalse(self.root.exists())
        self.start()
        self.cli("init",self.root,"--name","X","--version","1",code=2)
        self.cli("form",self.root,"--sheet","../wrong.csv",code=2)
        self.assertFalse((self.tmp/"wrong.csv").exists())
        self.cli("form",self.root,"--sheet","more.csv")
        self.assertTrue((self.root/"more.csv").exists())

    def test_map_names_and_public_target(self):
        self.cli("init",self.root,"--name","Demo","--version","1.0","--feature","public_base",
                 "--package",self.path)
        p=self.root/job.PROJECT
        obj=json.loads(p.read_text("utf-8"))
        name="levels/frontend/ui_win32_antstate"
        obj["variants"][0]["expected"]={"map_names":[name],"map_count":1}
        job.validate(obj)
        for names in ([name, name.upper()], ["ui"], [], [name, "levels/mp/test_win32_antstate"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                obj["variants"][0]["expected"]["map_names"]=names
                job.validate(obj)
        from unittest.mock import patch
        with patch.object(job, "evaluate", return_value=dict(packages=[{}], errors=[], extensions=["rounds"])):
            self.assertTrue(job.Review(self.root).run("files")["errors"])
        with patch.object(job, "evaluate", return_value=dict(packages=[{}], errors=[], extensions=["rounds"],
                                                             plugin={"build": "0.2 public"})):
            self.assertFalse(job.Review(self.root).run("files")["errors"])

        for build, passes in [("0.2 public", False), ("0.3-lab1 Knife", False), ("0.2beta public", True), ("0.3-lab3 public", True)]:
            response = dict(packages=[{}], errors=[], extensions=["exempt"], plugin={"build": build})
            with patch.object(job, "evaluate", return_value=response):
                self.assertEqual(not job.Review(self.root).run("files")["errors"], passes)

    def test_wrong_expectation_and_unknown_field(self):
        self.start()
        p=self.root/job.PROJECT
        obj=json.loads(p.read_text("utf-8"))
        obj["variants"][0]["expected"]={"version":"3.0"}
        p.write_text(json.dumps(obj),"utf-8")
        self.assertTrue(job.Review(self.root).run("files")["errors"])
        obj["variants"][0]["expected"]={"verison":"1.0"}
        p.write_text(json.dumps(obj),"utf-8")
        self.cli("check",self.root,code=2)

    def test_early_notes_stale_binary_and_stale_proof(self):
        self.start()
        receipt=self.root/"proof.md"
        receipt.write_text("observed behaviour 1","utf-8")
        self.write_sheet({"scope":["pass",receipt.name,"known scope"],
                          "v1.model":["通过",receipt.name,"observed geometry"]})
        self.cli("seal",self.root)
        self.assertNotIn("v1.model",job.Review(self.root).run("files")["pending"])
        self.path.write_bytes(package(payload=b"rebuild"))
        r=job.Review(self.root).run("files")
        self.assertIn("v1.model",r["pending"])
        self.assertNotIn("scope",r["pending"])
        self.cli("seal",self.root,code=2)
        self.write_sheet({"v1.model":["通过",receipt.name,"compared again on version B"]})
        self.cli("seal",self.root)
        receipt.write_text("changed evidence","utf-8")
        r=job.Review(self.root).run("files")
        self.assertIn("v1.model",r["pending"])
        self.assertIn("scope",r["pending"])
        self.assertEqual(next(x["status"] for x in r["checks"] if x["id"]=="scope"),"已失效")

    def test_partial_failed_and_optional_evidence(self):
        self.start()
        (self.root/"r.txt").write_text("results")
        self.write_sheet({"v1.mag_out":["部分","r.txt","timing only"],
                          "v1.empty_audio":["未通过","r.txt","wave missing"],
                          "v1.reload_full":["不适用","r.txt","sealed single-shot"]})
        self.cli("seal",self.root)
        r=job.Review(self.root).run("files")
        self.assertIn("v1.mag_out",r["pending"])
        self.assertIn("v1.empty_audio",r["pending"])
        self.assertNotIn("v1.reload_full",r["pending"])
        self.assertFalse(r["ready"])

    def test_missing_proof_cannot_pass_or_skip(self):
        self.start()
        (self.root/"r.txt").write_text("notes")
        for row in [["pass","absent.log","checked"],["pass",str(self.path),"self reference"],
                    ["pass","checks.csv","self"],["pass","r.txt",""],["na","r.txt","skip all"]]:
            with self.subTest(row=row):
                self.write_sheet({"scope":["pass","r.txt","legitimate scope"], "v1.empty_audio":row})
                self.cli("seal",self.root,code=2)
                self.assertFalse((self.root/"evidence.json").exists())

    def test_registration_does_not_create_game_proof(self):
        self.start()
        (self.root/"r.txt").write_text("synthetic receipt")
        review=job.Review(self.root)
        self.write_sheet({g.key:["pass","r.txt","synthetic "+g.key] for g in review.gates if g.level=="files"})
        self.cli("seal",self.root)
        self.assertTrue(json.loads(self.cli("check",self.root,"--level","files","--json"))["ready"])
        r=json.loads(self.cli("check",self.root,"--level","game","--json",code=1))
        self.assertIn("clean",r["pending"])
        self.assertIn("live",r["pending"])
        self.assertIn("v1.empty_live",r["pending"])
        self.assertIn("selected",r["pending"])
        self.assertFalse(r["ready"])

    def test_ticket_and_plugin_must_still_match(self):
        dll=self.tmp/"x.dll"
        dll.write_bytes(b"MZ"+bytes(80))
        self.cli("init",self.root,"--name","A","--version","1.0","--package",self.path,"--plugin",dll)
        (self.root/"r.txt").write_text("plugin check")
        self.write_sheet({"base":["pass","r.txt","captured digest"]})
        self.cli("seal",self.root)
        r=job.Review(self.root)
        self.assertEqual(r.check_one(r.index["base"])["status"],"已登记")
        dll.write_bytes(b"MZ"+bytes(81))
        self.assertEqual(job.Review(self.root).check_one(r.index["base"])["status"],"已失效")
        self.assertEqual(json.loads(self.cli("plugin",dll))[0]["build"],"unknown")

    def test_manifest_and_archive_integration(self):
        z=self.tmp/"a.zip"
        with zipfile.ZipFile(z,"w") as out:out.write(self.path,"folder/one.fbmod")
        m=self.tmp/"mods.json"
        m.write_text(json.dumps([dict(file_name=self.path.name,name="Example",version="1.0")]),"utf-8")
        args=("inspect","--json","--route","replace","--zip",z,"--manifest",m,self.path)
        data=json.loads(self.cli(*args))
        self.assertEqual(data["archive"]["fbmods_verified"],1)
        self.assertEqual(data["manifest"],"matched_names_versions_order_only")
        self.path.write_bytes(package(payload=b"wrong!"))
        self.assertTrue(json.loads(self.cli(*args,code=1))["errors"])


if __name__ == "__main__":
    unittest.main()

