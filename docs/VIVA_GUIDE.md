# TraceLens Viva Guide

Read sections 1 to 4 twice. Practise section 5 on your laptop. Skim section 6
until you can answer each question in your own words.

---

## 1. Thirty-second introduction

> "My project is TraceLens, an Assignment Similarity Detector. It reads all
> submissions in a folder, compares every pair, ranks them and highlights the
> matching passages. It still catches copies that were disguised with synonyms,
> reordering, hidden characters or renamed variables, and it is careful about
> false alarms. It does not accuse anyone. It shows evidence and the teacher
> decides."

## 2. The problem and what was required

| Requirement | Where it is done |
|---|---|
| Read submissions from a folder | `loader.py` → `load_folder` |
| Compare and rank pairs | `engine.py` → `analyse` |
| Highlight matching passages | `compare.py` → `find_matches`, `views.py` → `pair_view` |
| Handle empty or very short files | `engine.py` → `_finish`, `compare_pair` |

## 3. How it works, in simple words

### Step 1: Read
Each file becomes a `Document`. If reading fails, we store the reason inside the
document instead of crashing. A `.docx` file is really a zip file, so we open it
with `zipfile` and take the text from `word/document.xml`.

### Step 2: Clean and tokenise
Sentence: `"The students are SAVING huge amounts of water!"`

| Action | Result |
|---|---|
| split into words, lower case | the students are saving huge amounts of water |
| remove stop words (the, are, of) | students saving huge amounts water |
| stem (cut endings) | student sav huge amount water |
| merge synonyms (huge → big) | student sav* big amount water |

\* The root may not be a real word, and a synonym group is replaced by its first
word's root. That is fine because both files go through the same steps.

Also removed: invisible characters. Converted: look-alike letters (the Cyrillic
"а" looks exactly like the English "a" but is a different character).

Every token remembers its **start and end position in the original text**. That is
how highlighting stays exact even after all this cleaning.

**For code:** comments are dropped, every variable or function name becomes `ID`,
every number `NUM`, every string `STR`. So `total = total + 5` and
`s = s + 100` both become `ID = ID + NUM`.

### Step 3: Ignore what is allowed to match
- text from the question paper or starter code
- quotations (25 or more characters inside quotes) and everything after a "References" heading
- phrases found in most files (only when there are at least 6 different files;
  limit = the larger of 5 and 70% of the files)

### Step 4: k-grams, rolling hash, winnowing
A **k-gram** is k tokens in a row. We use k = 4 for essays and k = 8 for code.

    tokens : water cover most earth tiny
    4-grams: [water cover most earth] [cover most earth tiny]

Each k-gram is turned into a number (**hash**). The **Rabin-Karp rolling hash**
gets the next number from the previous one without re-reading all k tokens:

    new = (old - leaving_token * BASE^(k-1)) * BASE + entering_token   (mod a big prime)

**Winnowing:** slide a window of w = 4 hashes and keep only the smallest.

    hashes : 77 42 17 98 50 17 8 88
    windows: [77 42 17 98] -> 17
             [42 17 98 50] -> 17
             [17 98 50 17] -> 17
             [98 50 17 8 ] -> 8
             [50 17 8  88] -> 8
    fingerprints kept: {17, 8}

**Guarantee:** if two files share at least w + k - 1 tokens in a row (7 for
essays, 11 for code), they are certain to share a fingerprint.

We keep an **inverted index** (fingerprint → files that contain it). Only pairs
that share a fingerprint go to the slower matching step.

### Step 5: Find the shared passages
1. For a candidate pair, find all positions where the k-gram hashes are equal.
2. Matches that follow each other, (i, j), (i+1, j+1), ..., are joined into one long run.
3. **Greedy tiling:** take the longest run first; its words cannot be used again.
4. **Coverage of A** = tokens of A that appear in B ÷ tokens of A that count.

### Step 6: TF-IDF and cosine similarity
- **TF** (term frequency): how often a word appears in this file.
- **IDF** (inverse document frequency): rare words across the class matter more.
- weight = (1 + ln tf) × (ln((1 + N) / (1 + df)) + 1)
- Each file becomes a vector. **Cosine similarity** is the angle between two vectors:
  1 means the same word mix, 0 means nothing in common.
- We use single words and word pairs. This is used for essays only.

