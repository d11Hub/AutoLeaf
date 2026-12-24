"""Immutable working trees for LaTeX edits, and isolated builds with SyncTeX."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from tex_base import BASE, ENGINES, digest, ensure, files, now, save, tool, write_json


def manifest(root, mains):
    pdfs = {Path(name).with_suffix(".pdf").as_posix() for name in mains}
    return {rel: digest((root / rel).read_bytes()) for rel in files(root) if rel not in pdfs}


def fingerprint(values):
    return digest(json.dumps(values, sort_keys=True).encode())


def copy_tree(root, target, hashes):
    target.mkdir(parents=True, exist_ok=False)
    for rel, checksum in hashes.items():
        original = root / rel
        ensure(original.resolve().is_relative_to(root), "项目内出现外部链接。")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, dest)
        ensure(digest(dest.read_bytes()) == checksum, "复制时项目正在变化，请重试。")


def compile_main(tree, name, engine):
    entry = tree / name
    ensure(
        re.fullmatch(r"[\w .()\-]+\.tex", entry.name, re.I) and not entry.name.startswith("-"),
        "主文件名请使用文字、数字、空格、括号、下划线或连字符。",
    )
    env = dict(os.environ, LC_ALL="C", LANG="C", openout_any="p", openin_any="p")
    command = [
        tool("latexmk"),
        "-norc",
        ENGINES[engine],
        "-synctex=1",
        "-no-shell-escape",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        entry.name,
    ]
    result = subprocess.run(
        command,
        cwd=entry.parent,
        env=env,
        capture_output=True,
        timeout=360,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    pdf = entry.with_suffix(".pdf")
    log = entry.with_suffix(".log")
    details = log.read_bytes() if log.is_file() else result.stdout + result.stderr
    from quality import diagnostics
    messages = diagnostics(details.decode("utf8", "replace"), name)
    if result.returncode or not pdf.is_file():
        error = ValueError(f"{name} 编译失败，正文已保留。\n" + details.decode("utf8", "replace")[-2000:])
        error.diagnostics = messages
        if not any(d["severity"] == "error" for d in messages):
            messages.append(dict(type="compileError", severity="error", file=name, message=str(error)))
        raise error
    return {
        "file": name,
        "pdf": pdf.relative_to(tree).as_posix(),
        "hash": digest(pdf.read_bytes()),
        "sync": entry.with_suffix(".synctex.gz").is_file(),
        "diagnostics": messages,
        "warnings": [d["message"] for d in messages],
    }


class Library:
    def __init__(self, root, mains, engine):
        self.root = root.resolve(strict=True)
        self.mains = mains
        self.engine = engine
        key = digest(os.path.normcase(str(self.root)).encode())[:16]
        self.store = BASE / "work" / key
        ensure(not self.store.is_relative_to(self.root), "请指定具体论文文件夹。")
        self.store.mkdir(parents=True, exist_ok=True)
        self.db = self.store / "versions.json"
        self.pending = self.store / "transaction.json"
        self.records = {}

    def load(self):
        if self.pending.exists():
            tx = json.loads(self.pending.read_text("utf8"))
            committed = self.db.exists() and digest(self.db.read_bytes()) == tx["commit"]
            self.recover(tx, committed)
        self.records = (
            json.loads(self.db.read_text("utf8"))
            if self.db.exists()
            else {"history": [], "proposal": None, "receipts": {}, "mains": self.mains}
        )
        ensure(self.records["mains"] == self.mains, "当前项目已关联主稿 " + ", ".join(self.records["mains"]))

    @property
    def current(self):
        return self.records["history"][-1] if self.records["history"] else None

    def directory(self, record):
        return self.store / record["id"]

    def inputs(self):
        return manifest(self.root, self.mains)

    def build(self, title, changes=None, restore=None):
        initial = self.inputs()
        if changes or restore:
            ensure(initial == self.current["files"], "论文文件已变化，请先重新编译。")
        folder = self.store / uuid4().hex
        tree = folder / "source"
        if restore:
            copy_tree(self.directory(restore) / "source", tree, restore["files"])
        else:
            copy_tree(self.root, tree, initial)
        for rel, content in (changes or {}).items():
            dest = tree / rel
            ensure(dest.resolve().is_relative_to(tree), "修改路径越界。")
            if content is None:
                dest.unlink()
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
        snapshot = manifest(tree, self.mains)
        build = folder / "build"
        copy_tree(tree, build, snapshot)
        compiled = [compile_main(build, main, self.engine) for main in self.mains]
        # Ignore timestamps and PDF metadata changes when the source and text layout are identical.
        for previous in reversed(self.records["history"]):
            if previous["files"] != snapshot or previous["engine"] != self.engine:
                continue
            for doc, prior in zip(compiled, previous["documents"]):

                def layout(path):
                    result = subprocess.run(
                        [tool("pdftotext"), "-bbox", path.name, "-"],
                        cwd=path.parent,
                        timeout=30,
                        capture_output=True,
                        check=True,
                    )
                    return result.stdout.partition(b"<body>")[2]

                try:
                    current_layout = layout(build / doc["pdf"])
                    old_layout = layout(self.directory(previous) / "build" / prior["pdf"])
                    if current_layout and current_layout == old_layout:
                        doc["hash"] = prior["hash"]
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass
            break
        ensure(initial == self.inputs(), "编译期间论文已变化，请重试。")
        return dict(
            id=folder.name,
            title=title,
            time=now(),
            files=snapshot,
            version=fingerprint(snapshot),
            engine=self.engine,
            documents=compiled,
        )

    def baseline(self, force=False):
        current = self.current
        if (
            not force
            and current
            and current["files"] == self.inputs()
            and current["engine"] == self.engine
        ):
            return
        ensure(not self.records["proposal"], "请先处理待审核建议稿，避免丢失修订。")
        record = self.build("重新编译" if current else "初始编译")
        if current and record["version"] == current["version"]:
            record.update(
                label=current["label"], title=current["title"], receipts=self.records["receipts"]
            )
            record = {**current, **record}
            self.records["history"][-1] = record
        else:
            record.update(
                label=f'v{len(self.records["history"])+1:02}', receipts=self.records["receipts"]
            )
            self.records["history"].append(record)
        self.records["proposal"] = None
        write_json(self.db, self.records)

    def recover(self, tx, committed):
        for rel, hashes in tx["changes"].items():
            path = self.root / rel
            ensure(path.resolve().is_relative_to(self.root) and not path.is_symlink(), "目标路径已变化。")
            actual = digest(path.read_bytes()) if path.exists() else None
            ensure(actual in hashes, f"{rel} 已被外部编辑，已保留全部备份。")
            expected = hashes[int(committed)]
            if actual != expected:
                if expected is None:
                    path.unlink()
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                original = self.store / tx["trees"][int(committed)] / "source" / rel
                raw = original.read_bytes()
                ensure(digest(raw) == expected, "备份内容与记录不符。")
                save(path, raw)
        self.pending.unlink()

    def publish(self, record, receipts):
        old = self.current
        ensure(self.inputs() == old["files"], "源文件已改变，请重新编译。")
        ensure(manifest(self.directory(record) / "source", self.mains) == record["files"], "快照内容已变化。")
        changes = {
            rel: [old["files"].get(rel), record["files"].get(rel)]
            for rel in old["files"].keys() | record["files"].keys()
            if old["files"].get(rel) != record["files"].get(rel)
        }
        ensure(changes, "没有可写入的改动。")
        for rel, (before, after) in changes.items():
            path = self.root / rel
            ensure(
                path.resolve() == path
                and path.resolve().is_relative_to(self.root)
                and not path.is_symlink(),
                "目标路径异常。",
            )
            ensure((digest(path.read_bytes()) if path.exists() else None) == before, "目标文件已变化。")
        record = dict(record, label=f'v{len(self.records["history"])+1:02}', receipts=receipts)
        updated = dict(
            self.records, history=self.records["history"] + [record], proposal=None, receipts=receipts
        )
        raw = json.dumps(updated, ensure_ascii=False, indent=2).encode()
        tx = dict(trees=[old["id"], record["id"]], changes=changes, commit=digest(raw))
        write_json(self.pending, tx)
        try:
            for rel, (before, after) in changes.items():
                path = self.root / rel
                ensure(
                    path.resolve().is_relative_to(self.root)
                    and not path.is_symlink()
                    and (digest(path.read_bytes()) if path.exists() else None) == before,
                    f"{rel} 已变化。",
                )
                if after is None:
                    path.unlink()
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                content = (self.directory(record) / "source" / rel).read_bytes()
                ensure(digest(content) == after, "建议稿已变化。")
                save(path, content)
            ensure(self.inputs() == record["files"], "写入期间检测到外部修改。")
            save(self.db, raw)
        except Exception:
            self.recover(tx, False)
            raise
        self.records = updated
        self.pending.unlink()
