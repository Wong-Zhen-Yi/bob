"""An animation that reuses unchanged solids must give the same pictures as one that doesn't."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from test_patterns import picture

ROOT = Path(__file__).resolve().parents[1]
BOB = Path(os.environ.get("BOB", ROOT / "target/release/bob")).resolve()
FRAMES = 5
END = "\ncamera((0,-6,2),(0,0,.5),fov=40)\nrender(size=(80,60),spp=1,frames=%d,fps=10)\n" % FRAMES
HEAVY = "sphere(.5,segs=24,rings=12)|cut(box(.3,2,.3))|bevel(all,.01)"
SCRIPTS = {
    "turning": f"a = {HEAVY}|mat('m',shader=noise,color2=(0,0,0),space=part)|rot(0,20*frame,0)",
    "still": f"a = {HEAVY}\nb = box(1,1,1)|move(0,0,t)",
    "holds still for a while": "_w = [.2,.2,.4,.4,.2][frame]\na = box(1,1,1)|cut(box(_w,2,_w))|bevel(all,.02)|rot(0,0,5)",
    "every other frame": "a = box(1,1,1)|cut(cyl([.2,.3,.2,.3,.2][frame],2))",
    "function of the time": "def f(a)=a|bevel(all,.05)|rot(0,30*t,0)\na = f(box(1,1,1))",
    "function told the time": "def f(a,k)=a|cut(cyl(.1+k,3))|rot(0,30*k,0)\na = f(box(1,1,1),t)\nb = f(box(.5,.5,.5,at=(1,0,0)),.2)",
    "function reading its caller's names": "def g(m)=m|move(0,0,q)\na = [g(box(.4,.4,.4,at=(i,0,0))) for i,q in [(0,0),(1,t),(2,.5)]]",
    "default argument": "def f(a,k=frame/5)=a|scale(1+k)\na = f(box(.5,.5,.5)|bevel(all,.02))",
    "recursion": "def f(n)=box(.2,.2,.2,at=(n/4,0,0)) if n<1 else (f(n-1)+box(.2,.2,.2,at=(n/4,0,t)))\na = f(4)",
    "loops": "a = [box(.3,.3,.3)|cut(cyl(.02*(i+1),1))|rot(0,0,i*frame*9)|move(i/2,0,0) for i in range(4)]",
    "loop variable called t": "a = [box(.3,.3,.3)|cut(cyl(.1,1))|move(t,0,0) for t in range(3)]\nb = box(.2,.2,.2)|move(0,0,t+1)",
    "time names given new meanings": "frame = 2\nt = .5\na = box(1,1,1)|cut(cyl(.1*frame,2))|move(0,0,t)",
    "list indexed by a new meaning": "a = box(1,1,1)|cut(cyl(.2,2))\nframe = 3\nb = a|move(frame/3,0,0)",
    "name assigned twice": "a = box(1,1,1)\n_c = cyl(.1,2)\na = a|cut(_c)\n_c = cyl(.2+t/5,2)|rot(90,0,0)\na = a|cut(_c)",
    "helper parts": "hub = cyl(.5,.2)\nwheel = hub|cut(cyl(.1,1))\nb = box(.2,.2,.2)|move(1,0,t)",
    "helper in one branch": "hub = box(.5,.5,.5)\nb = (hub|bevel(all,.02)) if frame<2 else box(.4,.4,.4,at=(1,0,0))",
    "deleted part": "a = box(1,1,1)\nb = a|cut(cyl(.2,2))|move(1,0,t)\ndel('a')",
    "smooth angle": "smooth(40)\na = sphere(.5)\nflat()\nb = sphere(.4,at=(1,0,0))\nc = b|move(0,0,t+1)",
    "pictures in turn": "_x = box(.6,.6,.6)|mat('m',texture=['a.hdr','b.hdr'][frame%2])\nx = _x|move(-.8,0,0)\ny = box(.6,.6,.6)|bevel(all,.02)|mat('m',texture='c.hdr')|move(.8,0,t/9)",
    "picture named late": "y = box(.6,.6,.6)|mat('n',texture='c.hdr')|bevel(all,.02)\nx = (box(.6,.6,.6,at=(1,0,0))|mat('m',texture='b.hdr')) if frame>2 else box(.1,.1,.1)\nworld(hdri='a.hdr')",
    "sums": "_a = box(1,1,1)\n_b = cyl(.3,2)\na = (_a - _b)|rot(0,0,9*frame)\nb = ((_a * _b) + box(.1,.1,3))|move(1,0,0)",
    "measured": "_a = box(1,1,1)|scale(1,1,1+t)\nb = box(.2,.2,.2)|on(_a)\nc = cyl(.1,bbox(_a)[1][2])|move(1,0,0)\nprint(volume(_a))",
    "bend": "a = cyl(.1,1)|subsurf(1)|mat('m',shader=checker,space=part)|bend([(0,0,-.5),(0,0,0),(0,0,.5)],(20*frame,0,0),blend=.1)",
    "function defined between": "def f(a)=a|move(0,0,.5)\na = f(box(.5,.5,.5))\ndef move2(a)=a|move(t,0,0)\nb = move2(f(box(.3,.3,.3)))",
    "logs": "a = box(1,1,1)|shell(3)|move(0,0,t)\nb = box(1,1,1)|cut(box(.5,.5,3))|solidify(2)",
}


class ReuseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name, size in (("a", 32), ("b", 16), ("c", 24)):
            (self.dir / f"{name}.hdr").write_bytes(picture(w=size, h=size))

    def tearDown(self):
        self.tmp.cleanup()

    def film(self, src, tag, *args):
        r = subprocess.run([BOB, "eval", "--json", *args, "--render", f"{tag}.png", "-"], input=src, text=True, capture_output=True, cwd=self.dir, timeout=60)
        out = json.loads(r.stdout)
        self.assertTrue(out["ok"], out)
        return {k: out[k] for k in ("parts", "log", "lights")}, [p.read_bytes() for p in sorted(self.dir.glob(f"{tag}_0*.png"))]

    def test_same_pictures(self):
        def both(item):
            i, src = item
            return self.film(src + END, f"k{i}k"), self.film(src + END, f"n{i}n", "--no-reuse")
        with ThreadPoolExecutor(2) as pool:
            done = list(pool.map(both, enumerate(SCRIPTS.values())))
        for name, (kept, fresh) in zip(SCRIPTS, done):
            with self.subTest(name):
                self.assertEqual(len(fresh[1]), FRAMES)
                self.assertEqual(kept[0], fresh[0])
                self.assertEqual([a == b for a, b in zip(kept[1], fresh[1])], [True] * FRAMES)

    def test_it_is_faster(self):
        cuts = "+".join(f"box(.03,.03,.1,at=({x / 10 - .4:.2f},{y / 10 - .4:.2f},.5))" for x in range(9) for y in range(7))
        src = f"a = sphere(.6,segs=48,rings=24)|cut({cuts})|cut(box(2,2,.2))|rot(0,0,9*frame)" + END
        times = []
        for args in ((), ("--no-reuse",)):
            t = time.perf_counter()
            self.film(src, "t", *args)
            times.append(time.perf_counter() - t)
        # Six evaluations against one; a wide margin keeps a busy machine from failing it.
        self.assertLess(times[0], times[1] * 0.6, times)

    def test_error_names_the_frame(self):
        r = subprocess.run([BOB, "codex", "--render", "e.png", "-"], input="a = box(1,1,1)|move([0,1][frame],0,0)" + END, text=True, capture_output=True, cwd=self.dir)
        self.assertIn("frame 2: line 1: index 2 out of range", json.loads(r.stdout)["error"])


if __name__ == "__main__":
    unittest.main()
