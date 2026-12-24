"""Launch AutoLeaf or submit an authorized batch."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler
import webbrowser

from autoleaf import AutoLeaf as RevisionDesk
from live_server import LiveWorkbenchState, create_live_server
from read_comments import LocalOnly
from tex_base import SKIP as SKIP_DIRS
from tex_base import BASE, ENGINES, ensure, locate_main, save


@contextmanager
def exclusive(directory):
    with (directory / "session.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def call(url, action, body=None):
    url = url.rstrip("/")
    ensure(re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", url), "地址必须是本机实时看板。")
    http = build_opener(ProxyHandler({}), LocalOnly())
    request = url + action
    if body is not None:
        token = call(url, "/api/state")["live"]["csrf_token"]
        request = Request(
            request,
            json.dumps(body, ensure_ascii=False).encode(),
            {"Origin": url, "X-SPV-Token": token, "Content-Type": "application/json"},
        )
    try:
        with http.open(request, timeout=600 if body else 10) as response:
            return json.load(response)
    except HTTPError as e:
        raise ValueError(json.load(e).get("error", "请求失败")) from e


def start(args):
    ensure(bool(args.root) != args.demo, "请选择 --demo 或 --root 论文文件夹。")
    if args.demo:
        import shutil

        sample = BASE / "work" / "shortcut-study"
        if not sample.exists():
            shutil.copytree(BASE / "demo-ml", sample)
        root = sample.resolve(strict=True)
    else:
        root = args.root.resolve(strict=True)
        if root.is_file() and root.suffix.lower() == ".zip":
            from import_project import unpack

            root = unpack(root)
        ensure(root.is_dir(), "请指定 LaTeX 项目文件夹或 ZIP。")
    main = locate_main(root, args.main)
    peer = args.peer
    mains = [main] + ([locate_main(root, peer)] if peer else [])
    desk = RevisionDesk(root, mains, args.engine)
    session = desk.store / "url.txt"
    if session.exists():
        url = session.read_text("utf8").strip()
        try:
            existing = call(url, "/tex/info")
        except (ValueError, OSError):
            existing = None
        if existing and existing["root"] == str(root):
            ensure(existing["main"] == main and existing["engine"] == args.engine, "当前项目已有不同入口或引擎的会话。")
            print("LIVE_URL=" + url, flush=True)
            if args.open:
                webbrowser.open(url)
            return
    with exclusive(desk.store):
        desk.load()
        try:
            desk.baseline()
        except (OSError, ValueError) as exc:
            desk.build_error = str(exc)
            print(str(exc), file=sys.stderr, flush=True)
        state = LiveWorkbenchState(
            root,
            desk.store / "comments.json",
            SKIP_DIRS,
            desk.analyze,
            desk.payload,
            BASE / "templates/workbench.html",
            None,
        )
        state.desk = desk
        desk.server_state = state
        if args.demo and desk.current:
            desk.seed_demo()
        if not desk.build_error:
            from continuity import migrate

            migrate(desk)
        with create_live_server(state, args.port) as server:
            url = f"http://127.0.0.1:{server.server_port}/"
            save(session, url.encode())
            print("LIVE_URL=" + url, flush=True)
            print("INBOX_PATH=" + str(state.inbox_path), flush=True)
            if args.open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            finally:
                session.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "serve",
            "sessions",
            "pending",
            "checkout",
            "files",
            "patches",
            "check",
            "submit",
            "reading",
            "missing",
            "proof",
            "translations",
            "terms",
            "apply",
            "discard",
            "restore",
            "build",
        ],
    )
    parser.add_argument("--root", type=Path)
    parser.add_argument("--main")
    parser.add_argument("--peer")
    parser.add_argument("--engine", choices=ENGINES, default="xelatex")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--url")
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--revision", type=int)
    parser.add_argument("--version")
    parser.add_argument("--ids")
    parser.add_argument("--id")
    parser.add_argument("--task")
    parser.add_argument("--left")
    parser.add_argument("--brief", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    if args.task:
        ensure(
            args.action == "checkout"
            and not any([args.ids, args.id, args.version, args.revision is not None]),
            "--task 仅用于独立 checkout，不可同时指定其他范围。",
        )
    if args.action == "serve":
        return start(args)
    if args.action == "sessions":
        for path in (BASE / "work").glob("*/url.txt"):
            u = path.read_text("utf8").strip()
            try:
                info = call(u, "/tex/info")
                if info.get("store") == str(path.parent):
                    print(
                        json.dumps(dict(url=u, root=info["root"], main=info["main"]), ensure_ascii=False)
                    )
            except (OSError, ValueError):
                pass
        return
    ensure(args.url, "请指定 --url。")
    u = args.url
    if args.task or args.action in ("missing", "proof"):
        body = dict(task=args.task) if args.task else dict(id=args.id, left=args.left, all=args.all)
        print(json.dumps(call(u, "/tex/" + args.action, body), ensure_ascii=False))
        return
    view = call(u, "/tex/view")
    current = next((v for v in view["versions"] if v["id"] == view["current"]), {})
    payload = dict(id=args.id, version=args.version or current.get("version"))
    action = args.action
    if action in ("files", "patches", "check"):
        result = call(u, "/tex/" + action, dict(job=args.id, raw=args.raw, all=args.all))
    elif action == "reading":
        result = {k: view[k] for k in ("root", "main", "direction", "rows", "terms", "current")}
        result.update(version=current["version"])
    else:
        if action in ("pending", "checkout"):
            comments = call(u, "/api/comments")
            payload.update(
                revision=args.revision if args.revision is not None else comments["revision"],
                proposal=args.id or view["proposal"],
            )
            payload["brief"] = args.brief
            if args.ids:
                payload.update(ids=args.ids.split(","))
        if action in ("submit", "terms", "translations"):
            ensure(args.batch, "请指定 --batch。")
            payload = json.loads(args.batch.read_text("utf-8-sig"))
        if action == "translations" and args.id:
            payload.update(id=args.id, left=args.left)
        if action == "restore":
            payload["version"] = view["current"]
        result = call(u, "/tex/" + action, payload)
    if args.brief and action == "reading":
        result["rows"] = [
            {k: row[k] for k in ("key", "pid", "text")} for row in result["rows"] if not row["other"]
        ]
    if args.brief and action == "files":
        result = {k: result[k] for k in ("sinceCheckout", "added", "deleted")}
    print(json.dumps(result, ensure_ascii=False, indent=None if args.brief else 2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
