"""Offline structural regressions using only invented bytes and tables."""
from pathlib import Path
import sys
import struct
import tempfile
import unittest
import uuid
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/bf1-weapon-mod/scripts"))
import audit_motion as mo
import audit_reload as au
from audio_ebx import decode
import weapon_checks as wc
from test_audit_ant import CLIP, bank, sample


def message(extra="", stream=None):
    b = bank(sample()) if stream is None else stream
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)
    header = f"# synthetic\nformat=4\nname=TEST_OWNER\ntemplate=Dummy\nroot={'a'*32}\nclip.Pose={CLIP.hex},1\n{extra}"
    return header.encode()+b"\0"+comp.compress(b)+comp.flush()


class Registration(unittest.TestCase):
    def test_same_count_wrong_coverage(self):
        expected = {"map_count": 2, "map_names": ["A", "B"]}
        self.assertEqual(wc.map_errors(["b", "a"], expected), [])
        errors = wc.map_errors(["A", "C"], expected)
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("Missing" in x and "b" in x for x in errors))
        self.assertTrue(any("Unexpected" in x and "c" in x for x in errors))
        self.assertTrue(wc.map_errors(["A", "a"], {}))
        self.assertFalse(wc.map_errors(["A", "C"], {"map_count": 2}))

    def test_exempt_requires_compatible_build(self):
        reg = wc.registration(message("exempt=Knife\n"))
        self.assertEqual((reg["exempt"], reg["extensions"]), ("Knife", ["exempt"]))
        for sha, errors in [(wc.PUBLIC, 1), (wc.RELEASE, 1), (wc.BETA, 0), (wc.KNIFE_LAB, 0)]:
            result = dict(packages=[dict(animation={"registrations": {"one": reg}})], errors=[], warnings=[])
            with patch.object(wc, "plugin_info", return_value={"sha256": sha, "build": "known"}):
                wc.plugin_match(result, "f.dll")
            self.assertEqual(len(result["errors"]), errors)
        for bad in ("exempt=\n", "exempt=A\nexempt=B\n"):
            with self.assertRaises(ValueError):
                wc.registration(message(bad))

    def test_ammo_poses(self):
        good = "ammo.bones=Wep_Extra4\nammo.0=Pose\nammo.1=Pose\n"
        reg = wc.registration(message(good))
        self.assertEqual(reg["extensions"], ["ammo.0", "ammo.1", "ammo.bones"])
        for sha, errors in [(wc.PUBLIC, 1), (wc.RELEASE, 1), (wc.BETA, 1), (wc.KNIFE_LAB, 1), (wc.LAB3, 0)]:
            result = dict(packages=[dict(animation={"registrations": {"one": reg}})], errors=[], warnings=[])
            with patch.object(wc, "plugin_info", return_value={"sha256": sha, "build": "known"}):
                wc.plugin_match(result, "f.dll")
            self.assertEqual(len(result["errors"]), errors)
        for bad in ("ammo.0=Pose\nammo.1=Pose\n", "ammo.bones=Wep_Extra4\nammo.0=Pose\nammo.2=Pose\n",
                    "ammo.bones=Wep_Extra4\nammo.0=Pose\nammo.1=Missing\n"):
            with self.assertRaises(ValueError):
                wc.registration(message(bad))

    @staticmethod
    def graph():
        import base64
        record = bytearray(112)
        struct.pack_into(">8sII", record, 0, b"GD.DATAb", len(record), 108)
        node = base64.b64encode(record).decode("ascii")
        data = message(f"node.member={node}|48:state\nnode.first=clip|Pose\nnode.third={node}|52:first\n"
                       f"bind.signal=1234|\nroute.Select=first\n")
        return data.replace(b"format=4", b"format=5", 1).replace(b"template=Dummy", b"world="+b"b"*32, 1)

    def test_native_and_anonymous_binding(self):
        reg = wc.registration(self.graph())
        self.assertEqual((reg["nodes"], reg["routes"], reg["relocations"]), (3, 1, 2))
        self.assertEqual(reg["world"], "b"*32)
        self.assertEqual(reg["extensions"], ["world"])

    def test_bad_graph(self):
        for old, new in [(b"format=5", b"format=4"), (b"b"*32, b"a"*32), (b"first=clip|Pose", b"first=clip|Missing"),
                         (b"Select=first", b"Select=missing"), (b"52:first", b"52:third|52:state"),
                         (b"52:first", b"108:member"), (b"48:state", b"48:missing"),
                         (b"node.member", b"node.other"), (b"bind.signal", b"bind.state")]:
            blob = self.graph()
            self.assertIn(old, blob)
            with self.subTest(old=old), self.assertRaises(ValueError):
                wc.registration(blob.replace(old, new, 1))

    def test_valid(self):
        r = wc.registration(message())
        self.assertEqual(r["actions"]["Pose"]["codec"], "FRAM")
        self.assertEqual(r["records"], 1)
        self.assertEqual(r["extensions"], [])

    def test_detect_unknown_or_missing(self):
        for extra in ["bad=1", "clip.Missing="+"0"*32+",10",
                      "name=SECOND", "alt.Other="+CLIP.hex, "alt.Pose="+CLIP.hex]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                wc.registration(message(extra))

    def test_damage(self):
        for b in [b"abc",message()+b".", message()[:-1],message(stream=bank(sample(),sample()))]:
            with self.assertRaises((ValueError,zlib.error)):
                wc.registration(b)

    def test_extensions_do_not_match_public_dll(self):
        ext = wc.extension_keys({"copy.A":"Z","rounds":"0:A","pick.bolt/A":"last","stage.A":"1","loop.A":"1"})
        self.assertEqual(ext, ["copy.A","pick.bolt/A","rounds","stage.A"])
        def result():
            return dict(packages=[dict(animation=dict(registrations={"one":{"extensions":ext}}))],
                        errors=[],warnings=[])
        for sha, expected in [(wc.PUBLIC, 1),(wc.RELEASE, 0),(wc.BRANCH,0)]:
            r = result()
            with patch.object(wc,"plugin_info",return_value={"sha256":sha,"build":"tested"}):
                wc.plugin_match(r,"f.dll")
            self.assertEqual(len(r["errors"]), expected)

    def test_raw_terminal_requires_actual_hold(self):
        data = bytearray(240)
        struct.pack_into(">I3H", data, 168,3,1,0,0)
        struct.pack_into(">Q",data,104,184)
        r = {"offset":0,"bytes":240,"nominal_frames":3}
        for a,expected in [((1,1,1),(False,True)),((1,2,2),(True,True)),((1,2,3),(True,False))]:
            struct.pack_into(">3f", data,200,*a)
            self.assertEqual(wc.raw_motion(data,r),expected)
        self.assertFalse(wc.raw_motion(data,dict(r,nominal_frames=4))[1])

    def test_shared_handler_is_not_collision(self):
        row = dict(kind="res",name="shared",index=0,handler=wc.REGISTER,sha1="aa")
        r = wc.analyze_overlap([("left",[row],{}),("right",[dict(row,sha1="ab")],{})])
        self.assertEqual(r["counts"]["merge_required"],1)
        self.assertFalse(r["errors"])
        r = wc.analyze_overlap([("left",[dict(row,handler=0)],{}),("right",[dict(row,handler=0,sha1="bb")],{})])
        self.assertEqual(len(r["review"]),1)

    def test_repeated_nonfirst_owner_and_reused_private_id(self):
        row = dict(kind="ebx",name="X",index=0,handler=wc.TABLE,sha1="aa")
        r = wc.analyze_overlap([("a",[row],{("unlock_id","123"):"left"}),
                                ("b",[row,dict(row,name="x")],{("unlock_id","123"):"right"})])
        self.assertEqual(len(r["errors"]),2)

    def test_branch_order_and_chamber(self):
        result = dict(firing_capacities=[1,11,11],closed_bolt=[1,1,1],unlock_capacities=[31],
                      unlock_check={"unlocks":4})
        self.assertEqual(wc.compare_expected(result,dict(firing=[1,11,11],closed_bolt=[1,1,1],
                                                         unlock_ammo=[31],unlock_count=4)),[])
        self.assertEqual(len(wc.compare_expected(result, dict(firing=[11,11,1],closed_bolt=[0]*3))),2)