### Step 7: Final score

    containment = larger of the two coverages
    average     = mean of the two coverages

    essay score = 0.55 × containment + 0.25 × average + 0.20 × cosine
    code score  = 0.70 × containment + 0.30 × average

Why containment has the biggest weight: if a short answer is fully copied into a
long one, the average looks small but containment is 100%.

| Score | Verdict |
|---|---|
| 70% and above | High overlap |
| 40 to 69% | Needs review |
| 18 to 39% | Minor overlap |
| below 18% | No concern |

Identical files are 100%.

### Step 8: Fairness for short files
| Meaningful tokens | Essay | Code |
|---|---|---|
| not judged | under 25 | under 30 |
| score reduced | 25 to 54 | 30 to 99 |
| full score | 55 or more | 100 or more |

Reduction for an essay: `score × (0.6 + 0.4 × (n − 25) / 30)`, where n is the size
of the smaller file.

### Extra features
- **Copy groups:** union-find joins files linked by scores above the threshold.
- **Patchwork:** each token of a file is credited to at most one other file; if two
  or more files each explain 10% or more, it is flagged.
- **Originality:** share of a file's meaningful text found in no other file.
- **Word for word vs edited:** after matching, we compare the original words of the
  two passages. Equal → orange; different → teal.

## 4. Technology

- **Python standard library only** (no packages to install, so the demo cannot fail on installation).
- `http.server` for a small local web server.
- Plain HTML, CSS and JavaScript for the interface; SVG for the network.
- `unittest` for automated tests.

Flow: browser → JSON request → `server.py` → `loader` → `engine` → `views` → JSON → browser.

## 5. Demo script (about 5 minutes)

Before you start: double-click `run.bat`. Keep that window open.

1. **Sample essays.** "Ten files. Seven can be judged; one is too short, one is empty, one is damaged. Nothing crashed."
2. **Ranked pairs.** Open `02_bhavya` and `03_charan`. "Charan swapped synonyms, moved paragraphs and used foreign look-alike letters. It is still found." Click a highlight to jump to its partner.
3. Point at the grey underlined question text. "Everyone copies the question, so it is ignored."
4. **Class map.** "There is a ring of three, and a second group of two."
5. **Files.** Show tampering signs on Charan and the patchwork flag on Farhan. Open Farhan to see two colours for two sources.
6. **Cheat Lab.** Tick several disguises and run. "A simple sentence comparison finds almost nothing; mine still finds the copy." If a judge suggests a disguise, try it. You can also edit the text.
7. **Sample programs.** "Bharat renamed every variable and changed the comments and grades. Chitra solved the same task independently and is not flagged."
8. Save a reviewer decision and download the report.
9. End with the limits. Judges respect honesty.

If something goes wrong: use the terminal version
`python app.py --folder samples/essays --template samples/template`.

## 6. Questions and answers

**1. What is the difference between similarity and plagiarism?**
Similarity is a measurement. Plagiarism is a judgement about intent and
permission. My tool only measures and shows evidence.

**2. Why not compare files line by line?**
One changed word, moved paragraph or different line break would hide the copy.

**3. Why not use only cosine similarity?**
It ignores word order, and honest students writing on one topic use the same
words. It cannot show which passage was copied either.

**4. Why not use only fingerprints?**
They give shared passages but no sense of overall vocabulary. Combining both
gives a better ranking, while the small cosine weight (20%) cannot raise an alarm alone.

**5. What is a k-gram? Why k = 4?**
k tokens in a row. A small k matches common phrases by chance; a large k misses
edited copies. Four meaningful words (stop words already removed) worked well on
the samples. Code uses 8 because code tokens repeat much more.

**6. What happens if k is 1?**
Almost every pair would match, because single words are shared everywhere.

**7. What is hashing and why use it?**
It turns a k-gram into a number, so comparing and looking up are fast.

**8. What about hash collisions?**
The modulus is the prime 2^61 − 1, so an accidental collision is extremely unlikely.

**9. Why not Python's built-in `hash()`?**
For strings it changes every time the program restarts. I use `blake2b` for a
stable value per token.

**10. Explain winnowing.**
Keep the smallest hash of each window of w hashes. It stores far fewer
fingerprints but still guarantees that long enough matches are noticed.
It is the method behind Stanford's MOSS.

