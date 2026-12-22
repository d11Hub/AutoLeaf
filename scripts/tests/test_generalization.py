"""Permanent regression suite covering diverse LaTeX, mixed annotations, multi-round & two-column geometry."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import alignment
from autoleaf import AutoLeaf
from latex_source_map import (
    extract_graphicspaths,
    plain,
    read_text,
    resolve_asset,
    strip_comments,
    table_rows_from_raw,
    table_text,
)
from live_server import LiveWorkbenchState
from review_detail import detail, position
from review_patches import blocks as patch_blocks, compose, split, split_reconciled
from tex_base import BASE, SKIP


def _tiny_png(rgb=(20, 120, 180)):
    """Create a valid 4x4 PNG using stdlib zlib/struct."""
    w, h = 4, 4
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class GeneralizationUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (BASE / "work").mkdir(exist_ok=True)

    def test_atomic_tokens_and_crlf(self):
        # Numbers, words and \input commands must remain atomic tokens.
        p_num = split("a.tex", "Accuracy is 91.2 percent.", "Accuracy is 92.1 percent.")
        self.assertEqual(len(p_num), 1)
        self.assertEqual((p_num[0]["before"], p_num[0]["after"]), ("91.2", "92.1"))

        p_word = split("a.tex", "The model converges.", "The algorithm converges.")
        self.assertEqual(len(p_word), 1)
        self.assertEqual((p_word[0]["before"], p_word[0]["after"]), ("model", "algorithm"))

        p_inp = split("a.tex", "\\input{sec/a}\n\\input{sec/b}\n", "\\input{sec/x}\n\\input{sec/y}\n")
        self.assertEqual(len(p_inp), 2)
        self.assertEqual(p_inp[0]["before"], "\\input{sec/a}")
        self.assertEqual(p_inp[1]["after"], "\\input{sec/y}")

        # CRLF -> LF conversion with 1 edited line must NOT create a giant patch.
        orig_lines = [f"Line {i} stays identical here.\r\n" for i in range(60)]
        old = "".join(orig_lines)
        new_lines = [line.replace("\r\n", "\n") for line in orig_lines]
        new_lines[30] = "Line 30 was rewritten cleanly.\n"
        new = "".join(new_lines)
        patches = split("crlf.tex", old, new)
        content_patches = [p for p in patches if not p.get("eolOnly")]
        self.assertTrue(content_patches)
        self.assertTrue(all(p["line"] == 31 for p in content_patches))
        self.assertEqual(compose(old.encode(), "crlf.tex", patches), new.encode())
        # All EOL-only patches collapse into 1 disposable block.
        blks = list(patch_blocks(patches))
        self.assertEqual(sum(1 for b in blks if b.get("eolOnly")), 1)

    def test_same_line_rebind_preserves_untouched_prior(self):
        orig = "alpha beta gamma delta.\n"
        # Round 1: Group A changes alpha -> beta, Group B changes delta -> epsilon.
        r1 = "beta beta gamma epsilon.\n"
        r1_patches = split("same.tex", orig, r1)
        self.assertEqual(len(r1_patches), 2)
        locked_a = [r1_patches[0]]
        # Round 2 (redo B): change gamma epsilon -> alpha omega on the exact same line.
        r2 = "beta beta alpha omega.\n"
        reconciled = split_reconciled("same.tex", orig, r2, prev_text=r1, locked=locked_a)
        self.assertIn(locked_a[0]["patchId"], {p["patchId"] for p in reconciled})
        self.assertEqual(compose(orig.encode(), "same.tex", reconciled), r2.encode())

    def test_latex_parsing_comments_macros_tables_assets(self):
        # Comments must NOT corrupt \verb, lstlisting, \url, or \\% line-break comments.
        raw = (
            "Keep 50\\% and \\verb|a % b| and \\url{https://x/a%20b}\n"
            "Break\\\\%comment here\n"
            "\\begin{lstlisting}\nprintf(\"%d\", x); % literal\n\\end{lstlisting}\n"
        )
        cleaned = strip_comments(raw)
        self.assertIn("50\\%", cleaned)
        self.assertIn("\\verb|a % b|", cleaned)
        self.assertIn("a%20b", cleaned)
        self.assertIn("Break\\\\\n", cleaned)
        self.assertNotIn("comment here", cleaned)
        self.assertIn("% literal", cleaned)

        # Escapes & footnotes in plain().
        self.assertEqual(
            plain(r"Cost is \$100 for a\_b\#1\footnote{Hidden note}."),
            "Cost is $100 for a_b#1.",
        )

        # Balanced headings, \paragraph counter, tcolorbox title, macros, lists, theorems, tables.
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t:
            src = Path(t) / "source"
            src.mkdir()
            (src / "main.tex").write_text(
                r"""\documentclass{article}
