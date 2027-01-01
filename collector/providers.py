"""Reads each job provider and yields jobs in one shape."""
import logging
import os
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests

from .places import WORLDWIDE, countries

log = logging.getLogger(__name__)
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%-]*")


class ProviderError(Exception):
    """A provider failed in a way that makes its results unusable."""


@dataclass
class Job:
    source: str
    company: str
    title: str
    url: str
    posted: datetime
    locations: list[str]
    countries: set[str]
    remote: bool
    text: str = field(repr=False)


def _date(value: str | int | float) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _places(names: list[str]) -> set[str]:
    return set().union(*(countries(n) for n in names)) if names else set()


class Client:
    """One request per `interval` seconds, with retries when a provider says to wait."""

    def __init__(self, interval: float, headers: dict | None = None):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "capability-mapper", **(headers or {})})
        self.interval = interval
        self._next = 0.0

    def get(self, url: str, **params):
        """Parsed JSON, or None when the page doesn't exist."""
        problem = "no attempt"
        for attempt in range(3):
            time.sleep(max(0.0, self._next - time.monotonic()))
            self._next = time.monotonic() + self.interval
            try:
                r = self.session.get(url, params=params, timeout=40)
                if r.status_code == 200:
                    return r.json()
                if r.status_code == 404:
                    return None
                problem = f"HTTP {r.status_code}"
                wait = r.headers.get("Retry-After", "")
                wait = int(wait) if wait.isdigit() else 5 * 2**attempt
                if r.status_code not in (429, 500, 502, 503, 504) or wait > 120:
                    break
            except (requests.RequestException, ValueError) as e:
                problem, wait = type(e).__name__, 5 * 2**attempt
            self._next = time.monotonic() + wait
        raise ProviderError(problem)


def _greenhouse(client: Client, slug: str, company: str) -> Iterator[Job]:
    data = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", content="true")
    for j in (data or {}).get("jobs", []):
        name = (j.get("location") or {}).get("name") or ""
        found = countries(name) or _places([o.get("location") or "" for o in j.get("offices") or []])
        yield Job("Greenhouse", j.get("company_name") or company, j["title"], j["absolute_url"],
                  _date(j.get("first_published") or j["updated_at"]), [name], found,
                  "remote" in name.lower(), j.get("content") or "")


def _ashby(client: Client, slug: str, company: str) -> Iterator[Job]:
    data = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    for j in (data or {}).get("jobs", []):
        if not j.get("isListed", True):
            continue
        spots = [j, *(j.get("secondaryLocations") or [])]
        names = [s["location"] for s in spots if s.get("location")]
        address = [((s.get("address") or {}).get("postalAddress") or s.get("address") or {}).get("addressCountry")
                   for s in spots]
        yield Job("Ashby", company, j["title"], j["jobUrl"], _date(j["publishedAt"]), names,
                  _places(names) | _places([a for a in address if a]),
                  # isRemote is also true for hybrid jobs.
                  j.get("workplaceType") == "Remote", j.get("descriptionPlain") or "")


def _lever(client: Client, slug: str, company: str) -> Iterator[Job]:
    for j in client.get(f"https://api.lever.co/v0/postings/{slug}", mode="json") or []:
        cat = j.get("categories") or {}
        names = cat.get("allLocations") or [cat.get("location") or ""]
        lists = " ".join(f"{x.get('text', '')} {x.get('content', '')}" for x in j.get("lists") or [])
        text = f"{j.get('descriptionPlain') or ''} {lists} {j.get('additionalPlain') or ''}"
        yield Job("Lever", company, j["text"], j["hostedUrl"], _date(j["createdAt"]), names,
                  _places(names) | ({j["country"]} if j.get("country") else set()),
                  j.get("workplaceType") == "remote", text)


BOARD_READERS = {"greenhouse": _greenhouse, "ashby": _ashby, "lever": _lever}


def read_boards(ats: str, boards: list[dict], stop: threading.Event, interval: float = 1.0) -> Iterator[Job]:
    """Every job on every board of one provider. Gives up if many boards fail."""
    client, failed = Client(interval), 0
    for n, b in enumerate(boards, 1):
        if stop.is_set():
            return
        if not SLUG.fullmatch(b["slug"]):
            log.warning("%s: skipped a board with an invalid name", ats)
            continue
        company = b["company_name"] or re.sub(r"[-_]+", " ", b["slug"]).title()
        try:
            yield from BOARD_READERS[ats](client, b["slug"], company)
        except (ProviderError, KeyError, TypeError, ValueError, AttributeError) as e:
            failed += 1
            log.warning("%s/%s failed: %r", ats, b["slug"], e)
            if failed > 10 and failed > n * 0.2:
                raise ProviderError(f"{ats}: {failed} of {n} boards failed") from e
        if n % 250 == 0:
            log.info("%s: %d of %d boards read", ats, n, len(boards))


QUERIES = ["software engineer", "developer", "devops", "data engineer", "qa engineer", "machine learning engineer"]


def read_himalayas(stop: threading.Event, pages: int = 25) -> Iterator[Job]:
    """The newest matches for each query. Without a key the shared limit runs out quickly."""
    key = os.environ.get("HIMALAYAS_API_KEY")
    if not key:
        log.warning("himalayas: skipped, HIMALAYAS_API_KEY is not set")
        return
    client = Client(1.1, {"Authorization": f"Bearer {key}"})
    seen: set[str] = set()
    for query in QUERIES:
        for page in range(1, pages + 1):
            if stop.is_set():
                return
            data = client.get("https://himalayas.app/jobs/api/search", q=query, sort="recent", page=page)
            jobs = (data or {}).get("jobs") or []
            if not jobs:
                break
            for j in jobs:
                if j["guid"] in seen:
                    continue
                seen.add(j["guid"])
                names = [x if isinstance(x, str) else x["name"] for x in j.get("locationRestrictions") or []]
                # The apply link must be used unchanged; no restrictions means worldwide.
                yield Job("Himalayas", j["companyName"], j["title"], j["applicationLink"], _date(j["pubDate"]),
                          names or ["Worldwide"], _places(names) if names else {WORLDWIDE}, True,
                          j.get("description") or "")
