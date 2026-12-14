"""Text preprocessing, lexical normalisation and signal extraction.

Everything in this module is deterministic and used identically at training
time and at inference time, so the models never see a different feature space
than they were fitted on.
"""

from __future__ import annotations

import re
import unicodedata

URL_RE = re.compile(r"https?://\S+|www\.\S+")
EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
PHONE_RE = re.compile(r"\b(?:\+?\d[\d\-\s]{7,})\b")
NON_WORD_RE = re.compile(r"[^a-z0-9\s\-]+")
MULTISPACE_RE = re.compile(r"\s+")

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "to", "of", "and",
    "or", "in", "on", "at", "for", "with", "from", "by", "as", "it", "this", "that", "these",
    "those", "there", "here", "we", "our", "us", "i", "my", "me", "you", "your", "they",
    "their", "he", "she", "his", "her", "has", "have", "had", "do", "does", "did", "but",
    "if", "so", "not", "no", "please", "kindly", "sir", "madam", "thank", "thanks", "kindly",
    "request", "requesting", "complaint", "complain", "report", "reporting", "regarding",
    "also", "very", "much", "many", "any", "all", "some", "would", "could", "should", "will",
    "can", "may", "need", "needed", "want", "like", "just", "now", "still", "since", "last",
    "again", "one", "two", "three", "four", "five", "days", "day", "week", "weeks", "month",
    "months", "time", "times", "area", "street", "road", "near", "front", "side", "get",
}

#: Query-expansion lexicon so paraphrases share vocabulary for retrieval.
SYNONYMS = {
    "rubbish": "garbage",
    "trash": "garbage",
    "waste": "garbage",
    "litter": "garbage",
    "debris": "garbage",
    "dump": "garbage",
    "dumping": "garbage",
    "dustbin": "bin",
    "dustbins": "bin",
    "trashcan": "bin",
    "station": "stop",
    "stand": "stop",
    "busstand": "bus stop",
    "hole": "pothole",
    "potholes": "pothole",
    "crater": "pothole",
    "asphalt": "road",
    "tarmac": "road",
    "pavement": "footpath",
    "sidewalk": "footpath",
    "sewer": "sewage",
    "sewerage": "sewage",
    "drainage": "drain",
    "nullah": "drain",
    "lamp": "streetlight",
    "lamps": "streetlight",
    "light": "streetlight",
    "lights": "streetlight",
    "wire": "electric",
    "wires": "electric",
    "cable": "electric",
    "cables": "electric",
    "power": "electric",
    "electricity": "electric",
    "water": "water",
    "tap": "water",
    "leak": "leak",
    "leakage": "leak",
    "overflow": "overflow",
    "overflowing": "overflow",
    "smell": "smell",
    "stink": "smell",
    "stench": "smell",
    "odour": "smell",
    "children": "child",
    "kids": "child",
    "schoolchildren": "child",
    "womens": "woman",
    "women": "woman",
    "ladies": "woman",
    "elderly": "elder",
    "aged": "elder",
    "injured": "injury",
    "hurt": "injury",
    "accident": "accident",
    "collapsed": "collapse",
    "cracked": "broken",
    "damaged": "broken",
    "blocked": "blocked",
    "choked": "blocked",
}

SAFETY_TERMS = {
    "accident", "injury", "injured", "electrocution", "electric", "shock", "fire", "collapse",
    "collapsed", "danger", "dangerous", "unsafe", "live", "gas", "hanging", "exposed", "spark",
    "sparking", "fall", "fell", "trapped", "emergency", "risk", "hazard", "toxic", "bitten",
    "attack", "attacking", "disease", "fever", "sick", "vomiting", "hospital", "ambulance",
}

VULNERABLE_TERMS = {
    "child", "children", "school", "student", "students", "woman", "women", "elder", "elderly",
    "pregnant", "patient", "patients", "hospital", "disabled", "infant", "baby", "kids",
}

