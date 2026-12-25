import importlib.util
import struct
import unittest
import uuid
from pathlib import Path

spec = importlib.util.spec_from_file_location("registration", Path(__file__).parents[1] / "plugin/BF1WeaponBase/tools/registration.py")
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)
RAW, DCT = 0xE614683A, 0xF8FF03E3


def record(kind, key, size=240):
    b = bytearray(size)
    b[:8] = b"GD.DATAb"
    struct.pack_into(">I", b, 8, size)
    struct.pack_into(">I", b, 36, kind)
    b[reg.GID[kind]:reg.GID[kind] + 16] = uuid.UUID(bytes=key).bytes_le
    return bytes(b)


def stream(*records):
    b = bytearray(60)
    b[28:36], b[44:52] = b"GD.STRMb", b"GD.REFLb"
    struct.pack_into(">I", b, 52, 16)
    b += b"".join(records)
    struct.pack_into(">I", b, 36, len(b) - 28)
    return bytes(b)


A, B, C = (bytes([i]) * 8 + bytes(8) for i in (1, 2, 3))
TEXT = f"format=4\nname=T1\ntemplate=BerettaM1918\nroot={'ab' * 16}\nclip.Deploy={A.hex()},54\nclip.Fire={B.hex()},10\nalt.Fire={C.hex()}\nmute.Layer/2=1\n"
DATA = stream(record(RAW, A), record(DCT, B), record(RAW, C, 260))


class RegistrationTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(reg.unpack(reg.pack(TEXT, DATA)), (TEXT, DATA))
        self.assertEqual([v[0] for v in reg.clips(DATA).values()], ["RAW", "DCT", "RAW"])

    def test_missing_clip(self):
        with self.assertRaisesRegex(ValueError, "no clip in the stream"):
            reg.pack(TEXT, stream(record(RAW, A), record(DCT, B)))

    def test_stand_in_must_be_raw(self):
        with self.assertRaisesRegex(ValueError, "must be a RAW"):
            reg.pack(TEXT, stream(record(RAW, A), record(DCT, B), record(DCT, C)))

    def test_reports_clips_without_stand_in(self):
        text = "\n".join(x for x in TEXT.splitlines() if not x.startswith("alt."))
        self.assertEqual(reg.check(reg.fields(text), reg.clips(DATA)), ["Fire"])

    def test_bad_text(self):
        for bad in ("name=X\n", TEXT + "colour=red\n", TEXT + "name=T1\n", TEXT + "oops\n"):
            with self.assertRaises(ValueError):
                reg.fields(bad)

    def test_copied_player_needs_its_own_clip(self):
        reg.fields(TEXT + "rounds=1:Fire,0:Fire\npick.bolt/Fire=last\nstage.Fire=10,20\n")
        with self.assertRaisesRegex(ValueError, "has no clip.New"):
            reg.check(reg.fields(TEXT + "copy.New=Fire\n"), reg.clips(DATA))

    def test_exempt(self):
        extra = "exempt=Knife\n"
        self.assertEqual(reg.unpack(reg.pack(TEXT+extra, DATA)), (TEXT+extra, DATA))
        for bad in ("exempt= \n", extra+extra):
            with self.assertRaises(ValueError):
                reg.fields(TEXT+bad)

    def test_bad_stream(self):
        with self.assertRaises(ValueError):
            reg.clips(DATA[:-1])


if __name__ == "__main__":
    unittest.main()
