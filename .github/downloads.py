"""Update the two README counters from public GitHub release assets."""
import json
import re
import subprocess
import time
from pathlib import Path

WEEK = 7 * 86400
HISTORY = Path(".github/downloads.tsv")
PACKAGE = re.compile(r"autoleaf[-_]v?\d.*\.zip", re.I)
BLOCK = re.compile(r"<!-- downloads:start -->.*?<!-- downloads:end -->", re.S)


def packages(pages):
    return [a for page in pages for release in page if not release["draft"]
            for a in release["assets"] if PACKAGE.fullmatch(a["name"])]


def update(history, now, total):
    # Store only changes. Keep the last point before the seven-day boundary.
    cutoff = now - WEEK
    while len(history) > 1 and history[1][0] <= cutoff:
        history.pop(0)
    if not history or history[-1][1] != total:
        history.append((now, total))
    baseline = history[0][1] if history[0][0] <= cutoff else 0
    return max(0, total - baseline)


def main():
    pages = json.loads(subprocess.check_output([
        "gh", "api", "repos/d11Hub/AutoLeaf/releases?per_page=100",
        "--paginate", "--slurp"
    ]))
    assets = packages(pages)
    if not assets:
        raise SystemExit("No installation packages found. Keeping the previous counters.")
    total = sum(a["download_count"] for a in assets)
    history = [tuple(map(int, line.split())) for line in HISTORY.read_text().splitlines()]
    weekly = update(history, int(time.time()), total)
    for file, line in [
        ("README.md", f"📦 累计下载 {total:,} 次　｜　📈 近 7 日新增 {weekly:,} 次"),
        ("README.en.md", f"📦 Package downloads {total:,}　｜　📈 Last 7 days {weekly:,}"),
    ]:
        path = Path(file)
        new, count = BLOCK.subn(f"<!-- downloads:start -->\n<h3 align=\"center\">{line}</h3>\n<!-- downloads:end -->", path.read_text(encoding="utf8"))
        if count != 1:
            raise SystemExit(f"Missing or duplicate counter in {file}")
        path.write_text(new, encoding="utf8", newline="\n")
    HISTORY.write_text("".join(f"{t}\t{n}\n" for t, n in history), newline="\n")


if __name__ == "__main__":
    main()
