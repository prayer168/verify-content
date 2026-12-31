import hashlib
import tempfile
import unittest
from pathlib import Path

from regression_check import identity, retakes


class Batch(unittest.TestCase):
    def setUp(self):
        q = dict(id="q", checks=["A", "B"], needsMaterial=True, materialRef="↑館", stem="↑館 方位？")
        meta = dict(platform="Kahoot", draft="d", version="v")
        self.spec = dict(meta, items={"q": 2}, embedded={"q": "↑館"})
        self.bank = dict(meta, items=[q], materialReview=True, captureReview=True, scope="preview")
        self.start = dict(url="d", draft=True)

    def test_identity(self):
        identity(self.spec, self.bank, self.start, self.start)

    def test_wayground_draft_labels(self):
        for label in ("這是一個草稿活動", "這是一份草稿活動"):
            end = dict(url="d", status=label)
            identity(self.spec, self.bank, self.start, end)
            with self.assertRaises(ValueError):
                identity(self.spec, self.bank, self.start, dict(end, draft=False))

    def test_wrong_revision(self):
        with self.assertRaises(ValueError):
            identity(self.spec, dict(self.bank, version="old"), self.start, self.start)

    def test_changed_end(self):
        for end in [dict(url="e", draft=True), dict(url="d", status="不是草稿")]:
            with self.assertRaises(ValueError):
                identity(self.spec, self.bank, self.start, end)

    def test_arrow(self):
        self.bank["items"][0]["stem"] = "↓館 方位？"
        with self.assertRaises(ValueError):
            identity(self.spec, self.bank, self.start, self.start)

    def test_missing_option(self):
        self.spec["items"]["q"] = 3
        with self.assertRaises(ValueError):
            identity(self.spec, self.bank, self.start, self.start)

    def test_retake_pair(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            a, b = root / "a.jpg", root / "b.jpg"
            a.write_bytes(b"first")
            b.write_bytes(b"again")
            record = dict(reason="late host", rejected=a.name, replacement=b.name,
                          oldSha256=hashlib.sha256(a.read_bytes()).hexdigest(),
                          sha256=hashlib.sha256(b.read_bytes()).hexdigest())
            links, good = {a: b}, {b: "capture"}
            self.assertEqual(retakes(root, [record], links, good), [])
            for records in ([], [record, record], [dict(record, sha256="wrong")]):
                with self.assertRaises(ValueError):
                    retakes(root, records, links, good)
            b.write_bytes(a.read_bytes())
            record["sha256"] = record["oldSha256"]
            self.assertEqual(retakes(root, [record], links, good), [b.name])
