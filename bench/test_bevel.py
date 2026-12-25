"""Bevels on curved shells: closed, in one piece, and with every edge really rounded.

    BOB=target/release/bob python3 bench/test_bevel.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import re
import subprocess
import unittest

BOB = os.environ.get("BOB", Path(__file__).resolve().parents[1] / "target/release/bob")
JOBS = int(os.environ.get("BEVEL_JOBS", "4"))

# A quarter of an egg-shaped shell, 10 mm thick. Its sharp edges are about 2150 mm long.
SHELL = """units("mm")
def egg(a, b, c, t) = sphere(1, segs={}, rings={}) | scale(a + t, b + t, c + t)
_cut = box(600, 600, 600) | move(260, 0, 260)
_s = (egg(170, 175, 165, 8) - egg(170, 175, 165, -2)) * _cut
"""
EDGES = 2150.0
HOLE = " | cut(cyl(18, 500, segs=32) | rotate(0, 90, 0) | move(150, 0, 70))"
NOTCH = " | cut(box(60, 50, 50) | move(160, 0, -40)) | cut(box(60, 30, 40) | move(120, 60, 165))"


def shell(segs, rings, extra=""):
    return SHELL.format(segs, rings) + "_t = _s" + extra + "\n"


def tube(segs, r, t):
    return f'units("mm")\n_t = pipe({r + t}, {r}, 300, segs={segs}) * (box(400, 120, 90) | move(200, 0, 0))\n'


def torus(segs, rings):
    ring = "torus(120, {}, segs=%d, rings=%d)" % (segs, rings)
    return f'units("mm")\n_t = ({ring.format(40)} - {ring.format(34)}) * (box(200, 160, 100) | move(140, 0, 30))\n'


def bowl(segs, rings, x, y, z, t, unit="mm"):
    """An ellipsoid shell cut by a tilted box."""
    k = 0.001 if unit == "m" else 1
    size = lambda *v: ", ".join("%.9g" % (q * k) for q in v)
    ball = f"sphere(1, segs={segs}, rings={rings}) | scale"
    return (f'units("{unit}")\n_o = {ball}({size(x, y, z)})\n_i = {ball}({size(x - t, y - t, z - t)})\n'
            f"_t = (_o - _i) * (box({size(x * 4, y * 1.3, z * 1.1)}) | rotate(0, 10, 20) | move({size(x * 2.3, 5, 7)}))\n")


def bob(source, *args):
    run = subprocess.run([BOB, "codex", *args, "-"], text=True, input=source, capture_output=True, timeout=120)
    return json.loads(run.stdout)


def removed(w, segs):
    """Cross-section a bevel of a right-angled edge takes away."""
    return w * w * (1 - segs / 2 * math.sin(math.pi / 2 / segs))


class BevelTests(unittest.TestCase):
    def bevel(self, source, w, segs, sel="convex", after=""):
        """The part before and after, with everything but the volume checked."""
        report = bob(source + f"raw = _t{after}\nrim = _t | bevel({sel}, {w}, segs={segs}){after}\n")
        self.assertTrue(report["ok"], report)
        raw, rim = report["parts"]["raw"], report["parts"]["rim"]
        self.assertTrue(raw["watertight"], raw)
        self.assertTrue(rim["watertight"], rim)
        self.assertEqual(rim["components"], raw["components"], rim)
        self.assertEqual(rim["genus"], raw["genus"], rim)
        for line in report["log"]:
            # A few edges may stay sharp, but only a few, and never without saying so.
            found = re.fullmatch(r"bevel: (\d+) of (\d+) edges left sharp \(.*\)", line)
            self.assertTrue(found, line)
            self.assertLess(int(found[1]), max(2, 0.03 * int(found[2])), line)
        return raw, rim

    def each(self, cases, check):
        with ThreadPoolExecutor(JOBS) as pool:
            for name, future in [(name, pool.submit(check, *case)) for name, case in cases.items()]:
                with self.subTest(name):
                    future.result()

    def rounded(self, source, w, segs, sel="convex"):
        """A piece of SHELL loses what rounding all its edges takes away."""
        raw, rim = self.bevel(source, w, segs, sel)
        ratio = (raw["volume"] - rim["volume"]) / (EDGES * removed(w, segs))
        self.assertGreater(ratio, 0.85)
        self.assertLess(ratio, 1.2)

    def thinner(self, source, w, segs, sel="convex", after=""):
        raw, rim = self.bevel(source, w, segs, sel, after)
        lost = 1 - rim["volume"] / raw["volume"]
        self.assertGreater(lost, 0.0002)
        self.assertLess(lost, 0.02)

    def test_sizes(self):
        # 128 x 64 (13,100 triangles) once came out open and in two pieces.
        sizes = [(32, 16), (48, 24), (64, 32), (80, 40), (96, 48), (100, 37), (112, 56), (128, 64)]
        self.each({f"{a} x {b}": (shell(a, b), 1.5, 2) for a, b in sizes}, self.rounded)

    def test_radii_and_segments(self):
        bevels = [(0.5, 1), (0.8, 3), (1.5, 1), (1.5, 4), (2.5, 2), (4, 4)]
        self.each({f"{a} segs, w={w} segs={s}": (shell(a, a // 2), w, s)
                   for a in (64, 128) for w, s in bevels}, self.rounded)

    def test_holes_and_notches(self):
        extras = {"hole": HOLE, "notches": NOTCH, "both": HOLE + NOTCH}
        self.each({f"{name} {a} {sel}": (shell(a, a // 2, extra), 1.2, 3, sel)
                   for name, extra in extras.items() for a in (48, 128) for sel in ("convex", "all")}, self.thinner)

    def test_curvatures(self):
        self.each({
            "tube": (tube(96, 100, 8), 1.5, 3), "fine tube": (tube(256, 100, 8), 1.5, 3),
            "thin tube": (tube(180, 150, 3), 0.8, 2), "torus": (torus(96, 32), 1.2, 2),
            "tight bowl": (bowl(96, 48, 60, 90, 140, 5), 1.0, 2), "tight bowl, all": (bowl(96, 48, 60, 90, 140, 5), 1.4, 4, "all"),
            "flat bowl": (bowl(72, 36, 300, 250, 120, 4), 1.0, 2), "round bowl": (bowl(128, 64, 80, 80, 80, 3), 1.0, 2),
            "metres": (bowl(96, 48, 60, 90, 140, 5, "m"), 0.001, 2)}, self.thinner)

    def test_cut_after_bevel(self):
        later = {"hole": " | cut(cyl(5, 900, segs=24) | rotate(0, 90, 0) | move(0, 3, 7))",
                 "slot": " | cut(box(900, 9, 8) | move(0, -21, 11))",
                 "half": " | cut(box(900, 900, 900) | move(0, 462.3, 0))",
                 "pin": " | add(cyl(4, 60, segs=20) | rotate(0, 90, 0) | move(140, 13, 17))"}
        self.each({f"{name} {a}": (shell(a, a // 2), 1.5, 2, "convex", after)
                   for name, after in later.items() for a in (48, 64, 96)}, self.thinner)

    def test_reported_shell_passes_solid(self):
        report = bob(shell(128, 64) + "rim = _t | bevel(convex, 1.5, segs=2)\n", "--solid")
        self.assertTrue(report["ok"], report)
        self.assertLess(report["elapsed_ms"], 15000)


if __name__ == "__main__":
    unittest.main()
