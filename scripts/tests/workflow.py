from pathlib import Path
import tempfile, subprocess, sys, time, json, os

os.chdir(Path(__file__).resolve().parents[2])
sys.path.insert(0, str(Path("scripts").resolve()))
from viewer import call
from tex_base import BASE, digest
import shutil
from latex_compiler import manifest


def cli(*args):
    x = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "scripts/viewer.py", *args, "--url", u],
        capture_output=True,
    )
    if x.returncode:
        raise RuntimeError(x.stderr.decode("utf8"))
    return json.loads(x.stdout.decode("utf8"))


def put(name, obj):
    path = d / name
    path.write_text(json.dumps(obj, ensure_ascii=False), "utf8")
    return str(path)


(BASE / "work").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=BASE / "work") as tmp:
    d = Path(tmp)
    root = d / "小型项目"
    root.mkdir()
    (root / "main.tex").write_text(
        r"""\documentclass{article}
\usepackage{graphicx}
\begin{document}
\section{First}
This is our initial paragraph.

A short sentence in two different sections.

\includegraphics[width=0.4\linewidth]{curve.pdf}

\input{other}
\end{document}
""",
        "utf8",
    )
    (root / "other.tex").write_text(
        r"""\section{Second}

A short sentence in two different sections.

This is the original discussion.""",
        "utf8",
    )
    (root / "curve.pdf").write_bytes((BASE / "demo-ml/figures/curves.pdf").read_bytes())
    (root / "plot.py").write_text("# example A", "utf8")
    (root / "old.dat").write_text("sample", "utf8")
    orig = manifest(root, ["main.tex"])
    store = BASE / "work" / digest(os.path.normcase(str(root.resolve())).encode())[:16]
    assert not store.exists()
    server = subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            "scripts/viewer.py",
            "serve",
            "--root",
            str(root),
            "--engine",
            "pdflatex",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        u = server.stdout.readline().decode("utf8").strip().split("LIVE_URL=")[-1]
        print(u, flush=True)

        def api(x, b=None):
            return call(u, "/tex/" + x, b)

        v = api("view")
        assert not v["error"], v["error"]
        rows = cli("reading")
        print(
            "repeated locations",
            [(r["pid"], r["location"]) for r in rows["rows"] if r["text"].startswith("A short")],
            flush=True,
        )
        cmts = [
            dict(comment_id=id, body=body, target_type="document", file="main.tex")
            for id, body in [("a", "更新图表"), ("b", "扩写讨论")]
        ]
        r = call(u, "/api/comments", dict(base_revision=0, comments=cmts))
        api("select", dict(ids=["a"], revision=r["revision"], version=rows["version"]))
        assert cli("pending")["ids"] == ["a"]
        assert len(cli("pending", "--ids", "a,b")["comments"]) == 2
        row = rows["rows"][0]
        cli(
            "translations",
            "--batch",
            put("t.json", dict(version=rows["version"], translations={row["key"]: "第一部分"})),
        )
        assert api("view")["rows"][0]["other"] == "第一部分"
        job = cli("checkout", "--ids", "a,b")
        w = Path(job["project"])
        (w / "plot.py").write_text("# example B", "utf8")
        (w / "curve.pdf").write_bytes((BASE / "demo-ml/figures/subgroups.pdf").read_bytes())
        (w / "old.dat").unlink()
        (w / "data").mkdir()
        (w / "data/sample.csv").write_text("new data", "utf8")
        (w / "other.tex").write_text(
            (w / "other.tex")
            .read_text("utf8")
            .replace(
                "original discussion.", "revised discussion.\n\nWe analyse the shift in more detail."
            ),
            "utf8",
        )
        groups = [
            dict(ids=["a"], why="调整图", files=["curve.pdf", "plot.py", "old.dat", "data/sample.csv"]),
            dict(ids=["b"], why="扩写", files=["other.tex"]),
        ]
        batch = put("submit.json", dict(job=job["job"], groups=groups))
        files = cli("files", "--id", job["job"])
        assert files["added"] == ["data/sample.csv"] and files["deleted"] == ["old.dat"]
        try:
            cli("submit", "--batch", put("bad.json", dict(job=job["job"], groups=groups[:1])))
            raise AssertionError("missing group")
        except RuntimeError:
            pass
        x = cli("submit", "--batch", batch)
        from urllib.request import build_opener, ProxyHandler

        v = api("view")
        entry = next(c for c in v["patches"] if c.get("media"))
        image = (
            build_opener(ProxyHandler({}))
            .open(u + "tex/preview/" + x["id"] + "/" + entry["after"])
            .read()
        )
        assert image.startswith(b"\x89PNG")
        assert manifest(root, ["main.tex"]) == orig
        assert len(api("view")["patches"]) >= 5
        try:
            cli("submit", "--batch", batch)
            raise AssertionError("stale")
        except RuntimeError:
            pass
        print("PASS checkout, selection, translation, mixed diff, stale submit", flush=True)
        new = api("subset", dict(id=x["id"], ids=["a"]))
        api("apply", dict(id=new["id"]))
        assert (root / "plot.py").read_text("utf8") == "# example B"
        assert not (root / "old.dat").exists() and (root / "data/sample.csv").exists()
        assert manifest(root, ["main.tex"])["other.tex"] == orig["other.tex"]
        assert cli("pending")["ids"] == ["b"]
        print("PASS subset and publish", flush=True)
        v = api("view")
        api("restore", dict(id=v["versions"][0]["id"], version=v["current"]))
        assert manifest(root, ["main.tex"]) == orig
        print("PASS full restore", flush=True)

        def respond(cid, status="keep"):
            return dict(id=cid, status=status, why="Verified " + cid)

        def add(cid):
            inbox = call(u, "/api/comments")
            return call(
                u,
                "/api/comments",
                dict(
                    base_revision=inbox["revision"],
                    comments=inbox["comments"]
                    + [dict(comment_id=cid, body=cid, file="main.tex", target_type="document")],
                ),
            )

        def reject(action, payload):
            try:
                api(action, payload)
            except ValueError:
                return
            raise AssertionError("expected rejection")

        v = api("view")
        job = cli("checkout", "--ids", "a")
        add("c")
        reply = api("submit", dict(job=job["job"], responses=[respond("a")]))
        card = api("review", dict(left=v["current"], right=reply["id"]))["changes"][0]
        assert card["responseOnly"] and card["response"]["status"] == "keep"
        add("d")
        api("resolve", dict(id=reply["id"], ids=["a"]))
        assert api("view")["current"] == v["current"] and manifest(root, ["main.tex"]) == orig
        assert api("view")["receipts"]["a"]["resolution"] == "closed"
        print("PASS pure answer without source or version change", flush=True)
        v = api("view")
        old = next(r for r in v["rows"] if "initial paragraph" in r["text"])
        doc = next(r for r in v["versions"] if r["id"] == v["current"])["documents"][0]
        short = dict(
            comment_id="word",
            body="check pronoun",
            target_type="pdf",
            file="main.tex",
            quote="our",
            pdf=dict(old["location"][0], hash=doc["hash"], point=[180, 160], mode="text"),
        )
        inbox = call(u, "/api/comments")
        saved = call(
            u,
            "/api/comments",
            dict(base_revision=inbox["revision"], comments=inbox["comments"] + [short]),
        )
        assert saved["comments"][-1]["paragraph_hash"]
        job = cli("checkout", "--ids", "b,c")
        path = Path(job["project"]) / "main.tex"
        source = path.read_text("utf8")
        path.write_text(source.replace("initial", r"\brokencommand"), "utf8")
        failed = cli("check", "--id", job["job"])
        assert not failed["ok"] and any(d["severity"] == "error" for d in failed["diagnostics"])
        assert not api("view")["proposal"]
        path.write_text(source.replace("initial", r"earlier \ref{absent}"), "utf8")
        warning = cli("check", "--id", job["job"])
        assert any(d.get("key") == "absent" for d in warning["audit"]["newDiagnostics"])
        path.write_text(source.replace("initial", "improved"), "utf8")
        checked = cli("check", "--id", job["job"])
        assert checked["ok"] and not api("view")["proposal"]
        assert not checked["reused"] and warning["digest"] != checked["digest"]
        assert not checked["audit"]["newDiagnostics"]
        assert cli("check", "--id", job["job"], "--all")["reused"]
        add("e")
        blocks = cli("patches", "--id", job["job"])
        assert "patches" not in blocks and blocks["blocks"]
        group = dict(ids=["b"], blocks=[b["blockId"] for b in blocks["blocks"]], why="Revised")
        reply = api(
            "submit",
            dict(
                job=job["job"],
                groups=[group],
                responses=[respond("b", "partial"), respond("c", "needsDecision")],
            ),
        )
        assert reply["reused"] and reply["pdf"] == checked["pdf"]
        add("f")
        cards = api("review", dict(left=v["current"], right=reply["id"]))["changes"]
        assert [c["responseOnly"] for c in cards] == [False, True]
        api("apply", dict(id=reply["id"]))
        v = api("view")
        assert v["receipts"]["b"]["response"]["status"] == "partial"
        assert v["receipts"]["c"]["resolution"] == "closed"
        assert set(cli("pending")["ids"]) == set("def") | {"word"}
        candidate = v["candidates"]["word"]["options"][0]
        assert candidate["pdf"]["page"] == 1 and not candidate["high"]
        image = build_opener(ProxyHandler({})).open(u + "tex/origin/word").read()
        assert image.startswith(b"\x89PNG")
        inbox = call(u, "/api/comments")
        note = next(c for c in inbox["comments"] if c["comment_id"] == "word")
        note.update(pdf=candidate["pdf"], paragraph_hash="")
        call(u, "/api/comments", dict(base_revision=inbox["revision"], comments=inbox["comments"]))
        assert cli("checkout", "--ids", "word")["comments"][0]["source"]["match"] != "stale"
        print("PASS medium candidate, old screenshot, confirmation and cache invalidation", flush=True)
        assert "improved" in (root / "main.tex").read_text("utf8")
        job = cli("checkout", "--ids", "d")
        inbox = call(u, "/api/comments")
        selected = next(c for c in inbox["comments"] if c["comment_id"] == "d")
        selected["body"] = "changed"
        call(u, "/api/comments", dict(base_revision=inbox["revision"], comments=inbox["comments"]))
        reject("submit", dict(job=job["job"], responses=[respond("d")]))
        print(
            "PASS check repair, block submit, mixed answers, concurrent comments and edit guard",
            flush=True,
        )
    finally:
        server.terminate()
        server.wait()
        if store.exists() and store.resolve().parent == (BASE / "work").resolve():
            shutil.rmtree(store)
