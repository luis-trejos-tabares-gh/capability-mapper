"""Turns free-text job locations into ISO country codes."""
import re

import geonamescache

WORLDWIDE = "WW"

_gc = geonamescache.GeonamesCache()
COUNTRY_NAMES = {code: c["name"] for code, c in _gc.get_countries().items()}

_ALIASES = {
    "usa": "US", "u.s.": "US", "u.s": "US", "us": "US", "united states of america": "US",
    "uk": "GB", "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "uae": "AE", "south korea": "KR", "korea": "KR", "czech republic": "CZ", "czechia": "CZ",
    "turkey": "TR", "türkiye": "TR", "netherlands": "NL", "the netherlands": "NL", "holland": "NL",
    "méxico": "MX", "brasil": "BR", "deutschland": "DE", "españa": "ES", "viet nam": "VN",
    "panamá": "PA", "perú": "PE", "vietnam": "VN",
}
_BY_NAME = {name.lower(): code for code, name in COUNTRY_NAMES.items()} | _ALIASES
_BY_ISO3 = {c["iso3"]: code for code, c in _gc.get_countries().items()}

_US_STATES = {s["name"].lower() for s in _gc.get_us_states().values()} | {"bay area"}
_US_CODES = set(_gc.get_us_states())
_CA_REGIONS = {
    "ontario", "quebec", "québec", "british columbia", "alberta", "manitoba",
    "saskatchewan", "nova scotia", "new brunswick",
}
_CA_CODES = {"ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB"}

_LATAM = frozenset("AR BO BR CL CO CR CU DO EC GT HN MX NI PA PE PY SV UY VE".split())
_EU = frozenset(
    "AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split()
)
_REGIONS = {
    "latam": _LATAM, "latin america": _LATAM, "latinoamérica": _LATAM, "latinoamerica": _LATAM,
    "south america": _LATAM - set("CR CU DO GT HN MX NI PA SV".split()),
    "central america": frozenset("CR GT HN NI PA SV".split()),
    "north america": frozenset({"US", "CA", "MX"}),
    "eu": _EU, "european union": _EU, "europe": _EU | {"GB", "CH", "NO"},
    "worldwide": frozenset({WORLDWIDE}), "global": frozenset({WORLDWIDE}),
    "anywhere": frozenset({WORLDWIDE}), "anywhere in the world": frozenset({WORLDWIDE}),
}

# City name -> countries that have one, largest city first.
_CITIES: dict[str, list[str]] = {}
for _c in sorted(_gc.get_cities().values(), key=lambda c: -c["population"]):
    _CITIES.setdefault(_c["name"].lower(), []).append(_c["countrycode"])

for _name, _code in {"bangalore": "IN", "gurgaon": "IN", "nyc": "US", "sf": "US", "washington dc": "US"}.items():
    _CITIES.setdefault(_name, []).insert(0, _code)

_NOISE = re.compile(r"\b(remote|hybrid|on-?site|office|hq|headquarters|greater|metro|area|region|city of)\b", re.I)
_PLACE_SPLIT = re.compile(r"\s*(?:[;|/•\n]|\bor\b|\band\b|&)\s*")
_TOKEN_SPLIT = re.compile(r"[,()\[\]:]|\s[-–—]\s|(?<=[a-z])[-–—](?=[A-Z])")


def _place(text: str) -> set[str]:
    tokens = [t.strip(" .-–—") for t in _TOKEN_SPLIT.split(text)]
    clean = [(t, re.sub(r"\s+", " ", _NOISE.sub(" ", t)).strip().lower()) for t in tokens]
    clean = [(raw, low) for raw, low in clean if low]
    city = next((_CITIES[low] for _, low in clean if low in _CITIES and low not in _BY_NAME), [])

    for raw, low in reversed(clean):
        if low == "georgia" and "US" in city:
            return {"US"}
        if low in _BY_NAME:
            return {_BY_NAME[low]}
        if low in _REGIONS:
            return set(_REGIONS[low])
        if raw in _BY_ISO3:
            return {_BY_ISO3[raw]}
        if raw in _CA_CODES or low in _CA_REGIONS:
            return {"CA"}
        if raw in _US_CODES:
            # "Bangalore, IN" and "Berlin, DE" are countries, "Austin, TX" is a state.
            return {raw} if city and city[0] == raw else {"US"}
        if low in _US_STATES:
            return {"US"}
        if len(raw) == 2 and raw.isupper() and raw in COUNTRY_NAMES:
            return {raw}
    return {city[0]} if city else set()


def countries(text: str | None) -> set[str]:
    """Country codes named in a location, or an empty set when it can't be told."""
    found: set[str] = set()
    for part in _PLACE_SPLIT.split(text or ""):
        found |= _place(part)
    return found
