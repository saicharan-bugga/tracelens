"""Stage 4 - compare two prepared documents.

Two independent measurements are combined:
  * overlap  : which tokens sit inside a passage shared by both files
  * topic    : TF-IDF cosine similarity (do they use the same rare words?)
Topic alone can never raise an alarm, because a whole class writes about the
same subject.
"""

import math
from collections import Counter

MAX_REPEATS = 25     # a k-gram repeated endlessly is only followed this often


def tfidf_vectors(feature_lists):
    """One normalised TF-IDF vector (dict) per document."""
    counts = [Counter(features) for features in feature_lists]
    document_frequency = Counter()
    for count in counts:
        document_frequency.update(count.keys())
    total = len(counts)
    vectors = []
    for count in counts:
        vector = {
            term: (1 + math.log(freq)) * (math.log((1 + total) / (1 + document_frequency[term])) + 1)
            for term, freq in count.items()
        }
        length = math.sqrt(sum(v * v for v in vector.values()))
        vectors.append({t: v / length for t, v in vector.items()} if length else {})
    return vectors


def cosine(a, b):
    if len(a) > len(b):
        a, b = b, a
    return min(1.0, sum(value * b.get(term, 0.0) for term, value in a.items()))


def _positions(hashes):
    table = {}
    for index, value in enumerate(hashes):
        if value is not None:
            table.setdefault(value, []).append(index)
    return table


def find_matches(hashes_a, hashes_b, k):
    """Find shared passages.

    Returns (covered_a, covered_b, passages). covered_x is the set of token
    positions found in the other file. passages is a list of
    (start_a, start_b, length) in tokens, longest first, not overlapping.
    """
    where_b = _positions(hashes_b)
    pairs = set()
    covered_a, covered_b = set(), set()
    for i, value in enumerate(hashes_a):
        if value is None or value not in where_b:
            continue
        covered_a.update(range(i, i + k))
        for j in where_b[value][:MAX_REPEATS]:
            pairs.add((i, j))
    shared = {hashes_a[i] for i, _ in pairs}
    for j, value in enumerate(hashes_b):
        if value in shared:
            covered_b.update(range(j, j + k))

    # Join neighbouring k-gram matches into maximal runs (a diagonal).
    runs = []
    for i, j in pairs:
        if (i - 1, j - 1) in pairs:
            continue
        steps = 1
        while (i + steps, j + steps) in pairs:
            steps += 1
        runs.append((i, j, steps + k - 1))
    runs.sort(key=lambda r: (-r[2], r[0], r[1]))

    # Greedy tiling: longest runs claim their tokens first.
    used_a, used_b, passages = set(), set(), []
    for i, j, length in runs:
        start = None
        for offset in range(length + 1):
            free = offset < length and (i + offset) not in used_a and (j + offset) not in used_b
            if free and start is None:
                start = offset
            elif not free and start is not None:
                if offset - start >= k:
                    passages.append((i + start, j + start, offset - start))
                    used_a.update(range(i + start, i + offset))
                    used_b.update(range(j + start, j + offset))
                start = None
    passages.sort(key=lambda p: -p[2])
    return covered_a, covered_b, passages


def combined_score(kind, cover_a, cover_b, topic):
    containment = max(cover_a, cover_b)
    mutual = (cover_a + cover_b) / 2
    if kind == "code":
        return 0.7 * containment + 0.3 * mutual
    return 0.55 * containment + 0.25 * mutual + 0.20 * topic


def verdict(score):
    if score >= 0.70:
        return "high"
    if score >= 0.40:
        return "review"
    if score >= 0.18:
        return "low"
    return "clear"


VERDICT_LABEL = {
    "high": "High overlap",
    "review": "Needs review",
    "low": "Minor overlap",
    "clear": "No concern",
}