class Audio(unittest.TestCase):
    def test_malformed_ebx_bounds(self):
        for b in [b"x",bytes(64), struct.pack("<4I6H3I",0x0FB2D1CE,0,64,0,1,1,0,1,1,0,0,0,0)+bytes(24)]:
            with self.assertRaises(ValueError):
                decode(b)

    def block(self, values=(0,321,-107)):
        return (struct.pack(">IBBHI",0x4800000c,0x12,0,48000,len(values))+
                struct.pack(">II",0x44000008+2*len(values),len(values))+
                struct.pack(f">{len(values)}h",*values)+b"\x45\0\0\x04")

    def test_pcm_measurement_and_corruption(self):
        s = self.block()
        r = au.pcm_info(s,1,3/48000)
        self.assertEqual((r["samples"],r["onset_ms"]),(3,.021))
        for b,c,n in [(s,2,3),(s,1,2),(s[:-1],1,3),(self.block((0,0,0)),1,3)]:
            with self.assertRaises(ValueError):
                au.pcm_info(b,c,n/48000)

    def test_variation_coverage(self):
        data=self.block()
        wav=dict(Chunks=[dict(ChunkSize=len(data))], ChannelCount=1,
                 RuntimeVariations=[dict(ChunkIndex=0,FirstSegmentIndex=0,SegmentCount=1,Weight=1)],
                 Segments=[dict(SamplesOffset=0,SegmentLength=3/48000)])
        self.assertEqual(len(au.wave_info(wav,data)),1)
        wav["RuntimeVariations"]*=2
        with self.assertRaises(ValueError):
            au.wave_info(wav,data)

    def test_gate_and_threshold_are_per_state(self):
        cue=[dict(onset_ms=.3,full_scale_samples=0)]
        limits=dict(tactical=[190,232],empty=[290])
        self.assertTrue(au.cue_warnings("tactical",4,1,cue,limits))
        self.assertTrue(au.cue_warnings("tactical",4,2,cue,limits))
        self.assertFalse(au.cue_warnings("tactical",4,16,cue,limits))
        self.assertTrue(au.cue_warnings("empty",1,1,cue,limits))
        self.assertTrue(au.cue_warnings("tactical",5,189,cue,limits))
        self.assertFalse(au.cue_warnings("3p",2,None,cue,limits))


