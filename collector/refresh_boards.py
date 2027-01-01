"""Updates config/boards.csv from the open directory: python -m collector.refresh_boards"""
import csv
import io
import sys

import requests

from .__main__ import ROOT, read_csv
from .providers import BOARD_READERS, SLUG

URL = "https://raw.githubusercontent.com/storesignalhq/ats-job-boards/main/boards.csv"
FIELDS = ["ats", "slug", "company_name"]


def select(rows: list[dict]) -> list[dict]:
    """Boards on the providers we read. Names go into request URLs, so odd ones are dropped."""
    keep = {(r["ats"], r["slug"]): {f: r[f] for f in FIELDS}
            for r in rows if r["ats"] in BOARD_READERS and SLUG.fullmatch(r["slug"])}
    return [keep[k] for k in sorted(keep)]


def main() -> int:
    path = ROOT / "config/boards.csv"
    r = requests.get(URL, timeout=60)
    r.raise_for_status()
    new, old = select(list(csv.DictReader(io.StringIO(r.text)))), read_csv(path)
    if len(new) < len(old) * 0.7:
        print(f"Not updated: the directory shrank from {len(old)} to {len(new)} boards", file=sys.stderr)
        return 1
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(new)
    print(f"{len(old)} boards before, {len(new)} now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
