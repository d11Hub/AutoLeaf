"""Patch ownership, review geometry and live compiler regression tests."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from alignment import choose_candidate, sync_candidates
from autoleaf import AutoLeaf
from latex_source_map import read_text
from live_server import LiveWorkbenchState, create_live_server
from review_detail import detail
from review_patches import compose, split, validate_group
from tex_base import BASE, SKIP
from review_detail import blocks


class PatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (BASE / "work").mkdir(exist_ok=True)

    def test_offsets(self):
        old = "\ufeff甲 A 中文 B\r\n第二行\r\n"
        new = old.replace("A", "xxx").replace("B", "Y")
        ps = split("test.tex", old, new)
        self.assertEqual(len(ps), 2)
        self.assertEqual(ps[1]["patchId"], split("test.tex", old, old.replace("B", "Y"))[0]["patchId"])
        for i in range(4):
            expected = old.replace("A", "xxx" if i & 1 else "A").replace("B", "Y" if i & 2 else "B")
            self.assertEqual(
                compose(old.encode(), "test.tex", [p for j, p in enumerate(ps) if i & (1 << j)]),
                expected.encode(),
            )
        for bad in ([ps[0], ps[0]], [dict(ps[1], before="bad")], [dict(ps[1], file="../test.tex")]):
            with self.assertRaises(ValueError):
                compose(old.encode(), "test.tex", bad)
        with self.assertRaises(ValueError):
            validate_group(dict(ids=["a"], patches=["p"], notes={"b": "wrong"}))

    def test_blocks(self):
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t:
            root = Path(t) / "source"
            root.mkdir()
            (root / "main.tex").write_text(
                r"""\newtcolorbox{questionbox}{colback=blue}
\begin{document}
\input{part}
\end{document}""",
                "utf8",
            )
            (root / "part.tex").write_text(
                r"""\begin{center}{\fontsize{12pt}{15pt}\selectfont\color{red}\textbf{Title}}\end{center}

\begin{tabularx}{\textwidth}{@{}>{\color{red}}p{4cm}X@{}}One & \emph{Two}\\ Three & Four\end{tabularx}
\begin{tabulary}{3cm}{LC}Five & Six\end{tabulary}
\begin{longtable}{cc}Seven & Eight\end{longtable}
\begin{questionbox}
\textbf{Why} \emph{here}?
\end{questionbox}
""",
                "utf8",
            )
            refs = []
            body, _ = read_text(Path(t), "main.tex", refs)
            self.assertEqual([r["kind"] for r in refs], ["paragraph", "table", "table", "table", "box"])
            self.assertEqual(refs[-1], dict(file="part.tex", line=6, end=8, kind="box"))
            for text in ("Title", "| One | Two |", "| Five | Six |", "| Seven | Eight |", "Why here?"):
                self.assertIn(text, body)
            self.assertNotIn("\\", body)

    def test_candidates(self):
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t:
            root = Path(t)
            (root / "build").mkdir()
            (root / "build/main.synctex.gz").touch()
            output = b"Page:1\nx:20\ny:40\nW:20\nH:10\nbefore:\nPage:1\nx:70\ny:40\nW:20\nH:10\n"
            with patch("alignment.subprocess.run", return_value=SimpleNamespace(stdout=output)) as run:
                candidates = sync_candidates(
                    root, "main.tex", dict(file="main.tex", line=3, end=9), {1: (100, 100)}
                )
            self.assertEqual(run.call_count, 5)
            self.assertEqual(len(candidates), 2)
            ranked = [dict(page=p, box=b, score=v) for p, b, v in candidates]
            self.assertFalse(choose_candidate(ranked))
            chosen = choose_candidate(ranked, dict(page=1, boxes=[[0.73, 0.34, 0.02, 0.02]]))
            self.assertAlmostEqual(chosen[0]["boxes"][0][0], 0.7)

    def test_live(self):
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t, patch("latex_compiler.BASE", Path(t)):
            root = Path(t) / "project"
            root.mkdir()
            raw = r"""\documentclass{article}
\begin{document}
First A and second B and final C.

