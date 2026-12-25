import unittest
from bank_check import template, check, unique


class BankTest(unittest.TestCase):
    def setUp(self):
        self.bank = dict(version="Kahoot v1", complete=True, total=2, units=3, items=[
            dict(id="Q1", stem="何者為偶數？", checks=["A 2", "B 3"]),
            dict(id="Q2", stem="1+1", checks=["空格1 2"])])
        self.report = template(self.bank)
        self.rows = self.report["items"]
        for q in self.rows.values():
            for group in q.values():
                for rec in group.values():
                    rec.update(state="pass", note="fixture", confidence="High", evidence="fixture")
        self.unit = self.rows["Q1"]["checks"]["B 3"]

    def code(self):
        return check(self.bank, self.report)[0]

    def test_full(self):
        self.assertEqual(self.code(), 0)

    def test_missing_item(self):
        del self.rows["Q2"]
        self.assertEqual(self.code(), 2)

    def test_missing_distractor(self):
        del self.rows["Q1"]["checks"]["B 3"]
        self.assertEqual(self.code(), 2)

    def test_missing_recheck(self):
        del self.rows["Q1"]["steps"]["修正後複驗"]
        self.assertEqual(self.code(), 2)

    def test_missing_evidence(self):
        self.unit["evidence"] = " "
        self.assertEqual(self.code(), 2)

    def test_unresolved(self):
        self.unit["state"] = "pending"
        self.assertEqual(self.code(), 2)

    def test_wrong(self):
        self.unit["state"] = "fail"
        self.assertEqual(self.code(), 1)

    def test_changed(self):
        self.bank["items"][0]["checks"].reverse()
        with self.assertRaises(ValueError):
            self.code()

    def test_source(self):
        self.bank["complete"] = False
        self.report = template(self.bank)
        self.assertIn("原件不完整", check(self.bank, self.report)[1])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            unique([("A", 1), ("A", 2)])
        self.bank["items"][1]["id"] = "Q1"
        with self.assertRaises(ValueError):
            template(self.bank)