DAMAGE_TERMS = {
    "broken", "damaged", "collapse", "collapsed", "cracked", "pothole", "overflow", "blocked",
    "leak", "leaking", "burst", "flood", "flooded", "sinkhole", "uneven", "choked", "rusted",
}

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
}

AFFECTED_RE = re.compile(
    r"(\d{1,5}|" + "|".join(NUMBER_WORDS) + r")\s*(?:\+)?\s*"
    r"(families|family|houses|households|residents|people|persons|students|children|"
    r"commuters|vendors|shops|patients|wards|blocks|flats|huts|farmers)",
    re.IGNORECASE,
)
DURATION_RE = re.compile(
    r"(\d{1,3}|" + "|".join(NUMBER_WORDS) + r")\s*(hour|hours|day|days|week|weeks|month|months|year|years)",
    re.IGNORECASE,
)
UNIT_HOURS = {"hour": 1, "day": 24, "week": 168, "month": 720, "year": 8760}


def _to_number(token: str) -> int:
    token = token.lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token, 0)


def normalise(text: str) -> str:
    """Lowercase, strip URLs/emails/phones, unicode-fold and collapse spaces."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = URL_RE.sub(" ", text)
    text = EMAIL_RE.sub(" ", text)
    text = PHONE_RE.sub(" ", text)
    text = text.lower()
    text = text.replace("&", " and ").replace("/", " ")
    text = NON_WORD_RE.sub(" ", text)
    return MULTISPACE_RE.sub(" ", text).strip()


def canonicalise(text: str) -> str:
    """Apply the synonym lexicon so paraphrases converge for similarity search."""
    tokens = normalise(text).split()
    expanded: list[str] = []
    for token in tokens:
        mapped = SYNONYMS.get(token, token)
        expanded.extend(mapped.split())
    return " ".join(expanded)


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    tokens = canonicalise(text).split()
    if keep_stopwords:
        return tokens
    return [token for token in tokens if token not in STOPWORDS and len(token) > 1]


def build_document(title: str, description: str) -> str:
    """Title is repeated so it carries weight in the feature space."""
    return f"{title} {title} {description}"


def extract_signals(text: str) -> dict:
    """Numeric/categorical signals shared by the priority model and explanations."""
    lowered = normalise(text)
    tokens = set(lowered.split())

    affected = 0
    for match in AFFECTED_RE.finditer(lowered):
        affected = max(affected, _to_number(match.group(1)))

    duration_hours = 0
    for match in DURATION_RE.finditer(lowered):
        duration_hours = max(duration_hours, _to_number(match.group(1)) * UNIT_HOURS[match.group(2).lower()])

    safety_hits = sorted(tokens & SAFETY_TERMS)
    vulnerable_hits = sorted(tokens & VULNERABLE_TERMS)
    damage_hits = sorted(tokens & DAMAGE_TERMS)
    urgency_hits = sorted(tokens & {"urgent", "urgently", "immediately", "emergency", "asap", "critical"})

    return {
        "affected_people": affected,
        "duration_hours": duration_hours,
        "safety_term_count": len(safety_hits),
        "safety_terms": safety_hits,
        "vulnerable_term_count": len(vulnerable_hits),
        "vulnerable_terms": vulnerable_hits,
        "damage_term_count": len(damage_hits),
        "damage_terms": damage_hits,
        "urgency_term_count": len(urgency_hits),
        "urgency_terms": urgency_hits,
        "word_count": len(lowered.split()),
    }


def split_sentences(text: str) -> list[str]:
    """Language-agnostic sentence splitter (works for any script)."""
    if not text:
        return []
    parts = re.split(r"(?<=[.!?।؟])\s+|\n+", text.strip())
    sentences = []
    for part in parts:
        cleaned = MULTISPACE_RE.sub(" ", part).strip()
        if len(cleaned) >= 12:
            sentences.append(cleaned)
    return sentences
