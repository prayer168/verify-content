import unittest
from repeat_check import instant, state

Q = dict(stem="題目", checks=["A 甲", "B 乙"], explanation="說明文")
S = '''generic: "1"
tab "測試模式" [selected]
題目
radio "preview-option-0"
  - paragraph: 甲
radio "preview-option-1" [checked]
  - paragraph: 乙'''


class RepeatTests(unittest.TestCase):
    def test_offset(self):
        self.assertEqual(instant("2026-12-31T16:00:00+08:00"), instant("2026-12-31T08:00:00Z"))
        with self.assertRaises(ValueError):
            instant("2026-12-31T08:00:00")

    def test_selection(self):
        state(S, Q, 1, "測試", 2)
        for bad in [S.replace("甲", "乙"), S+" [checked]", S+"答案說明",
                    S.replace("題目", "另一題"), S.replace("測試", "經典")]:
            with self.assertRaises(ValueError):
                state(bad, Q, 1, "測試", 2)

    def test_wrong_number_or_option(self):
        for number, n in [(2, 2), (1, 1)]:
            with self.assertRaises(ValueError):
                state(S, Q, number, "測試", n)

    def test_classic_requires_reveal(self):
        s = S.replace("測試", "經典") + " 答案說明 說明文"
        with self.assertRaises(ValueError):
            state(s, Q, 1, "經典")
        state(s+" 隱藏答案", Q, 1, "經典")
