"""Small regressions for conservative text relocation and stale-coordinate handling."""
import unittest, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from continuity import moved_text
from alignment import norm


class MigrateTests(unittest.TestCase):
    def index(self, lines):
        flat = ""
        spans = []
        for i, s in enumerate(lines):
            line = object()
            for j, w in enumerate(s.split()):
                word = norm(w)
                flat += word
                spans.extend(
                    [(2, line, [0.1 + 0.15 * j, 0.25 + 0.1 * i, 0.22 + 0.15 * j, 0.28 + 0.1 * i])]
                    * len(word)
                )
        return flat, spans, {2: (500, 700)}

    def test_multiline(self):
        q = "same observation across environments"
        pdf = moved_text(
            {"page": 1, "mode": "text"},
            q,
            self.index(["first same observation", "across environments next"]),
        )
        self.assertEqual(pdf["page"], 2)
        self.assertEqual(len(pdf["boxes"]), 2)
        self.assertAlmostEqual(pdf["point"][0], 192.5)

    def test_ambiguous(self):
        s = "identical wording"
        self.assertIsNone(moved_text({}, s, self.index([s, s])))

    def test_partial_word(self):
        self.assertIsNone(moved_text({}, "classifier", self.index(["classifiers"])))

    def test_short(self):
        self.assertIsNone(moved_text({}, "figure", self.index(["figure"])))

    def test_math(self):
        self.assertIsNone(moved_text({}, "accuracy = 90%", self.index(["accuracy 90"])))


if __name__ == "__main__":
    unittest.main()
