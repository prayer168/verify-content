import hashlib
import tempfile
import unittest
from pathlib import Path

import preview_check as pc
import selection_check as sc

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipUnless(Image, "Pillow is optional for legacy workflows")
class SelectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = dict(size=[20, 10], boxes=[[0, 0, 10, 10], [10, 0, 20, 10]],
                      rgb=[0, 0, 255], tolerance=[5, 5, 5], offMax=0.01, onMin=0.5)
        self.bank = dict(platform="Wayground", draft="local", scope="preview", version="1",
                         complete=True, total=1, units=2, captureReview=True, selectionProfile=self.p,
                         items=[dict(id="q", stem="?", checks=["A", "B"])])
        self.frame = dict(file="a.png", selectedBefore="A", selectedAfter="A",
                          order=["B", "A"], rejected=[])
        self.path = self.root / "a.png"
        self.draw(False, True)

    def draw(self, first, second):
        im = Image.new("RGB", (20, 10), "white")
        for marked, box in zip((first, second), self.p["boxes"]):
            if marked:
                im.paste("blue", box)
        im.save(self.path)

    def audit(self):
        sc.audit(self.root, self.frame, "A", ["A", "B"], self.p)

    def test_shuffled(self):
        self.audit()

    def test_previous_choice(self):
        self.draw(True, False)
        self.assertRaises(ValueError, self.audit)

    def test_blank_or_double(self):
        for flag in (True, False):
            self.draw(flag, flag)
            self.assertRaises(ValueError, self.audit)

    def test_partial_transition(self):
        with Image.open(self.path) as im:
            im.paste("blue", (0, 0, 4, 4))
            im.save(self.path)
        self.assertRaises(ValueError, self.audit)

    def test_selection_changed(self):
        self.frame["selectedAfter"] = "B"
        self.assertRaises(ValueError, self.audit)

    def test_mapping(self):
        self.frame["order"] = ["A", "A"]
        self.assertRaises(ValueError, self.audit)

    def test_resize(self):
        self.p["size"][0] = 21
        self.assertRaises(ValueError, self.audit)

    def test_overlap(self):
        self.p["boxes"][1][0] = 9
        self.assertRaises(ValueError, pc.build, self.bank)

    def test_retake(self):
        self.draw(True, False)
        old = self.path.rename(self.root / "old.png")
        self.draw(False, True)
        self.frame["rejected"] = [dict(file="old.png", reason="wrong row",
                                       sha256=hashlib.sha256(old.read_bytes()).hexdigest())]
        self.audit()
        old.write_bytes(b"changed")
        self.assertRaises(ValueError, self.audit)

    def test_overwrite(self):
        self.frame["rejected"] = [dict(file="a.png", reason="fade")]
        self.assertRaises(ValueError, self.audit)

    def test_integration(self):
        run = pc.build(self.bank)
        unit = run["items"]["q"]["units"]["A"]
        unit["capture"].update(self.frame)
        unit["capture"]["order"] = ["A", "B"]
        code, issues = pc.check(self.bank, run, self.root)
        self.assertEqual(code, 2)
        self.assertTrue(any("圖中勾選位置不符" in msg for msg, _ in issues))
