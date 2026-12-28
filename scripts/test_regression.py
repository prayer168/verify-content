import unittest
import tempfile
from pathlib import Path
from importlib.util import find_spec

import bank_check
import preview_check
from selection_check import audit_host


class Regression(unittest.TestCase):
    def setUp(self):
        self.bank = dict(version="1", complete=True, total=1, units=2, materialReview=True,
                         items=[dict(id="q", stem="依圖選擇", checks=["A", "B"],
                                     needsMaterial=True, materialRef="map-v1", answer=2)])
        self.review = bank_check.template(self.bank)
        self.row = self.review["items"]["q"]
        for group in self.row.values():
            for entry in group.values():
                entry.update(state="pass", note="read", confidence="High", evidence="frame")
        self.delivery = self.row["delivery"]["教材交付"]

    def test_missing_dependency_decision(self):
        del self.bank["items"][0]["needsMaterial"]
        with self.assertRaises(ValueError):
            bank_check.template(self.bank)

    def test_missing_map(self):
        self.delivery.update(mode="missing", state="fail")
        self.assertEqual(bank_check.check(self.bank, self.review)[0], 2)
        self.row["steps"]["完整性"]["state"] = "fail"
        self.assertEqual(bank_check.check(self.bank, self.review)[0], 1)

    def test_verified_handout(self):
        self.delivery.update(mode="provided")
        self.assertEqual(bank_check.check(self.bank, self.review)[0], 0)
        self.delivery["evidence"] = ""
        self.assertEqual(bank_check.check(self.bank, self.review)[0], 2)

    def test_mixed_roles(self):
        self.bank.update(platform="Wayground", draft="draft", scope="preview", captureReview=True,
                         hostProfiles=[{}])
        with self.assertRaises(ValueError):
            preview_check.build(self.bank)

    @unittest.skipUnless(find_spec("PIL"), "Pillow required for pixel test")
    def test_shuffled_host_key(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            profile = dict(size=[2, 1], boxes=[[0, 0, 1, 1], [1, 0, 2, 1]],
                           rgb=[255]*3, tolerance=[0]*3, onMin=0.9, offMax=0.1)
            im = Image.new("RGB", (2, 1))
            im.putpixel((0, 0), (255, 255, 255))
            im.save(root / "result.png")
            frame = dict(file="result.png", order=["B", "A"], rejected=[])
            audit_host(root, frame, ["A", "B"], 2, [profile])
            with self.assertRaises(ValueError):
                audit_host(root, frame, ["A", "B"], 1, [profile])
            with self.assertRaises(ValueError):
                audit_host(root, frame, ["A", "B"], 2, [profile, profile])
