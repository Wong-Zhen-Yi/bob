"""Verify that Blender can reopen the editable scene and that saves are non-destructive."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_codex import BOB, SCENE

IMPORTER = Path(__file__).resolve().parents[1] / "tools/blender/bob_import.py"


@unittest.skipUnless(shutil.which("blender"), "requires Blender")
class BlenderTests(unittest.TestCase):
    def blender(self, *args, success=True):
        result = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", *args],
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout)
        return result.stdout

    def test_editable_assembly(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "assembly test.pipe"
            path.write_text(SCENE + "camera((0.13,-0.2,0.14), (0,0,0), fov=36)\n")
            dest = path.with_suffix(".blend")
            args = ["-P", IMPORTER, "--", path, "--bob", Path(BOB).resolve(), "--no-ground", "--save", dest]
            output = self.blender(*args)
            reports = [json.loads(line) for line in output.splitlines() if line.startswith('{"ok":')]
            self.assertEqual(reports, [{"ok": True, "written": [str(dest)], "meshes": ["pin", "plate"]}])
            self.blender(dest, "--python-expr", """
import bpy
scene = bpy.context.scene
parts = [o for o in scene.objects if o.type == 'MESH']
assert {o.name for o in parts} == {'pin', 'plate'}
assert scene.camera and scene.world
assert all(o.data.polygons and o.active_material.node_tree for o in parts)
""")
            original = dest.read_bytes()
            self.assertIn("Refusing to overwrite", self.blender(*args, success=False))
            self.assertEqual(original, dest.read_bytes())


if __name__ == "__main__":
    unittest.main()
