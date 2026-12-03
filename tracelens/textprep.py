"""Stage 2 - clean the text and turn it into comparable tokens.

A Token remembers two things: the *canonical* form used for comparing, and the
position in the ORIGINAL text so that matches can be highlighted exactly.

Disguises undone here:
  * CAPITALS and punctuation changes
  * invisible (zero-width) characters inside words
  * look-alike letters from other alphabets (Cyrillic "a" instead of Latin "a")
  * word endings ("studies" / "study") and common synonym swaps
  * in program code: renamed variables, changed comments, strings and spacing
"""

import re
import unicodedata
from collections import namedtuple

Token = namedtuple("Token", "key start end")   # key = canonical form

# Characters that take no space on screen but break simple text comparison.
INVISIBLE = set("\u00ad\u180e\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\ufeff")

# Cyrillic and Greek letters that look identical to Latin letters.
HOMOGLYPHS = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0455": "s", "\u0458": "j",
    "\u04bb": "h", "\u0501": "d", "\u051b": "q", "\u051d": "w",
    "\u0410": "A", "\u0412": "B", "\u0415": "E", "\u041a": "K", "\u041c": "M",
    "\u041d": "H", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0422": "T",
    "\u0425": "X", "\u0406": "I",
    "\u03bf": "o", "\u03b1": "a", "\u03bd": "v", "\u03c1": "p", "\u0391": "A",
    "\u0392": "B", "\u0395": "E", "\u0397": "H", "\u0399": "I", "\u039a": "K",
    "\u039c": "M", "\u039d": "N", "\u039f": "O", "\u03a1": "P", "\u03a4": "T",
    "\u03a7": "X",
}

STOPWORDS = frozenset("""
a an the and or but if then than so of to in on at by for from with without into onto
is am are was were be been being have has had do does did will would shall should can
could may might must this that these those it its they them their there here he she his
her we our you your i my me as also very more most such which who whom whose what when
where how why because while about over under between through during each every some any
all both few many much other another own same just only even still too can't dont
""".split())

# Words in the same line are treated as the same word.
SYNONYM_GROUPS = """
big large huge enormous massive
small little tiny minor
important significant crucial vital essential key
help assist aid support
use utilize utilise employ
show demonstrate display reveal indicate illustrate
increase rise grow boost
decrease reduce lower diminish decline
make create produce generate build
get obtain acquire gain receive
need require demand
give provide offer supply
keep maintain preserve retain conserve
start begin commence initiate
end finish conclude terminate
fast quick rapid swift speedy
problem issue difficulty challenge
method technique approach way
result outcome consequence effect impact
people individuals persons humans
student learner pupil
teacher instructor educator
improve enhance upgrade strengthen
protect safeguard defend shield
damage harm injure hurt
waste squander
save rescue
many numerous several
modern contemporary current
nation country
city town
job occupation profession
buy purchase
choose select pick
answer reply respond response
idea concept notion
whole entire complete total
rule regulation law
money funds capital
danger risk threat hazard
easy simple effortless
hard difficult tough
amount quantity volume
change alter modify transform
whereas although though
therefore thus hence consequently
however nevertheless nonetheless
"""


def stem(word):
    """A deliberately small stemmer: removes common English endings."""
    if len(word) <= 3 or not word.isascii() or not word.isalpha():
        return word
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("sses"):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    for suffix in ("ing", "ed", "ly"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if suffix != "ly" and len(word) > 3 and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]            # running -> runn -> run
            break
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]                    # reduce / reduced / reducing -> reduc
    return word


def _build_synonym_map():
    table = {}
    for line in SYNONYM_GROUPS.strip().splitlines():
        words = line.split()
        head = stem(words[0])
        for word in words:
            table[stem(word)] = head
            table[word] = head
    return table


SYNONYMS = _build_synonym_map()


def canonical(word):
    if word in SYNONYMS:
        return SYNONYMS[word]
    root = stem(word)
    return SYNONYMS.get(root, root)


def clean(text):
    """Remove invisible characters and normalise odd forms.

    Returns (cleaned_text, index_map, invisible_count) where index_map[i] is the
    position in the original text of cleaned character i.
    """
    chars, index_map, hidden = [], [], 0
    for position, char in enumerate(text):
        if char in INVISIBLE:
            # Count only when hidden inside a Latin word (that is suspicious;
            # some Indian scripts and emoji use these characters legitimately).
            if 0 < position < len(text) - 1 and text[position - 1].isascii() \
                    and text[position - 1].isalpha():
                hidden += 1
            continue
        if char.isascii():
            chars.append(char)
            index_map.append(position)
        else:
            for piece in unicodedata.normalize("NFKC", char):
                chars.append(piece)
                index_map.append(position)
    return "".join(chars), index_map, hidden


