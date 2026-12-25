"""Faces that almost touch, the limits for one part, loft and hull.

    BOB=target/release/bob python3 bench/test_near.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import subprocess
import time
import unittest

BOB = os.environ.get("BOB", str(Path(__file__).resolve().parents[1] / "target/release/bob"))
JOBS = int(os.environ.get("NEAR_JOBS", "3"))


def bob(source, *args):
    run = subprocess.run([BOB, "codex", *args, "-"], text=True, input=source, capture_output=True, timeout=90)
    return json.loads(run.stdout)


class Guard:
    """A 10 mm shell round a limb: three rings of tilted facets, whose planes meet at the same
    corners only if the numbers in the script are exact. `digits` rounds them."""

    def __init__(self, seed):
        r = random.Random(seed)
        self.n = r.choice([8, 10, 12, 14])
        self.a = [math.radians(i * 360 / self.n + r.uniform(-4, 4)) for i in range(self.n)]
        self.s = [0, 0.1, 0.2, 0.32]
        size = [r.uniform(0.07, 0.12) for _ in self.s]
        wide = r.uniform(1, 1.4)
        self.h = [[b * math.hypot(math.cos(k) * wide, math.sin(k)) for k in self.a] for b in size]
        self.w = r.uniform(0.04, 0.08)

    def rings(self, t):
        """Distance of every facet at every level, moved out by t."""
        s, h, last = self.s, self.h, len(self.s) - 1
        out = []
        for i in range(len(s)):
            by = [j for j in (i - 1, i) if 0 <= j < last]
            out.append([h[i][k] + t * sum(math.hypot(1, (h[j + 1][k] - h[j][k]) / (s[j + 1] - s[j])) for j in by) / len(by)
                        for k in range(self.n)])
        return out

    def script(self, digits, bevel=""):
        f = lambda x: f"{x:.{digits}f}"

        def body(t, over):
            z, s, rows = self.rings(t), self.s, []
            for i in range(len(s) - 1):
                facets = []
                for k in range(self.n):
                    slope = (z[i + 1][k] - z[i][k]) / (s[i + 1] - s[i])
                    d = (z[i][k] - slope * s[i]) / math.hypot(1, slope)
                    facets.append(f"(box(8,8,8,at=(-4,0,0))|move({f(d)},0,0)|rot(0,{f(math.degrees(math.atan(slope)))},0)"
                                  f"|rot(0,0,{f(math.degrees(self.a[k]))}))")
                lo = s[i] - (over if i == 0 else 0)
                hi = s[i + 1] + (over if i == len(s) - 2 else 0)
                rows.append("(" + "*".join(facets + [f"box(8,8,{f(hi - lo)},z0={f(lo)})"]) + ")")
            return "(" + "+".join(rows) + ")"

        w = self.w
        front = f"(extrude2d([({f(-w)},.03),({f(w)},.05),({f(w * .8)},.27),({f(-w * .7)},.29)],0,4)|rot(90,0,0))"
        return f"guard = ({body(.01, 0)}-{body(0, .06)})*{front}{bevel}\n"

    def volume(self):
        """By slices: each level is a convex outline less a convex outline."""
        def clip(p, c, s, d):
            out = []
            for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]):
                e, g = c * x0 + s * y0 - d, c * x1 + s * y1 - d
                if e <= 0:
                    out.append((x0, y0))
                if e < 0 < g or g < 0 < e:
                    u = e / (e - g)
                    out.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u))
            return out

        def area(p):
            return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2 if len(p) > 2 else 0

        w, outer, inner, total = self.w, self.rings(.01), self.rings(0), 0
        front = [(-w, .03), (w, .05), (w * .8, .27), (-w * .7, .29)]
        cuts = sorted({.03, .05, .1, .2, .27, .29, *(.03 + .26 * i / 40 for i in range(41))})
        for lo, hi in zip(cuts, cuts[1:]):
            for x, g in ((-.7745966692, 5 / 9), (0, 8 / 9), (.7745966692, 5 / 9)):
                z = (lo + hi) / 2 + (hi - lo) / 2 * x
                i = sum(z > q for q in self.s[1:-1])
                t = (z - self.s[i]) / (self.s[i + 1] - self.s[i])
                xs = [x0 + (x1 - x0) * (z - z0) / (z1 - z0) for (x0, z0), (x1, z1) in zip(front, front[1:] + front[:1])
                      if z0 <= z < z1 or z1 <= z < z0]
                if len(xs) < 2:
                    continue
                p = [(min(xs), -4), (max(xs), -4), (max(xs), 0), (min(xs), 0)]
                for k in range(self.n):
                    p = clip(p, math.cos(self.a[k]), math.sin(self.a[k]), outer[i][k] * (1 - t) + outer[i + 1][k] * t)
                q = p
                for k in range(self.n):
                    q = clip(q, math.cos(self.a[k]), math.sin(self.a[k]), inner[i][k] * (1 - t) + inner[i + 1][k] * t)
                total += (area(p) - area(q)) * g * (hi - lo) / 2
        return total


class NearTests(unittest.TestCase):
    def sweep(self, digits, seeds, bevel=""):
        guards = [Guard(s) for s in seeds]
        with ThreadPoolExecutor(JOBS) as ex:
            return guards, [r["parts"]["guard"] | {"log": r["log"]} for r in ex.map(lambda g: bob(g.script(digits, bevel), "--part-seconds", "30"), guards)]

    def test_exact_numbers(self):
        guards, parts = self.sweep(14, range(40))
        for i, (g, p) in enumerate(zip(guards, parts)):
            with self.subTest(seed=i):
                self.assertTrue(p["watertight"])
                self.assertAlmostEqual(p["volume"] / g.volume(), 1, delta=1e-4)

    def test_rounded_numbers(self):
        # Before the repair 13 of 60 such shells came out closed at 6 digits.
        for digits, off in ((7, 1e-3), (6, 2e-3), (5, 1e-2)):
            guards, parts = self.sweep(digits, range(40))
            closed = [(g, p) for g, p in zip(guards, parts) if p["watertight"]]
            with self.subTest(digits=digits):
                self.assertGreaterEqual(len(closed), 38)
                for g, p in closed:
                    self.assertAlmostEqual(p["volume"] / g.volume(), 1, delta=off)
                for g, p in zip(guards, parts):
                    if not p["watertight"]:
                        self.assertTrue(any("guard: NOT CLOSED near" in l for l in p["log"]), p["log"])
                        # The same words come with the refusal when closed solids are asked for.
                        r = subprocess.run([BOB, "codex", "--solid", "-"], text=True, input=g.script(digits, ""), capture_output=True, timeout=90)
                        self.assertIn("guard: NOT CLOSED near", json.loads(r.stdout)["error"])

    def test_rounding_ends(self):
        start = time.time()
        _, parts = self.sweep(6, range(24), "|bevel(convex,0.0025,segs=1)")
        self.assertGreaterEqual(sum(p["watertight"] for p in parts), 22)
        self.assertLess(time.time() - start, 60)

    def test_joined_faces_are_reported(self):
        r = bob("a = box(1,1,1) + (box(1,1,1)|move(0,0,1.0000004))\n")
        p = r["parts"]["a"]
        self.assertTrue(p["watertight"])
        r = bob("a = box(1,1,1) - box(1,1,1,at=(0.5000003,0.25,0.25))\n")
        self.assertTrue(r["parts"]["a"]["watertight"])

    def test_small_details_stay(self):
        # A step of 0.2 mm on a metre, and a sheet thinner than the repair's reach.
        r = bob("a = box(1,1,1) + box(1,1,.0002,z0=.5)\nb = box(1,1,1) + box(1,1,.00001,z0=.5)\n")
        for part, z in (("a", .5002), ("b", .50001)):
            self.assertAlmostEqual(r["parts"][part]["bbox_max"][2], z, places=9)
            self.assertEqual(r["log"], [])


class LimitTests(unittest.TestCase):
    BIG = "ok = box(1,1,1)\nhuge = sphere(1,segs=1500,rings=1500) - sphere(.9,segs=1500,rings=1500)\n"

    def test_very_long_expression(self):
        # Windows gives a program little stack by itself.
        out = bob("a = box(9,9,1)" + "|move(0.001,0,0)" * 4000)
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(out["parts"]["a"]["bbox_min"][0], -0.5, places=6)

    def test_time(self):
        start = time.time()
        r = bob(self.BIG, "--part-seconds", "1")
        self.assertFalse(r["ok"])
        self.assertTrue(r["stopped"])
        self.assertIn("huge: stopped", r["error"])
        self.assertIn("longer than 1 s", r["error"])
        self.assertLess(time.time() - start, 10)

    def test_memory(self):
        r = bob(self.BIG, "--part-memory", "150")
        self.assertIn("huge: stopped", r["error"])
        self.assertIn("more than 150 MB", r["error"])

    def test_each_part_has_its_own_time(self):
        part = "p{0} = sphere(1,segs=300,rings=300) - sphere(.9,segs=300,rings=300)\n"
        one = time.time()
        self.assertTrue(bob(part.format(0))["ok"])
        one = time.time() - one
        limit = max(1, math.ceil(one * 2))
        self.assertTrue(bob("".join(part.format(i) for i in range(4)), "--part-seconds", str(limit))["ok"])


class SolidTests(unittest.TestCase):
    def part(self, source):
        r = bob(source)
        self.assertTrue(r["ok"], r)
        p = r["parts"]["a"]
        self.assertTrue(p["watertight"])
        self.assertEqual(p["components"], 1)
        return p

    def test_loft(self):
        ring = "[(cos(radians(i*30))*{0}, sin(radians(i*30))*{0}) for i in range(12)]"
        p = self.part(f"a = loft([{ring.format(1)}, {ring.format(.5)}], z=[0, 2])\n")
        self.assertAlmostEqual(p["volume"], 3.5, places=9)
        self.assertEqual(p["faces"], 14)
        # A notched outline, given clockwise and from the top down.
        p = self.part("a = loft([[(0,1.6),(.8,1.6),(.8,.8),(1.6,.8),(1.6,0),(0,0)], [(0,2),(1,2),(1,1),(2,1),(2,0),(0,0)]], z=[1, 0])\n")
        self.assertAlmostEqual(p["volume"], 2.44, places=9)
        p = self.part("a = loft([[(0,0,0),(1,0,0),(1,1,0),(0,1,0)], [(0,0,1),(1,0,1.5),(1,1,1.5),(0,1,1)]]) | bevel(convex, .05)\n")
        self.assertLess(p["volume"], 1.25)

    def test_hull(self):
        cube = ",".join(str(p) for p in [(x, y, z) for x in (0, .5, 1) for y in (0, .5, 1) for z in (0, .5, 1)])
        p = self.part(f"a = hull([{cube}])\n")
        self.assertEqual((p["verts"], p["faces"], round(p["volume"], 9)), (8, 6, 1))
        p = self.part('a = hull(box(1,1,1)|mat("steel"), box(1,1,1)|move(0,0,3))\n')
        self.assertEqual((p["verts"], p["faces"], round(p["volume"], 9)), (8, 6, 4))
        rng = random.Random(5)
        pts = []
        for _ in range(300):
            v = [rng.gauss(0, 1) for _ in range(3)]
            pts.append(tuple(x / math.hypot(*v) for x in v))
        p = self.part(f"a = hull([{','.join(map(repr, pts))}])\n")
        self.assertEqual((p["verts"], p["genus"]), (300, 0))

    def test_hull_of_rounded_points(self):
        # Points that miss a common plane by the rounding of their numbers.
        for digits in (4, 6, 7, 8, 9, 12):
            for seed in range(8):
                rng = random.Random(seed)
                a, b = rng.uniform(0, 6), rng.uniform(0, 6)
                pts = []
                for i in range(24):
                    for z in (0, 1):
                        x, y = math.cos(i * math.pi / 12), math.sin(i * math.pi / 12)
                        x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
                        y, w = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
                        pts.append((round(x, digits), round(y, digits), round(w, digits)))
                with self.subTest(digits=digits, seed=seed):
                    p = self.part(f"a = hull([{','.join(map(repr, pts))}])\n")
                    self.assertEqual((p["verts"], p["genus"]), (48, 0))
                    self.assertAlmostEqual(p["volume"], 12 * math.sin(math.pi / 12), delta=4 * 10**-digits)
        self.assertAlmostEqual(self.part("a = hull(box(1,1,1), box(1,1,1.0000001,at=(3,0,0)))\n")["volume"], 4, places=6)
        # One bare point.
        self.assertAlmostEqual(self.part("a = hull(box(1,1,1), (0,0,2))\n")["volume"], 1.5, places=9)

    def test_hull_never_folds(self):
        # Points nearly in line whose last digits are cut off: the surface once came back over itself.
        out = bob("a = hull([(-0.66912394,-0.74149518,-0.04957875),(0.07163804,-0.13076188,0.98882219),(2.29070774,-2.10504049,0.5669767),"
                  "(-0.52584785,-1.00301893,1.92806563),(-5.37737306,-7.8503135,8.45319093),(-6.046497,-8.59180869,8.40361218),(-5.30573502,-7.98107538,9.44201312)])")
        self.assertAlmostEqual(out["parts"]["a"]["surface_area"], 69.566695, places=4)
        for seed in range(40):
            r = random.Random(seed)
            turn = [r.uniform(0, 6.28) for _ in range(3)]
            n = r.choice([6, 12, 24])
            points = []
            for i in range(n):
                for z in (0, 0.25, 0.5, 0.75, 1):
                    x, y = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
                    for k, a in enumerate(turn):
                        x, y, z = (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z) if k != 1 else (x, y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a))
                    points.append(f"({x:.{7 + seed % 4}f},{y:.{7 + seed % 4}f},{z:.{7 + seed % 4}f})")
            part = bob(f"a = hull([{','.join(points)}])", "--solid")["parts"]["a"]
            area = n / 2 * math.sin(2 * math.pi / n)
            self.assertAlmostEqual(part["volume"], area, places=5, msg=seed)
            self.assertAlmostEqual(part["surface_area"], 2 * area + 2 * n * math.sin(math.pi / n), places=5, msg=seed)

    def test_loft_outlines_that_are_fine_or_not(self):
        # A rack turned by an odd angle: the tooth tops lie on one line but for the last digit.
        rack = [(0, -1), (3.06, -1)] + [(x + u, v) for x in (2.06, 1.03) for u, v in ((1, 1), (0, 1), (0, 0), (-0.03, 0))] + [(1, 1), (0, 1)]
        for deg in (7.78, 12.3, 31.07, 58.61, 77.7):
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            ring = "[" + ",".join(f"({x * c - y * s!r},{x * s + y * c!r})" for x, y in rack) + "]"
            self.assertAlmostEqual(bob(f"a = loft([{ring},{ring}], z=[0,1])", "--solid")["parts"]["a"]["volume"], 6.06, places=9)
        out = bob("a = loft([[(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[(-1,-1,-.7),(1,-1,1.3),(1,1,1.3),(-1,1,-.7)]])")
        self.assertIn("cut through each other", out["error"])
        cup = "a = loft([" + ",".join(f"[({r},{r},{z}),(-{r},{r},{z}),(-{r},-{r},{z}),({r},-{r},{z})]" for r, z in ((1, 0), (1, 1), (0.9, 1), (0.9, 0.2))) + "])"
        self.assertAlmostEqual(bob(cup, "--solid")["parts"]["a"]["volume"], 4 - 1.8 * 1.8 * 0.8, places=9)

    def test_large_hull(self):
        start = time.time()
        self.assertEqual(self.part("a = hull(sphere(1,segs=140,rings=142))\n")["genus"], 0)
        self.assertLess(time.time() - start, 10)

    def test_small_details_stay(self):
        for source, volume in (("box(20,.3,3) - box(15,.3,.02,at=(0,.2996,0))", 17.99988),
                               ("box(100,20,40) - box(60,1,20,at=(0,-10.499,10))", 79998.8),
                               ("box(1,1,1) - box(.1,.1,.1,at=(0,0,.549961))", 1 - .00000039)):
            r = bob(f"a = {source}\n")
            self.assertAlmostEqual(r["parts"]["a"]["volume"] / volume, 1, places=9)
            self.assertEqual(r["log"], [])

    def test_exact_numbers_give_no_message(self):
        r = bob("a = ((polygon(6,.5,1.5)|move(.5,-.25,.25))-box(.75,1.5,1.5,at=(0,.25,-.25)))|mirror(x)\n")
        self.assertEqual(r["log"], [])

    def test_messages(self):
        square = "[(0,0),(1,0),(1,1),(0,1)]"
        for source, text in (
                             (f"a = loft([{square},[(0,0),(0,1),(1,1),(1,0)]], z=[0,1])", "opposite directions"),
                             (f"a = loft([{square},[(1,1),(0,1),(0,0),(1,0)]], z=[0,1])", "sides between outlines 1 and 2 cross"),
                             ("a = loft([[(0,0),(1,1),(1,0),(0,1.5)],[(0,0),(1,1),(1,0),(0,1.5)]], z=[0,1])", "outline 1 crosses itself"),
                             (f"a = loft([{square},{square},{square}], z=[0,2,1])", "must keep rising"),
                             (f"a = loft([{square},{square}], z=[0,box(1,1,1)])", "numbers only"),
                             (f"a = loft([{square},{square}], z=1)", "must be a list"),
                             ("a = loft([[(0,0),(1,0),(1,1)],[(0,0),(1,0)]], z=[0,1])", "same number of points"),
                             ("a = loft([[(0,0),(1,0),(1,1)],[(0,0),(1,0),(1,1)]], z=[0])", "as many heights"),
                             ("a = hull([(0,0,0),(1,0,0),(1,1,0),(0,1,0)])", "one plane"),
                             ("a = hull(3)", "parts, points (x,y,z)")):
            self.assertIn(text, bob(source)["error"])


if __name__ == "__main__":
    unittest.main()
