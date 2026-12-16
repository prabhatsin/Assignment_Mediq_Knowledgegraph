"""Canonical keys for graph entities, and the synonym merge.

Merging rules, in order:
  1. spelling/format: case, punctuation, British/American spelling, simple plurals,
     dosage-form prefixes on drugs ("Inj.", "Tab.")
  2. curated drug synonyms (paracetamol = acetaminophen, ...): DRUG_SYNONYMS
  3. abbreviations the guideline itself defines: a ConditionMention's `aliases`
     ("STEMI" printed as an alias of "ST Elevation Myocardial Infarction")
Never merged: names that differ in a discriminator (type, age group, severity,
acuity, stage, site, e.g. Type 1 vs Type 2 diabetes, adult vs paediatric).
Near-identical names that no rule covers are written to a review file instead of
being merged.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

SPELLING = [
    (r"(?<=[a-z])ae(?=[a-z])", "e"), (r"(?<=[a-z])oe(?=[a-z])", "e"),   # haem, oesophag
    (r"haem", "hem"), (r"anaem", "anem"), (r"oedem", "edem"), (r"oesophag", "esophag"),
    (r"paediatr", "pediatr"), (r"tumour", "tumor"), (r"leukaem", "leukem"),
    (r"diarrhoea", "diarrhea"), (r"oestrogen", "estrogen"), (r"foetal", "fetal"),
    (r"gynaecolog", "gynecolog"), (r"orthopaed", "orthoped"), (r"caesarean", "cesarean"),
    (r"sulph", "sulf"), (r"aluminium", "aluminum"), (r"fibre", "fiber"),
    (r"behaviour", "behavior"), (r"colour", "color"), (r"centre", "center"),
    (r"ischaem", "ischem"), (r"septicaem", "septicem"), (r"glycaem", "glycem"),
]
# true synonyms only (INN vs USAN / brand-neutral names); key -> canonical
DRUG_SYNONYMS = {
    "acetaminophen": "paracetamol", "epinephrine": "adrenaline",
    "norepinephrine": "noradrenaline", "albuterol": "salbutamol",
    "frusemide": "furosemide", "lignocaine": "lidocaine",
    "nitroglycerin": "glyceryl trinitrate", "gtn": "glyceryl trinitrate",
    "amoxycillin": "amoxicillin", "cefalexin": "cephalexin",
    "trimethoprim sulfamethoxazole": "cotrimoxazole", "co trimoxazole": "cotrimoxazole",
    "tmp smx": "cotrimoxazole", "isonicotinic acid hydrazide": "isoniazid", "inh": "isoniazid",
    "vitamin k": "phytomenadione", "phytonadione": "phytomenadione",
    "acetylsalicylic acid": "aspirin", "asa": "aspirin", "ors": "oral rehydration solution",
    "oral rehydration salts": "oral rehydration solution",
    "rl": "ringer lactate", "ringers lactate": "ringer lactate",
    "ringer s lactate": "ringer lactate", "ns": "normal saline",
    "0 9 normal saline": "normal saline", "0 9 sodium chloride": "normal saline",
    "mgso4": "magnesium sulfate", "magnesium sulphate": "magnesium sulfate",
}
DOSE_FORM = re.compile(r"^(inj|injection|tab|tablet|tabs|cap|capsule|syp|syrup|susp|"
                       r"suspension|iv|im|oral|po|t)\b\.?\s*", re.I)
NO_PLURAL = ("ss", "us", "is", "es", "ys", "as", "os")
# Tokens that make two names different entities even when everything else matches.
DISCRIMINATORS = {
    "type", "1", "2", "3", "4", "i", "ii", "iii", "iv", "adult", "adults", "child",
    "children", "childhood", "pediatric", "neonatal", "neonate", "newborn", "infant",
    "adolescent", "elderly", "maternal", "pregnancy", "gestational", "mild", "moderate",
    "severe", "acute", "chronic", "subacute", "primary", "secondary", "early", "advanced",
    "late", "metastatic", "localized", "recurrent", "refractory", "resistant", "stage",
    "high", "low", "grade", "pulmonary", "extrapulmonary", "upper", "lower", "left",
    "right", "unstable", "stable", "complicated", "uncomplicated", "non", "drug",
    "multidrug", "latent", "active", "congenital", "acquired", "stemi", "nstemi",
}


def base_key(name: str) -> str:
    s = unicodedata.normalize("NFKC", name).lower().replace("&", " and ")
    s = re.sub(r"\([^)]*\)", " ", s) if len(re.sub(r"\([^)]*\)", "", s).strip()) > 2 else s
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    for a, b in SPELLING:
        s = re.sub(a, b, s)
    words = [w for w in s.split() if w != "mellitus"]          # diabetes mellitus = diabetes
    if words and len(words[-1]) > 4:
        w = words[-1]
        if w.endswith(("tases", "noses", "oses")):          # metastases -> metastasis
            words[-1] = w[:-2] + "is"
        elif w.endswith("eases") or (w.endswith("s") and not w.endswith(NO_PLURAL)):
            words[-1] = w[:-1]                              # diseases, infections
    return " ".join(words)


STOPWORDS = {"of", "in", "the", "and", "with", "or", "to", "for", "on", "by", "a", "an"}


def is_abbreviation(alias: str, name: str) -> bool:
    """True if `alias` spells `name` from word prefixes, in order, using every
    non-stopword: STEMI = ST Elevation Myocardial Infarction, DCIS = ductal carcinoma
    in situ. "ARI" is not an abbreviation of "acute respiratory infection in adult"."""
    a = re.sub(r"[^a-z0-9]", "", alias.lower())
    words = base_key(name).split()
    if not a or len(a) > 10 or not words:
        return False

    def match(i: int, j: int) -> bool:              # alias[i:] from words[j:]
        if i == len(a):
            return all(w in STOPWORDS for w in words[j:])
        if j == len(words):
            return False
        w = words[j]
        if w in STOPWORDS and match(i, j + 1):
            return True
        return any(a[i:i + k] == w[:k] and match(i + k, j + 1)
                   for k in range(1, min(len(w), len(a) - i) + 1))
    return match(0, 0)


def drug_key(name: str) -> str:
    s = name.strip()
    for _ in range(2):
        s = DOSE_FORM.sub("", s)
    k = base_key(s)
    return DRUG_SYNONYMS.get(k, k)


def discriminators(key: str) -> frozenset[str]:
    return frozenset(t for t in key.split() if t in DISCRIMINATORS)


class Merger:
    """Assigns canonical keys per label and records what was merged and why."""

    def __init__(self) -> None:
        self.alias: dict[str, dict[str, str]] = defaultdict(dict)   # label -> alias -> key
        self.display: dict[tuple[str, str], str] = {}                # (label, key) -> name
        self.merges: list[tuple[str, str, str, str]] = []            # label, from, to, rule
        self.review: list[tuple[str, str, str, str]] = []            # label, a, b, reason
        self.compact: dict[str, dict[str, str]] = defaultdict(dict)   # label -> nospace -> key

    def learn_aliases(self, conditions: list[dict]) -> None:
        """Abbreviations printed on the page ("STEMI" for ST elevation MI)."""
        for c in conditions:
            k = base_key(c["name"])
            for a in c.get("aliases", []):
                ak = base_key(a)
                if not ak or ak == k:
                    continue
                # Only proven abbreviations compete (the letter-by-letter match already
                # requires every qualifier word, "adult" or "type 2", to be spelled out).
                if is_abbreviation(a, c["name"]):
                    short, long_ = ak, k
                elif is_abbreviation(c["name"], a):
                    short, long_ = k, ak                  # name "STEMI", alias the long form
                else:
                    self.review.append(("Condition", a, k, "page lists it as an alias but "
                                        "it is not an abbreviation; not merged"))
                    continue
                prev = self.alias["Condition"].get(short)
                if prev is None:
                    self.alias["Condition"][short] = long_
                elif prev and prev != long_:
                    self.review.append(("Condition", short, f"{prev} | {long_}",
                                        "abbreviation of two different conditions; not merged"))
                    self.alias["Condition"][short] = ""   # ambiguous: never merge

    def key(self, label: str, name: str) -> str:
        k = drug_key(name) if label == "Drug" else base_key(name)
        if label == "Drug" and k != base_key(name):
            self.merges.append((label, name, k, "dose-form prefix / drug synonym"))
        target = self.alias.get(label, {}).get(k)
        if target:
            self.merges.append((label, name, target, "abbreviation defined on page"))
            k = target
        # chorio amnionitis = chorioamnionitis; diabetes type 1 = type 1 diabetes
        compact = "".join(sorted(k.split())) if label == "Condition" else k.replace(" ", "")
        first = self.compact[label].setdefault(compact, k)
        if first != k and label == "Condition" and k.replace(" ", "") != first.replace(" ", ""):
            self.merges.append((label, name, first, "same words, different order"))
            k = first
        elif first != k:
            self.merges.append((label, name, first, "spacing/hyphenation variant"))
            k = first
        self.display.setdefault((label, k), name.strip())
        return k

    def near_duplicates(self, label: str, keys: set[str], threshold: float = 0.92) -> None:
        """Flag (do not merge) names that look like the same entity."""
        by_prefix = defaultdict(list)
        for k in keys:
            by_prefix[k[:4]].append(k)
        for group in by_prefix.values():
            group.sort()
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    if SequenceMatcher(None, a, b).ratio() >= threshold:
                        why = ("differs in type/age/severity: never merged"
                               if discriminators(a) != discriminators(b)
                               else "similar spelling: needs review")
                        self.review.append((label, a, b, why))