def _is_word_char(char):
    return char.isalnum() or (not char.isascii() and unicodedata.category(char).startswith("M"))


def split_words(text):
    """Split into raw words. Returns (words, forensics).

    Each word is (lowercase_word, start, end) in original-text positions.
    """
    cleaned, index_map, hidden = clean(text)
    latin = sum(1 for c in cleaned if c.isascii() and c.isalpha())
    letters = sum(1 for c in cleaned if c.isalpha())
    mostly_latin = letters > 0 and latin / letters > 0.7

    words, disguised, examples = [], 0, []
    i, size = 0, len(cleaned)
    while i < size:
        if not _is_word_char(cleaned[i]):
            i += 1
            continue
        j = i + 1
        while j < size and (_is_word_char(cleaned[j]) or
                            (cleaned[j] in "'\u2019" and j + 1 < size and cleaned[j + 1].isalpha())):
            j += 1
        word = cleaned[i:j]
        if not word.isascii() and any(c in HOMOGLYPHS for c in word):
            mixed = any(c.isascii() and c.isalpha() for c in word)
            all_fake = mostly_latin and all(c in HOMOGLYPHS for c in word)
            if mixed or all_fake:
                fixed = "".join(HOMOGLYPHS.get(c, c) for c in word)
                disguised += 1
                if len(examples) < 5 and fixed not in examples:
                    examples.append(fixed)
                word = fixed
        word = word.replace("'", "").replace("\u2019", "").casefold()
        words.append((word, index_map[i], index_map[j - 1] + 1))
        i = j
    forensics = {"invisible_chars": hidden, "lookalike_words": disguised, "examples": examples}
    return words, forensics


def ignored_ranges(text):
    """Character ranges that should not count as copying: quotes and references."""
    ranges = []
    for match in re.finditer(r'"[^"\n]{25,600}"|\u201c[^\u201d]{25,600}\u201d', text):
        ranges.append((match.start(), match.end()))
    heading = re.search(r"(?im)^\s*(references|bibliography|works cited)\s*:?\s*$", text)
    if heading:
        ranges.append((heading.start(), len(text)))
    return ranges


def prose_tokens(text):
    """Tokens for essays: stop words removed, remaining words canonicalised."""
    words, forensics = split_words(text)
    tokens = [Token(canonical(w), s, e) for w, s, e in words if w not in STOPWORDS]
    return tokens, forensics, len(words)


# ---------------------------------------------------------------- program code

KEYWORDS = frozenset("""
False None True and as assert async await break class continue def del elif else except
finally for from global if import in is lambda nonlocal not or pass raise return try while
with yield print range len int str float list dict set input auto bool byte case catch char
const default do double enum extends final goto implements instanceof interface long new
null package private protected public short signed sizeof static struct super switch this
throw throws typedef union unsigned void volatile var let function printf scanf cout cin
include main String System out println
""".split())

_PY_LEXER = re.compile(
    r"(?P<comment>\#[^\n]*)"
    r"|(?P<string>(?:\"\"\"[\s\S]*?\"\"\")|(?:'''[\s\S]*?''')|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
    r"|(?P<name>[^\W\d]\w*)"
    r"|(?P<op>==|!=|<=|>=|\+=|-=|\*=|/=|//|\*\*|->|[^\s\w])")

_C_LEXER = re.compile(
    r"(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)"
    r"|(?P<string>\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
    r"|(?P<name>[^\W\d]\w*)"
    r"|(?P<op>==|!=|<=|>=|\+=|-=|\*=|/=|\+\+|--|&&|\|\||->|=>|[^\s\w])")


def code_tokens(text, language):
    """Tokens for code: comments dropped; every variable name becomes 'ID'."""
    lexer = _PY_LEXER if language == "python" else _C_LEXER
    tokens = []
    for match in lexer.finditer(text):
        group, value = match.lastgroup, match.group()
        if group == "comment" or value in ";":
            continue
        if group == "string":
            key = "STR"
        elif group == "number":
            key = "NUM"
        elif group == "name":
            key = value if value in KEYWORDS else "ID"
        else:
            key = value
        tokens.append(Token(key, match.start(), match.end()))
    forensics = {"invisible_chars": 0, "lookalike_words": 0, "examples": []}
    return tokens, forensics, len(tokens)
