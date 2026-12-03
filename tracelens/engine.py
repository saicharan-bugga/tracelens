"""Stage 5 - run the whole analysis over a set of submissions."""

import hashlib
import math
from collections import Counter
from dataclasses import dataclass, field

from . import compare, fingerprint, textprep

SETTINGS = {
    #          k-gram  window  fewer tokens: not judged / low confidence
    "prose": {"k": 4, "w": 4, "min": 25, "confident": 55},
    "code": {"k": 8, "w": 4, "min": 30, "confident": 100},
}
COMMON_MIN_FILES = 6        # "common to the whole class" needs at least this many files


@dataclass
class Prepared:
    index: int
    doc: object
    tokens: list = field(default_factory=list)
    forensics: dict = field(default_factory=dict)
    word_count: int = 0
    ignored: set = field(default_factory=set)
    hashes: list = field(default_factory=list)
    fingerprints: set = field(default_factory=set)
    status: str = "ok"          # ok | short | tiny | empty | unreadable
    note: str = ""
    digest: str = ""
    vector: dict = field(default_factory=dict)

    @property
    def eligible(self):
        return len(self.tokens) - len(self.ignored)

    @property
    def judged(self):
        return self.status in ("ok", "short")


@dataclass
class Pair:
    a: int
    b: int
    score: float
    cover_a: float
    cover_b: float
    topic: float
    verdict: str
    passages: list = field(default_factory=list)   # (start_a, start_b, length)
    covered_a: set = field(default_factory=set)
    covered_b: set = field(default_factory=set)
    reasons: list = field(default_factory=list)
    identical: bool = False
    exact_passages: int = 0
    reworded_passages: int = 0
    key: str = ""


def _tokenise(doc):
    if doc.kind == "code":
        return textprep.code_tokens(doc.text, doc.language)
    return textprep.prose_tokens(doc.text)


def prepare(index, doc, template_hashes, options):
    item = Prepared(index=index, doc=doc)
    if not doc.readable:
        item.status, item.note = "unreadable", doc.problem
        return item
    item.tokens, item.forensics, item.word_count = _tokenise(doc)
    item.digest = hashlib.sha256(" ".join(doc.text.split()).encode("utf-8", "surrogatepass")).hexdigest()
    if item.word_count == 0:
        item.status, item.note = "empty", "file has no words"
        return item

    config = SETTINGS[doc.kind]
    keys = [t.key for t in item.tokens]

    # Ignore quotations and the reference list (they are supposed to match).
    if doc.kind == "prose" and options.get("ignore_quotes", True):
        ranges = textprep.ignored_ranges(doc.text)
        for position, token in enumerate(item.tokens):
            if any(start <= token.start < end for start, end in ranges):
                item.ignored.add(position)

    # Ignore text copied from the teacher's question paper / starter code.
    known = template_hashes.get(doc.kind)
    if known:
        for position, value in enumerate(fingerprint.kgram_hashes(keys, config["k"])):
            if value in known:
                item.ignored.update(range(position, position + config["k"]))
    return item


def _finish(item):
    """Hashes, fingerprints and status, after all ignoring has been decided."""
    config = SETTINGS[item.doc.kind]
    keys = [t.key for t in item.tokens]
    item.hashes = fingerprint.kgram_hashes(keys, config["k"], item.ignored)
    item.fingerprints = fingerprint.winnow(item.hashes, config["w"])
    if item.eligible < config["min"]:
        item.status = "tiny"
        if len(item.tokens) >= config["min"]:
            item.note = "almost everything is template, quotation or common text - not judged"
        else:
            item.note = "too short to judge fairly (%d meaningful words)" % item.eligible
    elif item.eligible < config["confident"]:
        item.status = "short"
        item.note = "short file - scores are reduced (low confidence)"


