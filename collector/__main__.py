"""Collects jobs and writes the site's data: python -m collector"""
import argparse
import csv
import logging
import random
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import build
from .providers import BOARD_READERS, ProviderError, read_boards, read_himalayas
from .skills import Skills

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("collector")


def read_csv(path: str | Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_boards() -> dict[str, list[dict]]:
    skip = {(r["ats"], r["slug"]) for r in read_csv(ROOT / "config/excluded_boards.csv")}
    boards: dict[tuple, dict] = {}
    for name in ("boards.csv", "extra_boards.csv"):
        for r in read_csv(ROOT / "config" / name):
            if r["ats"] in BOARD_READERS and (r["ats"], r["slug"]) not in skip:
                boards[r["ats"], r["slug"]] = r
    return {ats: [b for (a, _), b in boards.items() if a == ats] for ats in BOARD_READERS}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sample", type=int, metavar="N", help="read only N random boards per provider")
    p.add_argument("--only", metavar="FILE", help="read only the boards in this config file")
    p.add_argument("--out", type=Path, default=ROOT / "site/data")
    p.add_argument("--min-jobs", type=int, default=0, help="fail without writing below this many jobs")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    now = datetime.now(timezone.utc)
    skills = Skills(ROOT / "config/capabilities.json")
    boards = load_boards()
    if args.only:
        keep = {(r["ats"], r["slug"]) for r in read_csv(args.only)}
        boards = {a: [b for b in bs if (a, b["slug"]) in keep] for a, bs in boards.items()}
    if args.sample:
        boards = {a: random.Random(a).sample(bs, min(args.sample, len(bs))) for a, bs in boards.items()}

    stop = threading.Event()

    def collect(jobs) -> list[dict]:
        try:
            return [r for j in jobs if (r := build.to_record(j, skills, now))]
        except BaseException:
            stop.set()  # One unusable provider fails the run, so the live site keeps its last data.
            raise

    sources = [read_boards(ats, bs, stop) for ats, bs in boards.items()] + [read_himalayas(stop)]
    with ThreadPoolExecutor(len(sources)) as pool:
        futures = [pool.submit(collect, s) for s in sources]
    try:
        records = [r for f in futures for r in f.result()]
    except ProviderError as e:
        log.error("Nothing written: %s", e)
        return 1

    unique = len(build.merge_repeats([dict(r) for r in records]))
    if unique < args.min_jobs:
        log.error("Nothing written: %d jobs is below the minimum of %d", unique, args.min_jobs)
        return 1
    totals = build.write(records, skills, args.out, now)
    log.info("%d jobs in %d countries, by source: %s", unique, len(totals), dict(Counter(r["source"] for r in records)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
