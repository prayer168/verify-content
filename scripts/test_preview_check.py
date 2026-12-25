import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from preview_check import build, check


class DraftTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "record").write_text("fixture")
        self.bank = dict(scope="both", platform="Kahoot", draft="d", version="1",
                         complete=True, total=1, units=2,
                         items=[dict(id="q", stem="?", checks=["A", "B"], cases=["AB"])])
        self.run = build(self.bank)
        self.units = self.run["items"]["q"]["units"]

        def populate(data):
            if not isinstance(data, dict):
                return
            if "state" in data:
                data.update(state="pass", note="fixture", file="record")
            if "level" in data:
                data["level"] = "graded"
            for v in data.values():
                populate(v)
        populate(self.run)

    def status(self):
        return check(self.bank, self.run, self.root)[0]

    def test_complete(self):
        self.assertEqual(self.status(), 0)

    def test_no_sampling(self):
        del self.units["B"]
        self.assertEqual(self.status(), 2)

    def test_cases(self):
        del self.units["AB"]
        self.assertEqual(self.status(), 2)

    def test_misleading_feedback(self):
        for level in ["clicked", "selected", "submitted"]:
            self.units["A"]["level"] = level
            self.assertEqual(self.status(), 2)

    def test_unsupported(self):
        self.run["items"]["q"]["explanation"]["state"] = "pending"
        self.assertEqual(self.status(), 2)

    def test_wrong_key(self):
        self.run["items"]["q"]["key"]["state"] = "fail"
        self.assertEqual(self.status(), 1)

    def test_evidence(self):
        for f in ["absent", "../record", ""]:
            self.units["A"]["action"]["file"] = f
            self.assertEqual(self.status(), 2)

    def test_source_changed(self):
        self.bank["items"][0]["stem"] = "new"
        self.assertEqual(self.status(), 2)

    def test_scopes(self):
        self.bank.update(platform="Wayground", scope="preview")
        self.assertNotIn("import", build(self.bank))
        self.bank["scope"] = "import"
        self.assertNotIn("total", build(self.bank))
        self.assertEqual(set(build(self.bank)["items"]["q"]["units"]), {"A", "B"})

    def test_duplicate(self):
        self.bank["items"][0]["cases"] = ["A"]
        with self.assertRaises(ValueError):
            build(self.bank)