def _ignore_common(items, options):
    """Phrases found in most submissions are class vocabulary, not copying."""
    if not options.get("ignore_common", True):
        return 0
    removed = 0
    for kind, config in SETTINGS.items():
        group = [p for p in items if p.doc.kind == kind and p.tokens]
        unique = {p.digest: p for p in group}          # identical files count once
        if len(unique) < COMMON_MIN_FILES:
            continue
        keys = {d: [t.key for t in p.tokens] for d, p in unique.items()}
        frequency = Counter()
        for digest in unique:
            frequency.update(set(fingerprint.kgram_hashes(keys[digest], config["k"])))
        limit = max(5, math.ceil(0.7 * len(unique)))
        common = {h for h, count in frequency.items() if count >= limit}
        if not common:
            continue
        removed += len(common)
        for item in group:
            hashes = fingerprint.kgram_hashes([t.key for t in item.tokens], config["k"])
            for position, value in enumerate(hashes):
                if value in common:
                    item.ignored.update(range(position, position + config["k"]))
    return removed


def _span_text(item, start, length):
    return item.doc.text[item.tokens[start].start:item.tokens[start + length - 1].end]


def is_exact(a, b, passage):
    """True if a passage is word-for-word identical, False if it was reworded."""
    i, j, length = passage
    first, second = _span_text(a, i, length), _span_text(b, j, length)
    if a.doc.kind == "code":
        return "".join(first.split()) == "".join(second.split())
    words = lambda s: "".join(c if c.isalnum() else " " for c in s.casefold()).split()
    return words(first) == words(second)


def compare_pair(a, b, candidate):
    config = SETTINGS[a.doc.kind]
    pair = Pair(a.index, b.index, 0.0, 0.0, 0.0, 0.0, "clear")
    pair.key = "-".join(sorted((a.digest[:16], b.digest[:16])))
    pair.identical = a.digest == b.digest
    if candidate or pair.identical:
        covered_a, covered_b, passages = compare.find_matches(a.hashes, b.hashes, config["k"])
        pair.covered_a, pair.covered_b = covered_a - a.ignored, covered_b - b.ignored
        pair.passages = passages
        pair.cover_a = len(pair.covered_a) / a.eligible
        pair.cover_b = len(pair.covered_b) / b.eligible
    pair.topic = compare.cosine(a.vector, b.vector)
    score = compare.combined_score(a.doc.kind, pair.cover_a, pair.cover_b, pair.topic)

    if pair.identical:
        score = 1.0
        pair.cover_a = pair.cover_b = 1.0
        pair.reasons.append("The two files are identical.")
    smallest = min(a.eligible, b.eligible)
    if not pair.identical and smallest < config["confident"]:
        score *= 0.6 + 0.4 * (smallest - config["min"]) / (config["confident"] - config["min"])
        pair.reasons.append("One file is short, so the score was reduced to avoid a false alarm.")

    pair.score = max(0.0, min(1.0, score))
    pair.verdict = compare.verdict(pair.score)

    exact = [is_exact(a, b, p) for p in pair.passages]
    pair.exact_passages = sum(exact)
    pair.reworded_passages = len(exact) - pair.exact_passages
    _explain(pair, a, b)
    return pair


def _explain(pair, a, b):
    """Plain-English reasons a reviewer can read."""
    if pair.passages:
        longest = pair.passages[0][2]
        pair.reasons.append("%d shared passage(s); the longest runs for %d meaningful tokens."
                            % (len(pair.passages), longest))
    if pair.reworded_passages and not pair.identical:
        what = ("renamed variables, comments or values changed" if a.doc.kind == "code"
                else "synonyms, word endings or filler words changed")
        pair.reasons.append("%d passage(s) match only after undoing edits (%s)."
                            % (pair.reworded_passages, what))
    high, low = max(pair.cover_a, pair.cover_b), min(pair.cover_a, pair.cover_b)
    if high >= 0.6 and low <= 0.35:
        inner, outer = (a, b) if pair.cover_a > pair.cover_b else (b, a)
        pair.reasons.append("Most of '%s' appears inside the longer '%s'." % (inner.doc.name, outer.doc.name))
    if a.doc.kind == "prose" and pair.topic >= 0.5 and high < 0.2:
        pair.reasons.append("Similar vocabulary but very little shared wording - probably just the same topic.")
    for item in (a, b):
        signs = item.forensics
        if signs.get("invisible_chars") or signs.get("lookalike_words"):
            pair.reasons.append("Warning: '%s' contains hidden or look-alike characters." % item.doc.name)
    if not pair.reasons:
        pair.reasons.append("No shared passages found.")