\graphicspath{{figs/}{assets/}}
\newcommand{\sys}{AutoLeaf}
\newtheorem{theorem}{Theorem}
\begin{document}
\section{Overview of \emph{\sys}}
\paragraph{Key Detail}
\section{Next Section}
Intro to \sys\footnote{Ignored footnote}.
\begin{tcolorbox}[title={Important Box}]
Inside box text.
\end{tcolorbox}
\begin{theorem}[Main Bound]
Every step converges.
\end{theorem}
\begin{itemize}
\item First point
\item Second point
\end{itemize}
\begin{tabular}{ll}
Method & Score \\
Baseline---test & $|x|$ \\
\end{tabular}
\end{document}
""",
                "utf8",
            )
            refs = []
            body, _ = read_text(Path(t), "main.tex", refs)
            self.assertIn("## 1. Overview of AutoLeaf", body)
            self.assertIn("## Key Detail", body)
            # \paragraph must NOT increment the \section counter.
            self.assertIn("## 2. Next Section", body)
            self.assertIn("Intro to AutoLeaf.", body)
            self.assertIn("Important Box: Inside box text.", body)
            self.assertIn("Theorem (Main Bound)", body)
            self.assertIn("• First point", body)
            self.assertIn("Baseline---test", body)
            self.assertIn(r"$\|x\|$", body)
            rows = table_rows_from_raw(r"\begin{tabular}{ll}Method & Score \\ Baseline---test & $|x|$ \\\end{tabular}")
            self.assertEqual(rows, [["Method", "Score"], ["Baseline---test", "$|x|$"]])
            gpaths = extract_graphicspaths((src / "main.tex").read_text("utf8"))
            self.assertEqual(gpaths, ["figs/", "assets/"])
            files = {"figs/curve.png": "h1", "sub/arch.pdf": "h2"}
            self.assertEqual(resolve_asset("main.tex", "curve", gpaths, files), "figs/curve.png")
            self.assertEqual(resolve_asset("sub/sec.tex", "./arch", gpaths, files), "sub/arch.pdf")

    def test_twocolumn_geometry_and_synctex_merge(self):
        # Two-column line split & reading order.
        segs = []
        for idx in range(6):
            y = 0.1 + idx * 0.05
            line = [
                (f"left{idx}", [0.06, y, 0.45, y + 0.02]),
                (f"right{idx}", [0.54, y, 0.93, y + 0.02]),
            ]
            segs.extend(alignment._split_line_columns(line))
        ordered, gutter = alignment._order_page_segments(segs)
        self.assertIsNotNone(gutter)
        words = [seg[0][0] for seg in ordered]
        self.assertEqual(words[:6], [f"left{i}" for i in range(6)])
        self.assertEqual(words[6:], [f"right{i}" for i in range(6)])

        # table_locations must stay in the left column and never absorb right-column prose.
        flat = ""
        spans = []
        for idx, (txt, xy) in enumerate(
            [
                ("method", [0.07, 0.20, 0.20, 0.22]),
                ("score", [0.25, 0.20, 0.42, 0.22]),
                ("unrelatedrightprose", [0.55, 0.20, 0.92, 0.22]),
            ]
        ):
            k = object()
            flat += txt
            spans.extend([(1, k, xy)] * len(txt))
        locs = alignment.table_locations("| Method | Score |", flat, spans, [])
        self.assertEqual(len(locs), 1)
        x, y, w, h = locs[0]["boxes"][0]
        self.assertLessEqual(x + w, 0.50)

        # choose_candidate merges vertically adjacent same-column lines, rejects cross-column ties.
        same_col = [
            dict(page=1, box=[0.08, 0.20, 0.36, 0.015], score=7),
            dict(page=1, box=[0.08, 0.22, 0.36, 0.015], score=7),
        ]
        merged = alignment.choose_candidate(same_col)
        self.assertEqual(len(merged), 1)
        self.assertAlmostEqual(merged[0]["boxes"][0][1], 0.20)
        self.assertGreater(merged[0]["boxes"][0][3], 0.03)

        cross_col = [
            dict(page=1, box=[0.08, 0.20, 0.36, 0.015], score=7),
            dict(page=1, box=[0.54, 0.20, 0.36, 0.015], score=7),
        ]
        self.assertEqual(alignment.choose_candidate(cross_col), [])

        # Multi-anchor unique_range_ex explicitly sets approx=True.
        head_u = "First unique paragraph opening clause alpha one two three "
        tail_u = " second unique paragraph closing clause beta four five six"
        span_u, is_approx = alignment.unique_range_ex(head_u + "ZZZ" + tail_u, head_u + tail_u)
        self.assertIsNotNone(span_u)
        self.assertTrue(is_approx)

        # Single-column figure position stays inside its column band.
        rows = [
            dict(source=dict(kind="figure"), location=[dict(page=1, boxes=[[0.08, 0.35, 0.36, 0.03]])]),
            dict(source=dict(kind="paragraph"), location=[dict(page=1, boxes=[[0.54, 0.15, 0.38, 0.03]])]),
        ]
        pos = position(rows, 0)
        self.assertLessEqual(pos["x"] + pos["w"], 0.52)

    def test_large_thesis_cls_fls_tabularray_and_xml_sanitization(self):
        # 1. XML 1.0 illegal control characters in pdftotext output must not crash layout_pages().
        dirty_xml = b'<?xml version="1.0"?><doc><page width="595" height="842"><line><word xMin="10" yMin="10" xMax="50" yMax="20">Hello\x10World\x08</word></line></page></doc>'
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t:
            snap = Path(t)
            (snap / "build").mkdir()
            (snap / "build/main.pdf").write_bytes(b"%PDF-1.4\n")
            fake_desk = SimpleNamespace(
                current=dict(documents=[dict(pdf="main.pdf")]),
                directory=lambda r: snap,
            )
            with patch(
                "alignment.subprocess.run",
                return_value=SimpleNamespace(stdout=dirty_xml),
            ):
                pages = alignment.layout_pages(fake_desk)
            self.assertEqual(len(pages), 1)

        # 2. Custom .cls wrapper macros (\xchapter/\xsection), .fls discovery, chapter>section levels,
        #    tabularray (tblr/longtblr), sidewaystable, and glossary entries must all parse generically.
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t:
            snap = Path(t)
            (snap / "source/ch").mkdir(parents=True)
            (snap / "build").mkdir()
            (snap / "source/mythesis.cls").write_text(
                r"\newcommand{\xchapter}[2]{\chapter{#1}}" "\n"
                r"\newcommand{\xsection}[2]{\section{#1}}" "\n",
                "utf8",
            )
            (snap / "source/main.tex").write_text(
                r"\documentclass{mythesis}" "\n"
                r"\begin{document}" "\n"
                r"\mybody{ch/c1,ch/c2}" "\n"
                r"\end{document}" "\n",
                "utf8",
            )
            (snap / "source/ch/c1.tex").write_text(
                r"\xchapter{绪论}{Introduction}" "\n"
                r"\xsection{研究背景}{Background}" "\n"
                r"这里是中文正文段落，用于验证章节层级与语言识别。" "\n\n"
                r"\begin{longtblr}[caption={性能对比表},label={tab:perf}]{colspec={ll}}" "\n"
                r"\SetCell[c=1]{c} 模型 & 准确率 \\" "\n"
                r"Ours & 96.5 \\" "\n"
                r"\end{longtblr}" "\n",
                "utf8",
            )
            (snap / "source/ch/c2.tex").write_text(
                r"\xchapter{方法}{Method}" "\n"
                r"\newglossaryentry{sym:fl}{name={$\mathcal{F}^L$},description={拉格朗日通量}}" "\n",
                "utf8",
            )
            (snap / "build/main.fls").write_text(
                "PWD " + str(snap / "build") + "\n"
                "INPUT main.tex\n"
                "INPUT ./ch/c1.tex\n"
                "INPUT ./ch/c2.tex\n",
                "utf8",
            )
            refs = []
            body, included = read_text(snap, "main.tex", refs)
            self.assertEqual(included, {"main.tex", "ch/c1.tex", "ch/c2.tex"})
            self.assertIn("## 1. 绪论", body)
            self.assertIn("## 1.1. 研究背景", body)
            self.assertIn("## 2. 方法", body)
            self.assertIn("Table. 性能对比表", body)
            self.assertIn("| 模型 | 准确率 |", body)
            self.assertIn("拉格朗日通量", body)
            rows = table_rows_from_raw(
                r"\begin{longtblr}[caption={性能对比表}]{colspec={ll}}\SetCell[c=1]{c} 模型 & 准确率 \\ Ours & 96.5 \\\end{longtblr}"
            )
            self.assertEqual(rows, [["模型", "准确率"], ["Ours", "96.5"]])


class GeneralizationEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (BASE / "work").mkdir(exist_ok=True)

    def test_diverse_ops_isolation_rounds_and_formula_recheck(self):
        with tempfile.TemporaryDirectory(dir=BASE / "work") as t, patch("latex_compiler.BASE", Path(t)):
            root = Path(t) / "project"
            (root / "figs").mkdir(parents=True)
            (root / "figs" / "curve.png").write_bytes(_tiny_png((20, 120, 180)))
            (root / "plot.py").write_text("lr = 0.01\nprint(lr)\n", "utf8")
            table_rows_tex = "\n".join(f"Row{i} & {80 + i}.0 \\\\" for i in range(1, 11))
            raw = (
                "\\documentclass{article}\n"
                "\\usepackage{graphicx}\n"
                "\\usepackage{longtable}\n"
                "\\graphicspath{{figs/}}\n"
                "\\newcommand{\\myflag}{1}\n"
                "\\begin{document}\n"
                "\\section{Introduction}\n"
                "SplitMeOne first sentence. SplitMeTwo second sentence. SplitMeThree third sentence.\n\n"
                "MergePartA begins here.\n\n"
                "MergePartB continues here.\n\n"
                "DeleteMeCompletely paragraph should disappear cleanly.\n\n"
                "AnchorParagraphBetween stays untouched between delete and move.\n\n"
                "MoveMeIntact paragraph with enough unique content to move cleanly across sections.\n\n"
                "\\begin{equation}\n"
                "a = 3 + 4\n"
                "\\end{equation}\n\n"
                "\\begin{figure}[h]\n"
                "\\includegraphics{curve}\n"
                "\\caption{Training curve.}\n"
                "\\label{fig:curve}\n"
                "\\end{figure}\n\n"
                "\\begin{longtable}{ll}\n"
                "Item & Score \\\\\n"
                + table_rows_tex
                + "\n\\end{longtable}\n\n"
                "\\section{Discussion}\n"
                "Closing discussion remains stable here.\n"
                "\\end{document}\n"
            )
            (root / "main.tex").write_bytes(raw.encode("utf8"))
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
            cids = ["split", "merge", "del", "move", "eq", "tbl1", "tbl2", "code", "pre", "media", "resp"]
            notes = [dict(comment_id=c, body="note " + c, file="main.tex", target_type="document") for c in cids]
            state.write_comments(notes, 0, desk.payload({}))
            rev = state.read_comments()[1]["revision"]
            req = dict(current=base["id"], version=base["version"], revision=rev, proposal=None)
            job = desk.checkout(dict(req, ids=cids, brief=True))
            proj = Path(job["project"])

            edited = (
                raw.replace(r"\newcommand{\myflag}{1}", r"\newcommand{\myflag}{2}")
                .replace(
                    "SplitMeOne first sentence. SplitMeTwo second sentence. SplitMeThree third sentence.",
                    "SplitMeOne first sentence.\n\nSplitMeTwo second sentence.\n\nSplitMeThree third sentence.",
                )
                .replace("MergePartA begins here.\n\nMergePartB continues here.", "MergePartA begins here and MergePartB continues here.")
                .replace("DeleteMeCompletely paragraph should disappear cleanly.\n\n", "")
                .replace("MoveMeIntact paragraph with enough unique content to move cleanly across sections.\n\n", "")
                .replace("a = 3 + 4", "a = 3 + 2")
                .replace("Row2 & 82.0 \\\\", "Row2 & 88.5 \\\\")
                .replace("Row9 & 89.0 \\\\", "Row9 & 95.5 \\\\")
                .replace(
                    "Closing discussion remains stable here.",
                    "Closing discussion remains stable here.\n\nMoveMeIntact paragraph with enough unique content to move cleanly across sections.",
                )
            )
            (proj / "main.tex").write_bytes(edited.encode("utf8"))
            (proj / "plot.py").write_text("lr = 0.005\nprint(lr)\n", "utf8")
            (proj / "figs" / "curve.png").write_bytes(_tiny_png((200, 40, 40)))

            cat = desk.patches(dict(job, raw=True))
            ps = cat["patches"]

            def find_pids(pred):
                found = [p["patchId"] for p in ps if pred(p)]
                self.assertTrue(found, "Expected patch not found")
                return found

            raw_lines = raw.splitlines()

            def line_of(needle):
                return next(i + 1 for i, ln in enumerate(raw_lines) if needle in ln)

            l_pre = line_of(r"\newcommand{\myflag}")
            l_split = line_of("SplitMeOne")
            l_merge_a = line_of("MergePartA")
            l_merge_b = line_of("MergePartB")
            l_del = line_of("DeleteMeCompletely")
            l_move_src = line_of("MoveMeIntact")
            l_move_dst = line_of("Closing discussion")
            l_eq = line_of("a = 3 + 4")
            l_tbl1 = line_of("Row2 &")
            l_tbl2 = line_of("Row9 &")

            g_pre = dict(ids=["pre"], patches=find_pids(lambda p: p["file"] == "main.tex" and p["line"] == l_pre), why="update macro")
            g_split = dict(ids=["split"], patches=find_pids(lambda p: p["file"] == "main.tex" and p["line"] == l_split), why="split 1->3")
            g_merge = dict(ids=["merge"], patches=find_pids(lambda p: p["file"] == "main.tex" and l_merge_a <= p["line"] <= l_merge_b), why="merge 2->1")
            g_del = dict(ids=["del"], patches=find_pids(lambda p: p["file"] == "main.tex" and "DeleteMe" in p["before"]), why="delete para")
            g_move = dict(
                ids=["move"],
                patches=find_pids(lambda p: p["file"] == "main.tex" and ("MoveMeIntact" in p["before"] or "MoveMeIntact" in p["after"])),
                why="move para",
            )
            g_eq = dict(ids=["eq"], patches=find_pids(lambda p: p["file"] == "main.tex" and p["line"] == l_eq), why="fix formula")
            g_tbl1 = dict(ids=["tbl1"], patches=find_pids(lambda p: p["file"] == "main.tex" and p["line"] == l_tbl1), why="update row 2")
            g_tbl2 = dict(ids=["tbl2"], patches=find_pids(lambda p: p["file"] == "main.tex" and p["line"] == l_tbl2), why="update row 9")
            g_code = dict(ids=["code"], patches=find_pids(lambda p: p["file"] == "plot.py"), why="tune lr")
            g_media = dict(ids=["media"], files=["figs/curve.png"], why="replot curve")
            claimed = {pid for g in (g_pre, g_split, g_merge, g_del, g_move, g_eq, g_tbl1, g_tbl2, g_code) for pid in g.get("patches", [])}
            self.assertEqual(claimed, {p["patchId"] for p in ps})

            r1 = desk.submit(
                dict(
                    job=job["job"],
                    groups=[g_pre, g_split, g_merge, g_del, g_move, g_eq, g_tbl1, g_tbl2, g_code, g_media],
                    responses=[dict(id="resp", status="needsDecision", why="需确认指标口径")],
                )
            )
            rev_detail = detail(desk, dict(left=base["id"], right=r1["id"]))
            by_cid = {c["cid"]: c for c in rev_detail["changes"]}

            # 1->3 split & 2->1 merge collapsed cleanly.
            self.assertEqual(len(by_cid["split"]["parts"]), 1)
            self.assertEqual(len(by_cid["split"]["parts"][0]["paragraphs"][1]), 3)
            self.assertEqual(len(by_cid["merge"]["parts"]), 1)
            self.assertEqual(len(by_cid["merge"]["parts"][0]["paragraphs"][0]), 2)

            # Pure delete is located (has clips[0]) and NOT falsely marked 定位待确认.
            del_part = by_cid["del"]["parts"][0]
            self.assertEqual(del_part["op"], "delete")
            self.assertEqual(del_part["status"], "located")
            self.assertTrue(del_part["clips"][0])
            self.assertNotIn("定位待确认", del_part["major"])

            # Move is paired cleanly.
            move_part = by_cid["move"]["parts"][0]
            self.assertEqual(move_part["op"], "move")
            self.assertNotIn("公式内容变化", move_part["major"])

            # Formula preserves raw equations for KaTeX & resolve() recheck.
            eq_part = by_cid["eq"]["parts"][0]
            self.assertTrue(eq_part["formulas"][0] and eq_part["formulas"][1])
            self.assertNotEqual(eq_part["formulas"][0], eq_part["formulas"][1])

            # Longtable shows ONLY changed rows AND isolates tbl1 from tbl2!
            t1 = by_cid["tbl1"]["parts"][0]["tableDiff"]
            t2 = by_cid["tbl2"]["parts"][0]["tableDiff"]
            self.assertEqual(len(t1["changedRows"]), 1)
            self.assertEqual(t1["changedRows"][0]["after"][1], "88.5")
            self.assertEqual(len(t2["changedRows"]), 1)
            self.assertEqual(t2["changedRows"][0]["after"][1], "95.5")

            # Code, preamble, media, responseOnly all get first-class op & clean status.
            self.assertEqual(by_cid["code"]["parts"][0]["op"], "code")
            self.assertEqual(by_cid["code"]["parts"][0]["status"], "located")
            self.assertTrue(by_cid["code"]["parts"][0]["codeDiff"])
            self.assertEqual(by_cid["pre"]["parts"][0]["op"], "preamble")
            self.assertEqual(by_cid["pre"]["parts"][0]["status"], "located")
            self.assertTrue(by_cid["pre"]["parts"][0]["codeDiff"])
            self.assertEqual(by_cid["media"]["parts"][0]["op"], "media")
            self.assertTrue(all(by_cid["media"]["parts"][0]["mediaPreview"]))
            self.assertTrue(by_cid["resp"]["responseOnly"])

            # Round 2: withdraw pure-delete group ("del") & redo "eq" -> zero unowned ghost cards & archived zip/preview work!
            ticket = desk.post(
                "ticket",
                dict(
                    req,
                    proposal=r1["id"],
                    choices={"del": False},
                    feedback={"eq": dict(text="make it 3+5", base="previous")},
                ),
            )
            job2 = desk.checkout(ticket)
            p2_tex = Path(job2["project"]) / "main.tex"
            p2_tex.write_bytes(p2_tex.read_bytes().replace(b"a = 3 + 2", b"a = 3 + 5"))
            cat2 = desk.patches(dict(job2, raw=True))
            eq2_pid = next(p["patchId"] for p in cat2["patches"] if p["before"] == "4" and p["after"] == "5")
            r2 = desk.submit(dict(job=job2["job"], groups=[dict(ids=["eq"], patches=[eq2_pid], why="3+5")]))

            round_cmp = detail(desk, dict(left=r1["id"], right=r2["id"]))
            # Zero unowned file: ghost cards!
            self.assertFalse(any(c["id"].startswith("file:") for c in round_cmp["changes"]))
            by_r2 = {c["cid"]: c for c in round_cmp["changes"]}
            self.assertTrue(by_r2["del"]["withdrawn"])
            self.assertTrue(by_r2["split"]["unchangedInRound"])
            self.assertNotEqual(by_r2["split"]["area"], "本轮无变化")

            # Archived round /tex/zip/ and /tex/preview/ must succeed!
            zip_bytes, zip_ct = desk.get(f"/tex/zip/{r1['id']}")
            self.assertEqual(zip_ct, "application/zip")
            self.assertGreater(len(zip_bytes), 100)
            r1_rec = desk.round_records()[0]
            img_bytes, img_ct = desk.get(f"/tex/preview/{r1['id']}/{r1_rec['files']['figs/curve.png']}")
            self.assertEqual(img_ct, "image/png")
            self.assertTrue(img_bytes.startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
