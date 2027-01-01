import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from collector import build, providers
from collector.__main__ import load_boards
from collector.places import WORLDWIDE, countries
from collector.providers import Job
from collector.refresh_boards import select
from collector.skills import Skills, plain
from collector.titles import is_software

SKILLS = Skills(Path(__file__).resolve().parent.parent / "config/capabilities.json")
NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


def job(**kw):
    base = dict(source="Lever", company="Acme", title="Software Engineer", url="https://x.test/1",
                posted=NOW - timedelta(days=1), locations=["San José, Costa Rica"], countries={"CR"},
                remote=False, text="Python")
    return Job(**base | kw)


class Places(unittest.TestCase):
    def test_locations(self):
        cases = {
            "San José, Costa Rica": {"CR"}, "Heredia, Heredia, Costa Rica": {"CR"}, "San Francisco, CA": {"US"},
            "Atlanta, Georgia": {"US"}, "Tbilisi, Georgia": {"GE"}, "Bangalore, IN": {"IN"}, "Berlin, DE": {"DE"},
            "Austin, TX; London, UK": {"US", "GB"}, "Toronto, ON": {"CA"}, "London, ON": {"CA"},
            "Remote - Brazil": {"BR"}, "Remote (US)": {"US"}, "Remote": set(), "": set(),
            "Anywhere": {WORLDWIDE}, "USA": {"US"}, "Paris": {"FR"}, "New York or Remote": {"US"},
        }
        for text, want in cases.items():
            with self.subTest(text):
                self.assertEqual(countries(text), want)

    def test_regions_include_their_countries(self):
        self.assertIn("CR", countries("Remote, Latin America"))
        self.assertNotIn("US", countries("LATAM"))


class Titles(unittest.TestCase):
    def test_kept(self):
        for t in ["Senior Software Engineer II, iOS", "Full Stack Developer", ".NET Developer", "C++ Engineer",
                  "Engineer, Data Platform", "Site Reliability Engineer", "SRE", "QA Automation Engineer", "Go Developer"]:
            with self.subTest(t):
                self.assertTrue(is_software(t))

    def test_dropped(self):
        for t in ["Sales Engineer, Cloud", "Mechanical Engineer", "Data Center Engineer", "Customer Support Engineer",
                  "Product Manager", "Data Analyst", "Real Estate Developer"]:
            with self.subTest(t):
                self.assertFalse(is_software(t))


class SkillMatching(unittest.TestCase):
    def test_whole_words(self):
        self.assertEqual(SKILLS.find("We use JavaScript daily"), ["javascript"])
        self.assertEqual(SKILLS.find("Experience with Java, C# and C++"), ["java", "csharp", "cpp"])

    def test_everyday_words_are_not_skills(self):
        self.assertEqual(SKILLS.find("Go above and beyond, take a rest, react quickly? No: be swift."), ["react"])
        self.assertIn("go", SKILLS.find("Python, Go, or Rust"))

    def test_double_escaped_html(self):
        self.assertEqual(plain("&lt;p&gt;R&amp;amp;D&lt;/p&gt;").strip(), "R&D")

    def test_ids_are_unique(self):
        ids = [s["id"] for s in SKILLS.items]
        self.assertEqual(len(ids), len(set(ids)))


class Build(unittest.TestCase):
    def record(self, **kw):
        return build.to_record(job(**kw), SKILLS, NOW)

    def test_rejects_unsafe_or_future_jobs(self):
        self.assertIsNone(self.record(url="javascript:alert(1)"))
        self.assertIsNone(self.record(posted=NOW + timedelta(days=1)))

    def test_repeats_become_one_job_with_every_location(self):
        a = self.record(locations=["Cartago"])
        b = self.record(locations=["Heredia"], posted=NOW - timedelta(days=9), url="https://x.test/2")
        merged = build.merge_repeats([b, a])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["locations"], ["Cartago", "Heredia"])
        self.assertEqual(merged[0]["url"], "https://x.test/1")

    def test_files(self):
        records = [self.record(title=f"Software Engineer {n}", posted=NOW - timedelta(hours=n)) for n in range(40)]
        records.append(self.record(title="Backend Engineer", countries={WORLDWIDE}))
        records.append(self.record(title="Frontend Engineer", countries=set()))
        with TemporaryDirectory() as d:
            out = Path(d)
            self.assertEqual(build.write(records, SKILLS, out, NOW), {"CR": 41})
            latest = json.loads((out / "latest.json").read_text())
            cr = json.loads((out / "country/CR.json").read_text())
        self.assertEqual(len(latest["jobs"]), 30)
        self.assertEqual(latest["total"], 42)
        dates = [j["posted"] for j in latest["jobs"]]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(cr["total"], 41)
        self.assertEqual(cr["demand"][0], ["python", 41])


class Providers(unittest.TestCase):
    def read(self, ats, payload):
        with mock.patch.object(providers.Client, "get", return_value=payload):
            return list(providers.read_boards(ats, [{"slug": "acme", "company_name": "Acme"}], mock.Mock(is_set=lambda: False)))

    def test_ashby_hybrid_is_not_remote_and_unlisted_is_skipped(self):
        j = dict(title="Engineer", jobUrl="https://x", publishedAt="2026-12-01T00:00:00.000+00:00", location="Remote",
                 isRemote=True, workplaceType="Hybrid", address={"postalAddress": {"addressCountry": "Costa Rica"}})
        [got] = self.read("ashby", {"jobs": [j, {**j, "isListed": False}]})
        self.assertFalse(got.remote)
        self.assertEqual(got.countries, {"CR"})

    def test_lever(self):
        [got] = self.read("lever", [dict(text="Dev", hostedUrl="https://x", createdAt=1794906507301, country="CR",
                                         categories={"location": "Remote"}, lists=[{"text": "Must", "content": "<li>Kafka</li>"}])])
        self.assertEqual((got.countries, got.posted.year), ({"CR"}, 2026))
        self.assertIn("Kafka", got.text)

    def test_many_failures_stop_the_run(self):
        boards = [{"slug": f"b{n}", "company_name": ""} for n in range(20)]
        with mock.patch.object(providers.Client, "get", side_effect=providers.ProviderError("HTTP 500")):
            with self.assertLogs(), self.assertRaises(providers.ProviderError):
                list(providers.read_boards("lever", boards, mock.Mock(is_set=lambda: False)))

    def test_refresh_drops_unsafe_names_and_other_systems(self):
        rows = [dict(ats=a, slug=s, company_name="") for a, s in
                [("lever", "ok"), ("lever", "../x"), ("lever", "a/b"), ("workable", "ok")]]
        self.assertEqual([r["slug"] for r in select(rows)], ["ok"])

    def test_board_lists_load(self):
        boards = load_boards()
        self.assertGreater(len(boards["greenhouse"]), 5000)
        self.assertNotIn("jobgether", [b["slug"] for b in boards["lever"]])


if __name__ == "__main__":
    unittest.main()
