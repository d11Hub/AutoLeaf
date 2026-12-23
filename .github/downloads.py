"""Update the two README counters from package downloads and daily GitHub clones."""
import json
import re
import subprocess
import time
import os
from datetime import datetime, timezone, timedelta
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


START = "2026-12-22"
CLONES = Path(".github/clones.tsv")
# Counts already observed for older ZIPs when tracking began.
BASE = {910601012: 16, 910585054: 2}


def clone_counts(today):
    days = dict(line.split() for line in CLONES.read_text().splitlines())
    incoming = os.environ.get("DAILY_CLONES")
    if incoming:
        counts = json.loads(incoming)
        if not isinstance(counts, dict) or not 1 <= len(counts) <= 14:
            raise ValueError("Invalid traffic snapshot")
        for day, n in counts.items():
            if (datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day
                    or type(n) is not int or n < 0):
                raise ValueError("Invalid date or clone count")
    elif os.environ.get("TRAFFIC_TOKEN") or not os.environ.get("GITHUB_ACTIONS"):
        env = os.environ.copy()
        if env.get("TRAFFIC_TOKEN"):
            env["GH_TOKEN"] = env["TRAFFIC_TOKEN"]
        result = subprocess.run(["gh", "api", "repos/d11Hub/AutoLeaf/traffic/clones"],
                                env=env, stdout=subprocess.PIPE)
        if result.returncode:
            print("::warning::Traffic API unavailable. Using saved clone counts.")
            counts = {}
        else:
            counts = {r["timestamp"][:10]: r["count"] for r in json.loads(result.stdout)["clones"]}
    else:
        counts = {}
    for day, n in counts.items():
        if START <= day < today.isoformat():
            days[day] = str(n)
    if days and max(days) < (today - timedelta(days=2)).isoformat():
        print("::warning::Last clone update through " + max(days))
    if not days:
        raise SystemExit("No completed day available")
    CLONES.write_text("".join(f"{d}\t{days[d]}\n" for d in sorted(days)), newline="\n")
    cutoff = (today - timedelta(days=7)).isoformat()
    return sum(map(int, days.values())), sum(int(n) for d,n in days.items() if d >= cutoff), max(days)


def main():
    pages = json.loads(subprocess.check_output([
        "gh", "api", "repos/d11Hub/AutoLeaf/releases?per_page=100",
        "--paginate", "--slurp"
    ]))
    assets = packages(pages)
    if not assets:
        raise SystemExit("No installation packages found. Keeping the previous counters.")
    total = sum(max(0, a["download_count"] - BASE.get(a["id"], 0)) for a in assets)
    clones, recent, _ = clone_counts(datetime.now(timezone.utc).date())
    history = [tuple(map(int, line.split())) for line in HISTORY.read_text().splitlines()]
    weekly = update(history, int(time.time()), total)
    total += clones
    weekly += recent
    for file, line in [
        ("README.md", f"📦 仓库累计获取 {total:,} 次　｜　📈 近 7 日新增 {weekly:,} 次"),
        ("README.en.md", f"📦 Downloads + clones {total:,}　｜　📈 Last 7 days {weekly:,}"),
    ]:
        path = Path(file)
        new, count = BLOCK.subn(f"<!-- downloads:start -->\n<h3 align=\"center\">{line}</h3>\n<!-- downloads:end -->", path.read_text(encoding="utf8"))
        if count != 1:
            raise SystemExit(f"Missing or duplicate counter in {file}")
        path.write_text(new, encoding="utf8", newline="\n")
    HISTORY.write_text("".join(f"{t}\t{n}\n" for t, n in history), newline="\n")


if __name__ == "__main__":
    main()
