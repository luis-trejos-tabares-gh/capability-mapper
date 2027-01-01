"""Cleans collected jobs and writes the files the site reads."""
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from .places import COUNTRY_NAMES, WORLDWIDE
from .providers import Job
from .skills import Skills, plain
from .titles import is_software

LATEST = 30
PER_COUNTRY = 300


def to_record(job: Job, skills: Skills, now: datetime) -> dict | None:
    """The small record the site needs, or None when the job isn't for this site."""
    title = re.sub(r"\s+", " ", job.title).strip()
    if not is_software(title) or not job.url.startswith("https://") or job.posted > now:
        return None
    return {
        "title": title,
        "company": job.company.strip(),
        "url": job.url,
        "source": job.source,
        "posted": job.posted.isoformat(timespec="seconds"),
        "remote": job.remote,
        "locations": sorted({n.strip() for n in job.locations if n.strip()}),
        "countries": sorted(job.countries),
        "skills": skills.find(f"{title}\n{plain(job.text)}"),
    }


def merge_repeats(records: list[dict]) -> list[dict]:
    """One record per company and title, newest first. Some employers post a job once per city."""
    merged: dict[tuple, dict] = {}
    for r in sorted(records, key=lambda r: (r["posted"], r["url"]), reverse=True):
        kept = merged.setdefault((r["company"].lower(), r["title"].lower()), r)
        if kept is not r:
            for k in ("locations", "countries", "skills"):
                kept[k] = sorted({*kept[k], *r[k]})
            kept["remote"] = kept["remote"] or r["remote"]
    return list(merged.values())


def _view(jobs: list[dict], limit: int, skills: Skills) -> dict:
    counts = Counter(s for j in jobs for s in j["skills"])
    order = {s["id"]: n for n, s in enumerate(skills.items)}
    demand = sorted(counts.items(), key=lambda kv: (-kv[1], order[kv[0]]))
    return {"total": len(jobs), "demand": demand, "jobs": jobs[:limit]}


def write(records: list[dict], skills: Skills, out: Path, now: datetime) -> dict[str, int]:
    """Writes latest.json, all.json and one file per country. Returns jobs per country."""
    jobs = merge_repeats(records)
    (out / "country").mkdir(parents=True, exist_ok=True)
    for old in (out / "country").glob("*.json"):
        old.unlink()

    def save(name: str, data: dict) -> None:
        (out / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    codes = sorted({c for j in jobs for c in j["countries"] if c in COUNTRY_NAMES})
    totals = {}
    for code in codes:
        local = [j for j in jobs if code in j["countries"] or WORLDWIDE in j["countries"]]
        totals[code] = len(local)
        save(f"country/{code}.json", _view(local, PER_COUNTRY, skills))
    save("all.json", _view(jobs, PER_COUNTRY, skills))
    save("latest.json", {
        "updated": now.isoformat(timespec="seconds"),
        "countries": sorted(([c, COUNTRY_NAMES[c], n] for c, n in totals.items()), key=lambda x: x[1]),
        "skills": {s["id"]: {"name": s["name"], "search": s["search"]} for s in skills.items},
        **_view(jobs, LATEST, skills),
    })
    return totals