def find_clusters(pairs, threshold):
    """Union-find: groups of files linked to each other above the threshold."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for pair in pairs:
        if pair.score >= threshold:
            parent[find(pair.a)] = find(pair.b)
    groups = {}
    for node in list(parent):
        groups.setdefault(find(node), []).append(node)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g))


def sources_of(analysis, index):
    """Which other files explain which parts of this file (patchwork copying).

    Each token is credited to at most one source: the strongest pair wins.
    Returns (list of (other_index, token_set), originality 0..1).
    """
    item = analysis.items[index]
    claimed, found = set(), []
    related = [p for p in analysis.pairs if index in (p.a, p.b) and p.passages]
    related.sort(key=lambda p: -(len(p.covered_a) if p.a == index else len(p.covered_b)))
    for pair in related:
        covered = pair.covered_a if pair.a == index else pair.covered_b
        fresh = covered - claimed
        if len(fresh) >= SETTINGS[item.doc.kind]["k"]:
            found.append((pair.b if pair.a == index else pair.a, fresh))
            claimed |= fresh
    originality = 1 - len(claimed) / item.eligible if item.eligible else None
    return found, originality


@dataclass
class Analysis:
    items: list
    pairs: list
    warnings: list
    common_removed: int = 0
    options: dict = field(default_factory=dict)

    def pair(self, a, b):
        for pair in self.pairs:
            if {pair.a, pair.b} == {a, b}:
                return pair
        return None


def analyse(documents, templates=(), options=None, warnings=()):
    options = dict(options or {})
    template_hashes = {}
    for template in templates:
        if not template.readable:
            continue
        tokens = _tokenise(template)[0]
        hashes = fingerprint.kgram_hashes([t.key for t in tokens], SETTINGS[template.kind]["k"])
        template_hashes.setdefault(template.kind, set()).update(hashes)

    items = [prepare(i, d, template_hashes, options) for i, d in enumerate(documents)]
    common_removed = _ignore_common(items, options)
    for item in items:
        if item.status == "ok" and item.tokens:
            _finish(item)

    pairs = []
    for kind in SETTINGS:
        # Essays are compared with essays; code only with code of the same family.
        languages = ("text",) if kind == "prose" else ("python", "c-like")
        for language in languages:
            group = [p for p in items if p.doc.kind == kind and p.doc.language == language and p.judged]
            if kind == "prose":
                features = []
                for item in group:
                    keys = [t.key for n, t in enumerate(item.tokens) if n not in item.ignored]
                    features.append(keys + [x + " " + y for x, y in zip(keys, keys[1:])])
                for item, vector in zip(group, compare.tfidf_vectors(features)):
                    item.vector = vector

            # Inverted index: only pairs sharing a fingerprint need alignment.
            index = {}
            for item in group:
                for value in item.fingerprints:
                    index.setdefault(value, []).append(item.index)
            candidates = set()
            for owners in index.values():
                for n, first in enumerate(owners):
                    for second in owners[n + 1:]:
                        candidates.add((first, second))

            for n, a in enumerate(group):
                for b in group[n + 1:]:
                    pairs.append(compare_pair(a, b, (a.index, b.index) in candidates))
    pairs.sort(key=lambda p: (-p.score, p.a, p.b))

    warnings = list(warnings)
    # Identical tiny files are mentioned, but never raised as an alarm.
    tiny = {}
    for item in items:
        if item.status == "tiny":
            tiny.setdefault(item.digest, []).append(item.doc.name)
    for names in tiny.values():
        if len(names) > 1:
            warnings.append("Note: these very short files are identical (not scored): %s" % ", ".join(names))
    if sum(p.judged for p in items) < 2:
        warnings.append("Fewer than two files have enough text, so there is nothing to compare.")
    return Analysis(items, pairs, warnings, common_removed, options)
