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


class UpgradeTests(unittest.TestCase):
    def test_diagnostics(self):
        from quality import diagnostics, difference

        log = "(./body.tex\n" + "\n".join(
            f"LaTeX Warning: Reference 'k{n}' on page 1 undefined on input line 22." for n in range(12)
        )
        log += "\nLaTeX Warning: Label 'again' multiply defined.\nOverfull \\hbox (8.1pt too wide) in paragraph at lines 3--5\n)"
        items = diagnostics(log, "main.tex")
        self.assertEqual(len(items), 14)
        self.assertTrue(all(d["file"] == "body.tex" for d in items))
        self.assertEqual(items[-1]["severity"], "major")
        self.assertEqual(items[-2]["type"], "duplicateLabel")
        keys = ("type", "key", "severity", "file")
        newer = [
            dict(items[0], line=55),
            dict(items[1], file="other.tex"),
            dict(items[-1], severity="warning"),
        ]
        self.assertEqual(list(difference(items, newer, keys)), newer[1:])

    def test_blocks(self):
        from review_patches import blocks, split, compose

        old = "本人" + "进行有控制的实验并在冻结参数的条件下回放交互" * 3 + "说明"
        new = "我们" + old[2:-2] + "讨论"
        edits = split("file.tex", old, new)
        groups = list(blocks(edits))
        self.assertEqual(len(groups), 2)
        self.assertEqual(compose(old.encode(), "file.tex", edits[:1]).decode(), "我们" + old[2:])

    def test_environment_boundary(self):
        from review_patches import blocks, split
        from tempfile import TemporaryDirectory

        old = r"A\end{x}B"
        work = Path(__file__).resolve().parents[2] / "work"
        work.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=work) as tmp:
            root = Path(tmp)
            (root / "file.tex").write_text(old, "utf8")
            edits = split("file.tex", old, r"C\end{x}D")
            self.assertEqual(len(list(blocks(edits, root))), 2)

    def test_navigation(self):
        from latex_source_map import navigation

        ref = dict(file="unit.tex", line=10, end=20, kind="figure")
        row = dict(
            source=ref, location=[], section="Methods", raw=r"\includegraphics{plot.pdf}\label{fig:a}"
        )
        links = navigation([row], {}, dict(file="unit.tex", line=14))
        self.assertEqual(links[0]["resources"], ["plot.pdf"])
        self.assertEqual(links[0]["labels"], ["fig:a"])

    def test_candidate(self):
        from continuity import candidates, stamp_context

        text = "冻结参数的条件下本人拟按时序回放实验"
        pdf = dict(mode="text", page=2, boxes=[[0.1, 0.25, 0.12, 0.03]])
        row = dict(location=[pdf], text=text, section="实验")
        note = dict(pdf=pdf, quote="本人")
        stamp_context(note, [row])
        index = MigrateTests().index([text])
        hits = candidates(note, index, [row])
        self.assertTrue(hits[0]["high"])
        self.assertLess(hits[0]["pdf"]["boxes"][0][2], 0.02)
        row["text"] = text + "调整"
        self.assertFalse(candidates(note, index, [row])[0]["high"])
        self.assertFalse(candidates(dict(note, quote="其他"), index, [row]))

    def test_layout_and_impact(self):
        import xml.etree.ElementTree as ET
        from quality import risks, values, MATH, TABLE

        def geometry(word):
            return [
                ET.fromstring(
                    f"""<page width="100" height="100"><block>
            <line xMin="2" yMin="5" xMax="80" yMax="15"><word>这是单元格的文本</word></line>
            <line xMin="2" yMin="17" xMax="12" yMax="27"><word>{word}</word></line></block></page>"""
                )
            ]

        self.assertTrue(list(risks(geometry("判"), {})))
        for text in ("x", "1", "一"):
            self.assertFalse(list(risks(geometry(text), {})))
        for kind in ("table", "equation"):
            self.assertFalse(list(risks(geometry("判"), {1: [dict(x=0, y=0, w=1, end=1, kind=kind)]})))
        self.assertEqual(values("2026 $a + b$", MATH), values("2027 $a+b$", MATH))
        self.assertNotEqual(values("$a-b$", MATH), values("$a+b$", MATH))
        self.assertNotEqual(
            values(r"\begin{tabular}{cc}1 & 3\end{tabular}", TABLE),
            values(r"\begin{tabular}{cc}1 & 4\end{tabular}", TABLE),
        )


if __name__ == "__main__":
    unittest.main()
