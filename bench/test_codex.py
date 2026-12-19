"""Exercise the Codex command through the installed CLI and real GLB exporter."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import check_glb

BOB = os.environ.get("BOB", Path(__file__).resolve().parents[1] / "target/release/bob")
SCENE = """_blank = box(0.12, 0.08, 0.012) | bevel(vertical, 0.008, segs=5)
plate = _blank | cut(cyl(0.012, 0.02, segs=40)) | mat("brushed_steel")
pin = cyl(0.011, 0.04, segs=40) | mat("brass")
"""


class CodexTests(unittest.TestCase):
    def invoke(self, *args, source=SCENE, success=True):
        result = subprocess.run([BOB, *args], text=True, input=source, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0 if success else 1, result)
        self.assertEqual(len(result.stdout.splitlines()), 1, result)
        report = json.loads(result.stdout)
        self.assertIs(report["ok"], success, report)
        if not success:
            self.assertTrue(report["error"])
        return report

    def test_assembly_and_last_part(self):
        with tempfile.TemporaryDirectory() as folder:
            for args, names in [(("codex", "--solid"), ["plate", "pin"]), (("eval", "--json"), ["pin"])]:
                path = Path(folder) / 'assembly 01.glb'
                result = self.invoke(*args, "--out", path, "-")
                self.assertEqual(result["written"], [str(path)])
                self.assertEqual(list(result["parts"]), ["plate", "pin"])
                self.assertEqual(result["parts"]["plate"]["genus"], 1)
                self.assertEqual(check_glb.check(path)[0], [])
                data = path.read_bytes()
                doc = json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])
                self.assertEqual([node["name"] for node in doc["nodes"] if "mesh" in node], names)

    def test_solid_validation_precedes_output(self):
        two = "split = box(1,1,1) | array(2,(2,0,0))"
        self.assertEqual(self.invoke("codex", source=two)["parts"]["split"]["components"], 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'keep.glb'
            path.write_bytes(b"existing")
            for src, message in [(two, "components=2"), ("_empty = box(1,1,1)", "no parts"),
                                 ("cutout = box(1,1,1) | cut(box(2,2,2))", "cutout")]:
                error = self.invoke("codex", "--solid", "--out", path, source=src, success=False)
                self.assertIn(message, error["error"])
                self.assertEqual(path.read_bytes(), b"existing")

    def test_errors_are_json(self):
        for args in [("--oops",), ("--out",), ("-q",), ("--frames", "0"), ("--size", "bad"),
                     ("no such file\r\x01.pipe",), ("--out", "bad.format")]:
            self.invoke("codex", *args, success=False)
        self.assertIn("line 1", self.invoke("codex", source="a = unknown()", success=False)["error"])


if __name__ == "__main__":
    unittest.main()
