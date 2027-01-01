"""Decides whether a job title is a software engineering role."""
import re

_FIELD = (
    r"software|full[- ]?stack|front[- ]?end|back[- ]?end|web|mobile|ios|android|java|javascript|"
    r"typescript|python|golang|go|ruby|rails|php|laravel|scala|kotlin|rust|c\+\+|c#|\.net|react|angular|vue|node(?:\.?js)?|"
    r"dev(?:sec)?ops|platform|cloud|data|database|machine learning|ml|ai|llm|site reliability|qa|"
    r"test automation|automation|quality assurance|embedded|firmware|infrastructure|security|"
    r"application|applications|api|blockchain|salesforce|game(?:play)?"
)
_JOB = r"engineer|developer|architect|programmer"
_SOFTWARE = re.compile(
    rf"(?<!\w)(?:{_FIELD})(?!\w).*\b(?:{_JOB})s?\b"
    rf"|\b(?:{_JOB})s?\b.*(?<!\w)(?:{_FIELD})(?!\w)"
    r"|\b(?:sre|sdet|sde|programmer|desarrollador(?:a)?|développeu(?:r|se)|entwickler(?:in)?)\b",
    re.I,
)
_OTHER = re.compile(
    r"\b(?:sales|pre-?sales|solutions?|customer|support|data cent(?:er|re)s?|field|mechanical|"
    r"electrical|civil|structural|hvac|manufacturing|process|facilit\w+|recruit\w*|talent|"
    r"business development|account|marketing|success|real estate|land|property|physical security)\b",
    re.I,
)


def is_software(title: str) -> bool:
    return bool(_SOFTWARE.search(title)) and not _OTHER.search(title)
