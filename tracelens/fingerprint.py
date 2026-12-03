"""Stage 3 - fingerprinting (the idea behind Stanford's MOSS tool).

1. k-grams : every run of k consecutive tokens.
2. Rabin-Karp rolling hash : turns each k-gram into a number in O(1) per step.
3. Winnowing : from every window of w hashes keep only the smallest one.
   Guarantee: any shared passage of at least w + k - 1 tokens produces at
   least one shared fingerprint, so it can never be missed.
"""

import hashlib

MOD = (1 << 61) - 1        # a large prime, so collisions are extremely unlikely
BASE = 1_000_003


def token_value(key):
    """A stable number for a token (Python's hash() changes between runs)."""
    digest = hashlib.blake2b(key.encode("utf-8", "surrogatepass"), digest_size=7).digest()
    return int.from_bytes(digest, "big")


def kgram_hashes(keys, k, ignored=None):
    """Hash of every k-gram. Entry is None if the k-gram touches ignored text."""
    n = len(keys)
    if n < k:
        return []
    values = [token_value(key) for key in keys]
    top = pow(BASE, k - 1, MOD)
    current = 0
    for value in values[:k]:
        current = (current * BASE + value) % MOD
    hashes = [current]
    for i in range(k, n):
        current = ((current - values[i - k] * top) * BASE + values[i]) % MOD
        hashes.append(current)
    if ignored:
        blocked = 0                          # ignored tokens inside the window
        for i in range(n):
            blocked += i in ignored
            if i >= k:
                blocked -= (i - k) in ignored
            if i >= k - 1 and blocked:
                hashes[i - k + 1] = None
    return hashes


def winnow(hashes, w):
    """Return the set of selected fingerprints."""
    if not hashes:
        return set()
    selected = set()
    for start in range(max(1, len(hashes) - w + 1)):
        window = [h for h in hashes[start:start + w] if h is not None]
        if window:
            selected.add(min(window))
    return selected
