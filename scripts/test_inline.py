from pathlib import Path
import hashlib
import tempfile
import unittest

import bank_check
from inline_check import compare, audit_photos


class InlineTest(unittest.TestCase):
    def setUp(self):
        a = dict(id="a", stem="往哪裡？", seconds=30, answer=1, checks=["北", "南"])
        b = dict(a, id="b", stem="東的反向？", checks=["西", "東"])
        self.old = dict(platform="Kahoot", draft="original", version="1", total=2,
                        units=4, complete=True, items=[a, b])
        self.plan = dict(source=bank_check.template(self.old)["digest"], retakes=[],
                         targets={"a": dict(prefix="↑圖書館", seconds=60)})
        self.new = dict(self.old, scope="both", draft="copy", version="2", materialReview=True,
                        captureReview=True, items=[dict(a, seconds=60, needsMaterial=True,
                        materialRef="↑圖書館", stem="↑圖書館 往哪裡？"), dict(b, needsMaterial=False)])

    def test_pair(self):
        compare(self.old, self.new, self.plan)

    def test_arrow_and_time(self):
        for change in [dict(stem="↓圖書館 往哪裡？"), dict(seconds=30), dict(needsMaterial=False)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.old, dict(self.new, items=[dict(self.new["items"][0], **change),
                                                       self.new["items"][1]]), self.plan)

    def test_unchanged_question(self):
        self.new["items"][1]["checks"] = ["東", "西"]
        with self.assertRaises(ValueError):
            compare(self.old, self.new, self.plan)

    def test_scope(self):
        for change in [dict(draft="original"), dict(scope="preview"), dict(items=self.new["items"][:1])]:
            with self.assertRaises(ValueError):
                compare(self.old, dict(self.new, **change), self.plan)

    def test_retake(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ("a.jpg", "b.jpg"):
                (root / name).write_bytes(name.encode())
            d = dict(mode="embedded", state="pass", evidence="b.jpg")
            review = dict(items={"a": dict(delivery={"教材交付": d})})
            run = dict(items={"a": dict(display=dict(file="b.jpg"))})
            self.plan["retakes"] = [dict(id="a", field="display", reason="fade",
                rejected="a.jpg", replacement="b.jpg", oldSha256=hashlib.sha256(b"a.jpg").hexdigest(),
                sha256=hashlib.sha256(b"b.jpg").hexdigest())]
            audit_photos(root, self.plan, review, run)
            d["mode"] = "provided"
            with self.assertRaises(ValueError):
                audit_photos(root, self.plan, review, run)
            d["mode"] = "embedded"
            (root / "a.jpg").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                audit_photos(root, self.plan, review, run)