class SoundRegistration(unittest.TestCase):
    def check(self, bundles, handler=0, extra=()):
        a, b = uuid.UUID(int=0x1234), uuid.UUID(int=0x5678)
        rows = [dict(kind="ebx",index=0,handler=handler,name="wave"),
                dict(kind="chunk",index=1,name=str(a),bundles=bundles),
                dict(kind="chunk",index=2,name=str(b),bundles=[7]), *extra]
        waves = [("SoundWaveAsset",None,dict(Chunks=[dict(ChunkId=a.bytes_le)]))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"synthetic.fbmod"
            path.write_bytes(b"x")
            with patch.object(wc,"payload",return_value=b"SoundWaveAsset\0"), \
                    patch.object(wc,"decode",return_value=waves):
                return wc.sound_registration(path,rows), str(a)

    def test_frosty_list_hash(self):
        self.assertEqual(wc.SOUND_LIST,0x5c4c462d)

    def test_weapon_bundle_alone_is_not_registered(self):
        result, name = self.check([7,8])
        self.assertEqual(result,dict(sounds=1,missing=[name]))

    def test_missing_is_error_on_base_and_warning_on_replace(self):
        summary = dict(file="one.fbmod",version="1",title="x",sha256="0")
        gap = dict(sounds=2,missing=["a"])
        world = dict(sha256="0",textures=["x/wcol"],errors=[],warnings=[])
        with patch.object(wc,"scan",return_value=(summary,[])), \
                patch.object(wc,"sound_registration",return_value=gap), \
                patch.object(wc.audit_world,"audit",return_value=(world,None)), \
                patch.object(wc,"read_owners",return_value=({},{},[],[])):
            for route, field in (("base","errors"),("replace","warnings")):
                found = wc.evaluate([(Path("one.fbmod"),dict(reload="manual"))],route)
                self.assertTrue(any("1/2 sound chunks" in x for x in found[field]))
                self.assertEqual(route == "replace",not found["errors"])

    def test_unreadable_replacement_is_reported_not_hidden(self):
        summary = dict(file="one.fbmod",version="1",title="x",sha256="0")
        with patch.object(wc,"scan",return_value=(summary,[])), \
                patch.object(wc,"sound_registration",side_effect=ValueError("bad")):
            found = wc.evaluate([(Path("one.fbmod"),{})],"replace")
            self.assertTrue(any("registration unverified" in x for x in found["warnings"]))
            self.assertTrue(wc.evaluate([(Path("one.fbmod"),{})],"base")["errors"])

    def test_listed_sound_passes_and_other_chunks_are_ignored(self):
        self.assertEqual(self.check([7,wc.SOUND_LIST])[0],dict(sounds=1,missing=[]))


class Motion(unittest.TestCase):
    def test_rigid_indices_and_invalid_layout(self):
        data = bytes(11)+bytes([1,0,0,0,255])
        self.assertEqual(list(mo.rigid(data,16,[6,8])),[8])
        for d,s,p in [(data,16,[6]),(data,16,[6,6]),(data,10,[6,8]),(bytes(16),16,[6,8])]:
            with self.assertRaises(ValueError):
                mo.rigid(d,s,p)

    def test_different_topology_not_interpreted(self):
        a = dict(vertices=2,faces=3,index_sha256="a",data_sha256="a",palette=(6,8))
        b = dict(a,data_sha256="b")
        same=mo.compare_mesh(a,b,[8,8],[6,8])
        self.assertEqual(same["reassigned"],{"6->8":1})
        self.assertFalse(mo.compare_mesh(a,dict(b,index_sha256="c"),[8,8],[6,8])["comparable"])

    def test_raw_dense_motion_only_report_changed_tracks(self):
        b=bytearray(200+3*16*68+68*2)
        struct.pack_into(">I6H",b,168,3,0,34,34,0,0,0)
        struct.pack_into(">Q",b,72,184)
        struct.pack_into(">68H",b,200,*range(68))
        start=200+68*2
        struct.pack_into(">Q",b,104,start-16)
        for k in range(3*68):
            struct.pack_into(">f",b,start+16*k+12,1.)
        def collect(d):
            raw=mo.raw_tracks(b,dict(offset=0,channels=68,channel_key="646df28d-b14a-7eee-0000-000000000000",
                                      nominal_frames=3,bytes=len(b)))
            return dict(raw,frames=3,sha256=d,layout="test")
        older=collect("a")
        struct.pack_into(">f",b,start+16*(68+36)+8,.012)
        # Opposite quaternion sign encodes the same orientation.
        struct.pack_into(">f",b,start+16*(68+2)+12,-1.)
        new=collect("b")
        self.assertEqual(new["channels"]["Wep_Slide.q"]["from_first_peak"],0)
        self.assertAlmostEqual(new["channels"]["Wep_Slide.t"]["from_first_peak"],12,places=4)
        self.assertEqual(mo.compare_track(new,older)["changed_slots"],[2,36])


if __name__=="__main__":
    unittest.main()

