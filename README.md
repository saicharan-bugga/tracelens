# TraceLens: Assignment Similarity Detector

Reads every submission in a folder, compares every pair, ranks them from most to
least similar and highlights the shared passages, so a teacher can read the
evidence and decide what it means.

## Run it

Needs Python 3.9 or newer (tested on 3.14). **No installation of packages is required.**

    python app.py

or double-click `run.bat`. The browser opens at `http://127.0.0.1:8000`
(if that port is busy, the next free one is used and printed in the window).
Click **Sample essays** for a ready-made demo.

Terminal version:

    python app.py --folder samples/essays --template samples/template
    python app.py --folder samples/code --csv result.csv --html report.html

Tests:

    python -m unittest

## Inputs and outputs

| Input | Output |
|---|---|
| A folder path, a picked folder, or picked files | Ranked list of every comparable pair |
| `.txt` `.md` `.docx`, `.pdf` (only if `pypdf` is installed) | Similarity %, "A found in B %", "B found in A %", verdict |
| Code: `.py` `.java` `.c` `.cpp` `.cs` `.js` `.ts` `.go` `.kt` `.php` | Side-by-side highlighted passages with reasons |
| Optional question paper or starter code | Copy network, heat map, per-file originality |
| Flag threshold and two ignore switches | CSV file, printable HTML report, saved reviewer decisions |

## What makes it different

- **Sees through disguises:** capitals, punctuation, synonym swaps, shuffled order,
  inserted filler, invisible characters, look-alike foreign letters, renamed variables.
- **Reports the tricks themselves** as tampering signs.
- **Avoids false alarms:** ignores the question paper, quotations, reference lists and
  class-wide phrases; does not judge empty or tiny files; lowers scores for short ones.
- **Patchwork detection:** shows when one file is stitched together from several others.
- **Copy groups:** finds rings of students, drawn as a network.
- **Cheat Lab:** disguise a text live and watch whether it is still caught.
- **Human in charge:** every score comes with reasons, and the reviewer records a decision.

## Edge cases handled

| Situation | What happens |
|---|---|
| Empty file | Listed as "Empty", not compared |
| Very short file | "Too short", not judged; identical tiny files are only mentioned |
| Short file | Compared, score reduced, marked "short" |
| Damaged, binary, unsupported or oversized file | Listed as "Unreadable" with the reason |
| Unusual encodings (UTF-16, Windows-1252) | Decoded |
| Missing, empty or wrong folder path | Clear message |
| Fewer than two usable files | Warning instead of results |
| Mixed essays and code | Each compared only with its own kind |

## Structure

    app.py               start the web app or the terminal version
    tracelens/
      loader.py          1. read files safely
      textprep.py        2. clean and tokenise (essays and code)
      fingerprint.py     3. Rabin-Karp hashing and winnowing
      compare.py         4. TF-IDF cosine, passage matching, scoring
      engine.py          5. whole-folder analysis, clusters, patchwork
      views.py           results prepared for display
      report.py          CSV and HTML export
      lab.py             Cheat Lab
      server.py          local web server
    web/                 interface (HTML, CSS, JavaScript, offline fonts and their licences)
    samples/             demo essays, programs and a question paper
    tests/               automated tests
    docs/VIVA_GUIDE.md   explanation, demo script and questions with answers

## Limits

It compares only the files you give it (not the internet). It will not catch a full
rewrite in new words, translation, or copied ideas. Synonym handling uses a small
built-in list, and the word-ending rules are for English. Very short programs that
solve a textbook task in the same way can look alike. A high score is a reason to
read both files, not proof of copying.

Everything runs on your own computer. Submissions are never uploaded anywhere.
