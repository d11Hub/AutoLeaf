from pathlib import Path
import tempfile, subprocess, sys, time, json, os

os.chdir(Path(__file__).resolve().parents[2])
sys.path.insert(0, str(Path("scripts").resolve()))
from viewer import call
from tex_base import BASE
from latex_compiler import manifest


def cli(*args):
    x = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "scripts/viewer.py", *args, "--url", u], capture_output=True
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
    finally:
        server.terminate()
        server.wait()
