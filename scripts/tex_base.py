"""Shared file and LaTeX integrity checks."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil


from datetime import datetime
from uuid import uuid4

BASE = Path(__file__).resolve().parents[1]
SKIP = {".autoleaf", ".git", ".svn", ".idea", ".vscode", ".venv", ".codex", "node_modules", "__pycache__"}
GENERATED = (".aux", ".log", ".fls", ".fdb_latexmk", ".synctex.gz", ".xdv", ".bcf",
             ".blg", ".toc", ".run.xml", ".nav", ".snm", ".vrb")
ENGINES = {"xelatex": "-xelatex", "pdflatex": "-pdf", "lualatex": "-lualatex"}
def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, raw):
    temp = path.with_name('.' + path.name + '.' + uuid4().hex + '.tmp')
    try:
        with temp.open('xb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            shutil.copymode(path, temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, data):
    save(path, json.dumps(data, ensure_ascii=False, indent=2).encode())


def ensure(condition, msg):
    if not condition:
        raise ValueError(msg)


def files(root):
    for folder, dirs, names in os.walk(root):
        parent = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (parent / d).is_symlink()
                         and not getattr(parent / d, "is_junction", lambda: False)())
        for name in sorted(names):
            path = parent / name
            if path.is_symlink() or name.endswith(GENERATED) or name.startswith(".~"):
                continue
            if path.is_file() and path.resolve().is_relative_to(root):
                yield path.relative_to(root).as_posix()


def locate_main(root, main):
    if main:
        selected = (root / main).resolve()
        ensure(selected.is_relative_to(root) and selected.suffix.lower() == ".tex" and
               selected.is_file(), "主稿路径必须指向项目内的 .tex 文件。")
        return selected.relative_to(root).as_posix()
    if (root / "main.tex").is_file():
        return "main.tex"
    candidates = [p for p in files(root) if p.lower().endswith(".tex") and
                  re.search(rb"(?m)^\s*\\documentclass\b", (root / p).read_bytes())]
    ensure(len(candidates) == 1, "请用 --main 指定入口 .tex 文件。候选为 " + ", ".join(candidates))
    return candidates[0]


def tool(name):
    found = shutil.which(name)
    if found:
        return found
    poppler = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin"
    if (poppler / (name + ".exe")).is_file():
        return str(poppler / (name + ".exe"))
    raise ValueError("缺少工具 " + name)


def now():
    return datetime.now().isoformat(timespec='seconds')