**11. What is the time complexity?**
Preparing is linear in the total text. There are n(n−1)/2 pairs, so O(n²) pairs
for the cosine score. The slower passage alignment runs only for pairs that share
a fingerprint. For a pair it is roughly linear in file length, plus sorting the runs;
very repetitive text is capped at 25 repeats per k-gram.

**12. How many pairs for 60 students?**
60 × 59 / 2 = 1770.

**13. How would you scale to thousands of files?**
Compare only candidates from the inverted index or use MinHash with
locality-sensitive hashing, drop very common fingerprints, run in parallel and
store fingerprints in a database.

**14. How do you handle synonyms?**
A built-in list of synonym groups; every word in a group is replaced by the same
root. It is limited. A better version would use WordNet or sentence embeddings.

**15. What is stemming? What are its problems?**
Cutting endings so "reducing" and "reduced" match. My stemmer is simple, so some
roots are not real words and some pairs are missed. It is designed for English.

**16. What are stop words?**
Very common words such as "the" and "of". Removing them stops them dominating
matches and makes inserting filler words less effective.

**17. What is a homoglyph attack?**
Replacing a letter with an identical-looking one from another alphabet so that
text comparison fails. I map them back, but only in mixed or mostly English text,
so real Russian or Greek writing is not flagged.

**18. How do you detect renamed variables?**
All names become `ID` before comparing, so only the structure remains.

**19. Could two honest students get a high code score?**
Yes, for very small textbook tasks with one natural solution. That is why starter
code can be ignored and a human reviews the result.

**20. How do you avoid false alarms?**
Ignore template, quotations, references and class-wide phrases; refuse to judge
tiny files; reduce scores for short ones; keep topic similarity's weight small.

**21. Why is an empty file not 100% similar to another empty file?**
There is no evidence of copying. It is only listed as empty.

**22. Can you tell who copied from whom?**
No. Text alone cannot show direction. "80% of A is found in B" shows
containment, not authorship. Timestamps or an interview would be needed. This is
also why the original author shows low "originality": the copies match them too.

**23. Is score(A, B) different from score(B, A)?**
No. Each pair has one score using the larger coverage and the average. The two
coverage values are shown separately.

**24. How did you choose the weights and thresholds?**
By reasoning and testing on sample and disguised texts. They are not learned from
a large labelled dataset; with such data I would tune them using precision and recall.

**25. What are precision and recall here?**
Precision: of the flagged pairs, how many are real copies. Recall: of the real
copies, how many are flagged. Raising the threshold usually raises precision and
lowers recall, which is why there is a slider.

**26. What does your tool fail on?**
Complete rewriting, translation, copied ideas, text inside images, and sources
that are not in the folder.

**27. What if a file cannot be opened?**
The error is caught, the file is listed as unreadable with the reason, and the
rest of the analysis continues.

**28. Is it secure?**
The server listens only on this computer and checks the Host header. File text is
inserted into the page as text, never as HTML. Reports escape HTML, CSV cells that
look like formulas are neutralised, and file size limits are applied.

**29. Where is data stored?**
Results stay in memory. Only reviewer decisions are saved, in `decisions.json`,
keyed by the content of the two files, so they survive a restart.

**30. Why no database or framework?**
The data is small, and using only the standard library makes it run anywhere.

**31. How did you test it?**
26 automated tests: identical and unrelated files, each disguise, empty and
damaged files, templates and quotations, the rolling hash, the winnowing
guarantee, exports and the web server.

**32. What would you add next?**
Better synonym understanding using embeddings, support for more languages,
comparison with previous years, and OCR for scanned work.

## 7. If asked to change something live

| Request | Change |
|---|---|
| Stricter or looser flags | Move the slider, or edit `verdict` in `compare.py` |
| Change k or the window | `SETTINGS` at the top of `engine.py` |
| Add a synonym | Add words to `SYNONYM_GROUPS` in `textprep.py` |
| Support a new code type | Add its extension to `CODE_EXT` in `loader.py` (C-style syntax) |
| Change score weights | `combined_score` in `compare.py` |

Restart `app.py` after editing, then run `python -m unittest`.

## 8. Glossary

- **Token:** one unit compared (a word, or a symbol in code).
- **Fingerprint:** a selected hash that represents part of a file.
- **Inverted index:** a map from an item to the files containing it.
- **Coverage:** the fraction of a file found in the other file.
- **Union-find:** a structure that merges items into groups.
- **False positive:** an honest pair flagged by mistake.
