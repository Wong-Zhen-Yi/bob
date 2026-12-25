"""Patterns fixed to a part (mat space=part), bend() and the pictures a script names."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zlib

import check_glb

BOB = Path(os.environ.get("BOB", Path(__file__).resolve().parents[1] / "target/release/bob")).resolve()
SIZE = 64
VIEW = """
camera((0,-4,0),(0,0,0),fov=22)
world(color=(1,1,1))
render(size=(%d,%d),spp=8,frames=%d,ground=false,denoise=false,tonemap=none)
"""
PATTERNS = {
    "checker": 'color=(.9,.9,.9),shader=checker,color2=(.1,.1,.1),scale=3',
    "noise": 'color=(.9,.9,.9),shader=noise,color2=(0,0,0),scale=9',
    "wood": 'color=(.9,.9,.9),shader=wood,color2=(0,0,0),scale=5',
    "photo": 'texture="grid.hdr",tscale=.7',
}


def picture(coded=True, w=32, h=32):
    """A Radiance picture with a different colour in every corner of its grid."""
    px = [[(40 + 25 * (x // 8), 40 + 25 * (y // 8), 200 if (x // 8 + y // 8) % 2 else 20, 128) for x in range(w)] for y in range(h)]
    out = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h, w))
    for row in px:
        if coded:
            out += bytes([2, 2, w >> 8, w & 255])
            for c in range(4):
                out += bytes([w]) + bytes(p[c] for p in row)
        else:
            for p in row:
                out += bytes(p)
    return bytes(out)


def read_png(path):
    data, i, idat = Path(path).read_bytes(), 8, b""
    while i < len(data):
        n, kind = struct.unpack_from(">I4s", data, i)
        if kind == b"IHDR":
            w, h = struct.unpack_from(">II", data, i + 8)
        if kind == b"IDAT":
            idat += data[i + 8:i + 8 + n]
        i += 12 + n
    raw, rows, prev = zlib.decompress(idat), [], bytearray(w * 3)
    for y in range(h):
        line = raw[y * (w * 3 + 1):(y + 1) * (w * 3 + 1)]
        row = bytearray(line[1:])
        for x in range(w * 3):
            a, b, c = (row[x - 3] if x > 2 else 0), prev[x], (prev[x - 3] if x > 2 else 0)
            p = a + b - c
            paeth = min((a, b, c), key=lambda q: abs(p - q))
            row[x] = (row[x] + [0, a, b, (a + b) // 2, paeth][line[0]]) & 255
        rows.append(row)
        prev = row
    return [[tuple(r[x * 3:x * 3 + 3]) for x in range(w)] for r in rows]


def quarter_turn(im):
    n = len(im)
    return [[im[n - 1 - x][y] for x in range(n)] for y in range(n)]


def differ(a, b, inner=17):
    """Mean difference per channel in the middle of the picture, 0..255."""
    n = len(a)
    s = [abs(p - q) for y in range(inner, n - inner) for x in range(inner, n - inner) for p, q in zip(a[y][x], b[y][x])]
    return sum(s) / len(s)


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "grid.hdr").write_bytes(picture())

    def tearDown(self):
        self.tmp.cleanup()

    def bob(self, src, *args, ok=True):
        r = subprocess.run([BOB, "codex", *args, "-"], input=src, text=True, capture_output=True, cwd=self.dir, timeout=60)
        out = json.loads(r.stdout)
        self.assertIs(out["ok"], ok, out)
        return out

    def frames(self, src, n):
        self.bob(src + VIEW % (SIZE, SIZE, n), "--render", "f.png")
        return [read_png(self.dir / (f"f_{k:04d}.png" if n > 1 else "f.png")) for k in range(n)]

    def test_turn_carries_the_pattern(self):
        for name, mat in PATTERNS.items():
            for order in ("box(1,1,1) | mat('m',%s) | rot(0,[0,90][frame],0)", "box(1,1,1) | rot(0,[0,90][frame],0) | mat('m',%s)"):
                with self.subTest(name=name, order=order):
                    a, b = self.frames("p = " + order % (mat + ",space=part"), 2)
                    self.assertLess(differ(quarter_turn(a), b), 6)
                    a, b = self.frames("p = " + order % mat, 2)
                    self.assertGreater(differ(quarter_turn(a), b), 6, "the world pattern should slide")

    def test_move_carries_the_photo(self):
        src = "p = box(1,1,1) | mat('m',%s) | move([0,5.13][frame],0,0)\ncamera(([0,5.13][frame],-4,0),([0,5.13][frame],0,0),fov=22)\n" + (VIEW % (SIZE, SIZE, 2)).split("\n", 2)[2]
        for mat, stays in ((PATTERNS["photo"] + ",space=part", True), (PATTERNS["photo"], False)):
            self.bob(src % mat, "--render", "f.png")
            d = differ(*[read_png(self.dir / f"f_000{k}.png") for k in (0, 1)])
            (self.assertLess if stays else self.assertGreater)(d, 6)

    def test_world_is_still_the_default(self):
        for mat in PATTERNS.values():
            a = self.frames("p = box(1,1,1) | mat('m',%s) | rot(10,20,30)" % mat, 1)[0]
            b = self.frames("p = box(1,1,1) | mat('m',%s,space=world) | rot(10,20,30)" % mat, 1)[0]
            self.assertEqual(a, b)

    def test_cut_does_not_shift_the_pattern(self):
        a, b = self.frames("p = box(1,1,1) | cut(box(2,2,.3,at=(0,0,[2,.6][frame]))) | mat('m',%s,space=part)" % PATTERNS["checker"], 2)
        self.assertLess(differ(a, b, 22), 6)

    def test_bend(self):
        tube = "p = revolve([(0,-.5)]+[(.1,-.5+.05*i) for i in range(21)]+[(0,.5)],segs=24) | mat('m',space=part,%s) | bend([(0,0,-.5),(0,0,0),(0,0,.5)],%s,blend=.1)"
        out = self.bob(tube % (PATTERNS["checker"], "(0,90,0)"), "--solid", "--out", "t.glb")["parts"]["p"]
        self.assertAlmostEqual(out["bbox_max"][0], 0.5, places=6)
        self.assertAlmostEqual(out["bbox_min"][2], -0.5, places=6)
        self.assertEqual(check_glb.check(self.dir / "t.glb")[0], [])
        # The pattern coordinates in the file are those of the straight tube.
        data = (self.dir / "t.glb").read_bytes()
        n = struct.unpack_from("<I", data, 12)[0]
        doc = json.loads(data[20:20 + n])
        acc = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["_BOB_OWN"]]
        at = 28 + n + doc["bufferViews"][acc["bufferView"]]["byteOffset"]
        own = [struct.unpack_from("<3f", data, at + 12 * i) for i in range(acc["count"])]
        for axis, reach in ((0, .1), (1, .1), (2, .5)):
            self.assertAlmostEqual(max(p[axis] for p in own), reach, places=5)
            self.assertAlmostEqual(min(p[axis] for p in own), -reach, places=5)
        self.assertEqual(doc["materials"][0]["extras"]["bob_space"], "part")
        for turns, word in (("[(0,1,0),(0,1,0)]", "path of 4 points"), ("5", "turns"), ("[]", "turns")):
            self.assertIn(word, self.bob(tube % (PATTERNS["checker"], turns), ok=False)["error"])
        out = self.bob(tube % (PATTERNS["checker"], "(0,90,0)") + "|cut(box(.1,.1,.1))")
        self.assertIn("do bend() last", " ".join(out["log"]))

    def test_plain_files_have_no_extra_data(self):
        self.bob("p = box(1,1,1) | mat('m',%s)" % PATTERNS["noise"], "--out", "a.glb")
        self.assertNotIn(b"BOB_OWN", (self.dir / "a.glb").read_bytes())

    def test_space_is_checked(self):
        self.assertIn("space='local' is not one of world, part", self.bob("p = box(1,1,1)|mat('m',space=local)", ok=False)["error"])

    def test_pictures(self):
        src = "p = box(1,1,1) | mat('m',texture='%s',tscale=.7)" + VIEW % (SIZE, SIZE, 1)
        (self.dir / "plain.hdr").write_bytes(picture(coded=False))
        (self.dir / "short.hdr").write_bytes(picture()[:900])
        (self.dir / "photo.hdr").write_bytes(b"\xff\xd8\xff\xe0 not one")
        for name in ("grid", "plain"):
            self.bob(src % f"{name}.hdr", "--render", f"{name}.png")
        self.assertEqual((self.dir / "grid.png").read_bytes(), (self.dir / "plain.png").read_bytes())
        for name, word in (("gone", "can't open"), ("short", "cut short"), ("photo", "not a Radiance")):
            error = self.bob(src % f"{name}.hdr", "--render", "x.png", ok=False)["error"]
            self.assertIn(word, error)
            self.assertIn(f"{name}.hdr", error)


if __name__ == "__main__":
    unittest.main()