This unrelated paragraph should never be shown.
\end{document}
"""
            (root / "main.tex").write_bytes(raw.encode())
            desk = AutoLeaf(root, ["main.tex"], "pdflatex")
            desk.load()
            desk.baseline()
            base = desk.current
            state = LiveWorkbenchState(
                root,
                desk.store / "comments.json",
                SKIP,
                desk.analyze,
                desk.payload,
                BASE / "templates/workbench.html",
                None,
            )
            desk.server_state = state
            state.desk = desk
            anchor = dict(
                page=1,
                boxes=[[0.22, 0.14, 0.35, 0.04]],
                mode="region",
                point=[160, 130],
                hash=base["documents"][0]["hash"],
            )
            notes = [
                dict(comment_id=c, body="note " + c, file="main.tex", target_type="document")
                for c in "abcd"
            ]
            notes[0].update(target_type="pdf", pdf=anchor)
            state.write_comments(notes, 0, desk.payload({}))
            revision = state.read_comments()[1]["revision"]
            req = dict(current=base["id"], version=base["version"], revision=revision, proposal=None)
            job = desk.checkout(dict(req, ids=list("abcd"), brief=True))
            image = Path(job["tasks"][0]["regionImage"]).read_bytes()
            w, h = struct.unpack(">II", image[16:24])
            self.assertLess(w, 1200)
            self.assertLess(h, 500)
            pixels = zlib.decompress(image[image.index(b"IDAT") + 4 :])
            self.assertIn(b"\xff\x00\x00" * 50, pixels)
            path = Path(job["project"]) / "main.tex"
            changed = raw.replace(" A ", " X ").replace(" B ", " Y ").replace(" C.", " Z.")
            path.write_bytes(changed.encode())
            with create_live_server(state, 0) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    data = subprocess.check_output(
                        [
                            sys.executable,
                            "-B",
                            "-X",
                            "utf8",
                            str(BASE / "scripts/viewer.py"),
                            "patches",
                            "--raw",
                            "--url",
                            f"http://127.0.0.1:{server.server_port}/",
                            "--id",
                            job["job"],
                        ]
                    )
                finally:
                    server.shutdown()
                    thread.join()
            x, y, z = [p["patchId"] for p in json.loads(data)["patches"]]
            groups = [
                dict(ids=["a"], patches=[x], notes={"a": "specific"}, patchWhy={x: "local"}),
                dict(ids=["b"], patches=[y], why="second"),
                dict(
                    ids=["c", "d"],
                    patches=[x, z],
                    whyByComment={"c": "global", "d": "linked"},
                    patchWhy={x: "also required", z: "last"},
                ),
            ]
            for bad in (
                groups[:2],
                groups + [groups[0]],
                [dict(groups[0], patches=["stale"]), *groups[1:]],
                [dict(groups[0], files=["../main.tex"]), *groups[1:]],
            ):
                with self.assertRaises(ValueError):
                    desk.submit(dict(job=job["job"], groups=bad))
            first = desk.submit(dict(job=job["job"], groups=groups))
            req.update(proposal=first["id"])
            review = dict(left=base["id"], right=first["id"])
            cards = detail(desk, review)["changes"]
            self.assertEqual([c["why"] for c in cards], ["specific", "second", "global", "linked"])
            self.assertEqual(cards[0]["parts"][0]["shared"], {"c": ["also required"]})
            self.assertEqual(cards[0]["parts"][0]["patchWhy"], "local")
            self.assertEqual(cards[0]["originBox"]["page"], 1)
            a_clip, b_clip = [card["parts"][0]["clips"][1][0] for card in cards[:2]]
            self.assertLess(a_clip["x"] + a_clip["w"], b_clip["x"])
            target = blocks(desk, desk.records["proposal"])[0]
            with patch.dict(target, location=[], wordSpans=[]):
                lost = detail(desk, review)
                item = lost["changes"][0]
                self.assertTrue(item["originBox"])
                self.assertEqual(item["status"], "unconfirmed")
                self.assertFalse(item["parts"][0]["clips"][1])
                self.assertEqual(item["parts"][0]["source"]["line"], 3)
                self.assertEqual(lost["pageChanges"], [1])
            proof = desk.post("proof", dict(id=first["id"]))
            self.assertTrue(proof["images"])
            with patch.object(
                state,
                "read_comments",
                return_value=(200, dict(comments=[dict(notes[0], pdf=dict(anchor, page=99))])),
            ):
                self.assertEqual(detail(desk, review)["changes"][0]["originBox"]["page"], 1)
            for base_mode in ("previous", "current"):
                feedback = {
                    "b": dict(
                        text="retry",
                        base=base_mode,
                        target=dict(
                            version=first["id"],
                            page=1,
                            region=b_clip,
                            source=dict(file="main.tex", line=3, end=3),
                        ),
                    )
                }
                ticket = desk.post(
                    "ticket", dict(req, feedback=feedback, choices={"a": False, "c": True})
                )
                retry = desk.checkout(ticket)
                path = Path(retry["project"]) / "main.tex"
                expected = changed if base_mode == "previous" else changed.replace(" Y ", " B ")
                self.assertEqual(path.read_bytes(), expected.encode())
            path.write_bytes(changed.replace(" Y ", " Q ").encode())
            catalog = desk.patches(dict(retry, raw=True))
            ps = catalog["patches"]
            self.assertEqual(
                [pid for b in catalog["blocks"] for pid in b["patches"]], [p["patchId"] for p in ps]
            )
            second = desk.submit(
                dict(job=retry["job"], groups=[dict(ids=["b"], patches=[ps[1]["patchId"]], why="Q")])
            )
            self.assertEqual(desk.records["proposal"]["inherited"], {"c": True})
            rounds = detail(desk, dict(left=first["id"], right=second["id"]))["changes"]
            self.assertEqual(next(c for c in rounds if c["cid"] == "b")["status"], "located")
            ticket = desk.post(
                "ticket",
                dict(
                    req,
                    proposal=second["id"],
                    feedback={
                        "b": dict(
                            text="avoid Q", base="previous", target=dict(version=second["id"], page=1)
                        )
                    },
                ),
            )
            latest = desk.checkout(ticket)["tasks"][0]
            self.assertEqual([x["text"] for x in latest["feedbackHistory"]], ["retry", "avoid Q"])
            self.assertEqual(latest["feedbackHistory"][0]["target"]["region"], b_clip)
            self.assertTrue(Path(latest["feedbackHistory"][0]["target"]["image"]).is_file())
            self.assertEqual(latest["retry"]["target"]["version"], second["id"])
            self.assertEqual(latest["request"], "note b")
            subset = desk.subset(dict(id=second["id"], ids=["c"]))
            result = (Path(subset["pdf"]).parent.parent / "source/main.tex").read_bytes()
            self.assertEqual(result, changed.replace(" Y ", " B ").encode())
            self.assertEqual((root / "main.tex").read_bytes(), raw.encode())


if __name__ == "__main__":
    unittest.main()
