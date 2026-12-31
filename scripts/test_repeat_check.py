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

    def test_old_new_and_mixed_labels(self):
        for tab in ("測試", "測驗"):
            selected = S.replace("測試", tab)
            state(selected, Q, 1, "測試", 2)
            for title in ("答案說明", "解答說明"):
                panel = selected + "\n- generic: " + title + "\n- generic: 說明文"
                state(panel, Q, 1, "測試")
                state(panel.replace(tab+"模式", "經典模式") + "\n隱藏答案", Q, 1, "經典")
                with self.assertRaises(ValueError):
                    state(panel, Q, 1, "測試", 2)

    def test_mode_transition(self):
        for s in (S + '\ntab "經典模式" [selected]', S.replace("測試", "未知"),
                  S.replace("[selected]", ""), S + "\n題目", S + "\n" + S):
            with self.assertRaises(ValueError):
                state(s, Q, 1, "測試", 2)

    def test_title_in_question(self):
        q = dict(Q, stem="如何閱讀解答說明？")
        s = S.replace("題目", q["stem"])
        state(s, q, 1, "測試", 2)
        with self.assertRaises(ValueError):
            state(s + "\n- generic: 說明文", q, 1, "測試")

    def test_wrong_explanation(self):
        with self.assertRaises(ValueError):
            state(S + "\n- generic: 解答說明\n- generic: 前一題", Q, 1, "測驗")

    def test_image_pairs(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from repeat_check import compare_pair
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("requires Pillow")
        with TemporaryDirectory() as d:
            a, b = Path(d)/"a.png", Path(d)/"b.png"
            im = Image.new("RGB", (6, 6))
            im.save(a)
            im.save(b)
            self.assertTrue(compare_pair(a, b)["sameBytes"])
            im.save(b, compress_level=0)
            self.assertTrue(compare_pair(a, b)["sameRGB"])
            self.assertFalse(compare_pair(a, b)["sameBytes"])
            im.putpixel((3, 4), (1, 2, 3))
            im.save(b)
            self.assertEqual(compare_pair(a, b)["diffBox"], (3, 4, 4, 5))
            im.resize((7, 7)).save(b)
            self.assertFalse(compare_pair(a, b)["sameSize"])

    def test_stem_quoted_in_explanation(self):
        s = S + "\n- generic: 解答說明\n- generic: 題目的說明文"
        state(s, dict(Q, explanation="題目的說明文"), 1, "測驗")
