import hashlib
import tempfile
import unittest
from pathlib import Path

from preview_check import build, check


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bank = dict(platform="Kahoot", draft="d", scope="both", captureReview=True,
                         version="1", total=1, units=2, complete=True,
                         items=[dict(id="q", stem="?", checks=["A", "B"])])
        self.log = build(self.bank)
        self.units = self.log["items"]["q"]["units"]
        self.a = self.units["A"]
        (self.root / "record").write_bytes(b"fixture")

        def fill(obj):
            if not isinstance(obj, dict):
                return
            if "state" in obj:
                obj.update(state="pass", note="fixture", file="record")
            for value in obj.values():
                fill(value)
        fill(self.log)
        for name, item in self.units.items():
            data = name.encode()
            (self.root / (name + ".jpg")).write_bytes(data)
            item.update(level="graded", scoring="official")
            item["capture"].update(questionId="q", before="q", after="q", unit=name,
                                   stable=True, legible=True, file=name + ".jpg",
                                   sha256=hashlib.sha256(data).hexdigest())

    def status(self):
        return check(self.bank, self.log, self.root)[0]

    def test_valid_ledger(self):
        self.assertEqual(self.status(), 0)

    def test_previous_question(self):
        for key in ("before", "after", "questionId", "unit"):
            with self.subTest(key=key):
                original = self.a["capture"][key]
                self.a["capture"][key] = "previous"
                self.assertEqual(self.status(), 2)
                self.a["capture"][key] = original

    def test_fading(self):
        self.a["capture"]["stable"] = False
        self.assertEqual(self.status(), 2)

    def test_unreadable(self):
        self.a["capture"]["legible"] = False
        self.assertEqual(self.status(), 2)

    def test_overwritten(self):
        (self.root / "A.jpg").write_bytes(b"changed")
        self.assertEqual(self.status(), 2)

    def test_wrong_path(self):
        self.a["capture"]["file"] = "../A.jpg"
        self.assertEqual(self.status(), 2)

    def test_reused_capture(self):
        self.a["capture"].update(self.units["B"]["capture"], unit="A")
        self.assertEqual(self.status(), 2)

    def test_simulated_plus_100(self):
        self.a.update(scoring="simulated")
        self.a["score"]["note"] = "+100"
        self.assertEqual(self.status(), 2)

    def test_selection_without_submission(self):
        self.a.update(scoring="unavailable", level="selected")
        self.a["score"]["state"] = "pending"
        self.assertTrue(any("總分" in reason for reason, _ in check(self.bank, self.log, self.root)[1]))

    def test_import_only(self):
        self.bank["scope"] = "import"
        self.assertNotIn("capture", build(self.bank)["items"]["q"]["units"]["A"])

    def test_legacy(self):
        del self.bank["captureReview"]
        self.assertNotIn("capture", build(self.bank)["items"]["q"]["units"]["A"])
