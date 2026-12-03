"""Cheat Lab: disguise a text on purpose and see whether it is still caught."""

import random
import re

from . import engine, textprep, views
from .loader import Document

REVERSE_LOOKALIKE = {"a": "\u0430", "e": "\u0435", "o": "\u043e", "c": "\u0441", "p": "\u0440"}

SWAPS = {}
for _line in textprep.SYNONYM_GROUPS.strip().splitlines():
    _words = _line.split()
    for _n, _word in enumerate(_words):
        SWAPS[_word] = _words[(_n + 1) % len(_words)]

FILLERS = [
    "My cousin enjoys painting watercolour pictures on Sunday afternoons.",
    "The library near our hostel closes surprisingly early during winter.",
    "Yesterday the cricket match was delayed because of unexpected drizzle.",
    "A good breakfast usually includes fruit, curd and a warm drink.",
]


def _sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def shout(text, rng):
    return re.sub(r"[,;:]", "", text).upper()


def synonyms(text, rng):
    def swap(match):
        word = match.group()
        new = SWAPS.get(word.lower())
        if not new:
            return word
        return new.capitalize() if word[0].isupper() else new
    return re.sub(r"[A-Za-z]+", swap, text)


def shuffle(text, rng):
    parts = _sentences(text)
    if len(parts) > 1:
        original = list(parts)
        while parts == original:
            rng.shuffle(parts)
    return " ".join(parts)


def filler(text, rng):
    out = []
    for n, sentence in enumerate(_sentences(text)):
        out.append(sentence)
        if n % 2 == 1:
            out.append(FILLERS[(n // 2) % len(FILLERS)])
    return " ".join(out)


def lookalike(text, rng):
    return "".join(REVERSE_LOOKALIKE[c] if c in REVERSE_LOOKALIKE and rng.random() < 0.3 else c
                   for c in text)


def invisible(text, rng):
    return re.sub(r"[A-Za-z]{5,}", lambda m: m.group()[:2] + "\u200b" + m.group()[2:], text)


def trim(text, rng):
    parts = _sentences(text)
    return " ".join(parts[: (len(parts) + 1) // 2])


ATTACKS = {
    "shout": ("CAPITALS and no commas", shout),
    "synonyms": ("Swap words for synonyms", synonyms),
    "shuffle": ("Shuffle the sentence order", shuffle),
    "filler": ("Insert unrelated sentences", filler),
    "lookalike": ("Look-alike foreign letters", lookalike),
    "invisible": ("Hidden zero-width characters", invisible),
    "trim": ("Copy only the first half", trim),
}
ORDER = ["trim", "synonyms", "shuffle", "filler", "shout", "lookalike", "invisible"]


def naive_score(original, copy):
    """What a simple 'identical sentence' checker would report."""
    first = _sentences(original)
    second = set(_sentences(copy))
    return sum(s in second for s in first) / len(first) if first else 0.0


def run(text, chosen, seed=7):
    if len(textprep.prose_tokens(text)[0]) < engine.SETTINGS["prose"]["min"]:
        raise ValueError("Please enter at least a few full sentences (about 50 words).")
    rng = random.Random(seed)
    disguised = text
    for name in ORDER:
        if name in chosen:
            disguised = ATTACKS[name][1](disguised, rng)
    analysis = engine.analyse([Document("original", text), Document("disguised copy", disguised)])
    if not analysis.pairs:
        raise ValueError("The disguised copy became too short to judge. Please use a longer text.")
    pair = analysis.pairs[0]
    return {
        "disguised": disguised,
        "naive": views.percent(naive_score(text, disguised)),
        "pair": views.pair_view(analysis, pair, {}),
        "forensics": analysis.items[1].forensics,
    }
