# TraceLens: Assignment Similarity Detector

> Your friendly neighbourhood similarity detector: it shows the evidence, a human decides.

Teachers handling large classes find it hard to notice when two submissions are
unusually alike. TraceLens reads every submission in a folder, compares every pair,
ranks them from most to least similar and highlights the shared passages, so a
reviewer can quickly see what is shared and decide what it means.

**Live demo:** https://spidertrace.vercel.app (click **Sample essays**)

![Ranked list of similar pairs](docs/images/ranked-pairs.png)

## Contents

- [Quick start](#quick-start)
- [Online version](#online-version)
- [Features](#features)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [Inputs and outputs](#inputs-and-outputs)
- [Edge cases handled](#edge-cases-handled)
- [Sample data](#sample-data)
- [Tests](#tests)
- [Project structure](#project-structure)
- [Privacy and security](#privacy-and-security)
- [Limits](#limits)

## Quick start

You need Python 3.9 or newer (tested on 3.14). **No packages need to be installed**,
and the app works without an internet connection.

    git clone https://github.com/saicharan-bugga/tracelens.git
    cd tracelens
    python app.py

On Windows you can also double-click `run.bat`. The browser opens at
`http://127.0.0.1:8000`. If that port is busy, the next free one is used and printed
in the terminal. Click **Sample essays** for a ready-made demo.

### Terminal mode

    python app.py --folder samples/essays --template samples/template
    python app.py --folder samples/code --csv result.csv --html report.html

| Option | Meaning |
|---|---|
| `--folder PATH` | Check this folder in the terminal |
| `--template PATH` | Folder holding the question paper or starter code |
| `--csv FILE` | Save the ranking as CSV |
| `--html FILE` | Save a printable report |
| `--top N` | Number of pairs to print (default 15) |
| `--port N` | Port for the web app (default 8000) |
| `--no-browser` | Start the web app without opening a browser |

## Online version

https://spidertrace.vercel.app runs the same Python code inside the visitor's browser
using [Pyodide](https://pyodide.org), so there is no backend server and submissions are
never uploaded. It needs an internet connection to load, and it has no folder path box:
use **Pick a folder** or **Pick files** instead.

To build and publish it (the second command needs a Vercel account):

    python deploy/build.py
    npx vercel deploy --prod --cwd dist

## Features

| Feature | What it does |
|---|---|
| **Ranked pairs** | Every comparable pair, most similar first, with a verdict |
| **Side-by-side evidence** | Orange marks word-for-word copying, teal marks copying that was edited |
| **Sees through disguises** | Capitals, punctuation, synonym swaps, shuffled order, filler sentences, renamed variables |
| **Tampering signs** | Reports invisible characters and look-alike foreign letters |
| **Fewer false alarms** | Ignores the question paper, quotations, reference lists and class-wide phrases |
| **Copy groups** | Finds rings of students and draws them as a network with a heat map |
| **Patchwork detection** | Flags a file stitched together from several others |
| **Cheat Lab** | Disguise a text live and see whether it is still caught |
| **Reviewer decisions** | Record "confirmed", "dismissed" or "discuss" with a note |
| **Exports** | CSV ranking and printable HTML report |
| **Spider-hero theme** | Comic-style interface with a short opening animation (click or press a key to skip) |

## Screenshots

### The web of copying

![Copy network and heat map](docs/images/class-map.png)

### Cheat Lab

Here the text was disguised with synonyms, shuffled sentences and look-alike
letters. A simple identical-sentence check finds 0%, while TraceLens reports 98.9%.

![Cheat Lab result](docs/images/cheat-lab.png)

## How it works

1. **Read** every file safely. A bad file is reported and never stops the run.
2. **Clean** the text: lower case, remove invisible characters, restore look-alike
   letters, drop very common words, cut word endings and merge common synonyms.
   In program code, comments are dropped and every variable name becomes `ID`.
3. **Ignore** text that is allowed to match: the question paper, quotations,
   references and phrases most of the class uses.
4. **Fingerprint**: cut the tokens into k-grams, hash them with a Rabin-Karp rolling
   hash and keep a selection by *winnowing*. Only files sharing a fingerprint are aligned.
5. **Align** matching k-grams into the longest shared passages.
6. **Score** each pair and explain the reasons in plain English.

| | Essays | Program code |
|---|---|---|
| k-gram length / window | 4 / 4 | 8 / 4 |
| Shared run guaranteed to be noticed | 7 meaningful words | 11 tokens |
| Not judged below | 25 meaningful words | 30 tokens |
| Score reduced below | 55 meaningful words | 100 tokens |
| Score | 55% containment + 25% average coverage + 20% TF-IDF cosine | 70% containment + 30% average coverage |

*Containment* is the larger of "how much of A is in B" and "how much of B is in A".
Identical files that are long enough to judge score 100%.

| Similarity | Verdict |
|---|---|
| 70% and above | High overlap |
| 40% to below 70% | Needs review |
| 18% to below 40% | Minor overlap |
| Below 18% | No concern |

## Inputs and outputs

**Inputs**

- A folder path, a picked folder, or picked files (up to 300 files, 5 MB each)
- Text and documents: `.txt` `.md` `.docx`, and `.pdf` if the optional `pypdf` package is installed
- Code: `.py` `.java` `.c` `.h` `.cpp` `.cc` `.cs` `.js` `.ts` `.go` `.kt` `.php`
- Optional question paper or starter code, a flag threshold and two "ignore" switches

**Outputs**

- Similarity percentage, "A found in B", "B found in A" and a verdict for each pair
- Highlighted matching passages with reasons
- Copy network, heat map and per-file originality
- CSV file, HTML report and saved reviewer decisions

## Edge cases handled

| Situation | What happens |
|---|---|
| Empty file | Listed as "Empty", not compared |
| Very short file | "Too short", not judged; identical tiny files are only mentioned |
| Short file | Compared, score reduced, marked "short" |
| Damaged, binary, unsupported or oversized file | Listed as "Unreadable" with the reason |
| UTF-16 or Windows-1252 text | Decoded |
| Missing, empty or wrong folder path | Clear message |
| Fewer than two usable files | Warning instead of results |
| Essays and code mixed together | Each compared only with its own kind |

## Sample data

`samples/essays` contains ten fictional submissions on water conservation:

| Files | What they show | Result with the question paper ignored |
|---|---|---|
| 01 and 02 | Plain copy and paste | High overlap (84.0%) |
| 02 and 03 | Synonyms, reordering and hidden characters | High overlap (84.7%) |
| 05 and 06 | File 06 is stitched from two students | Needs review (68.2%) |
| 08, 09, 10 | Too short, empty and damaged | Reported, not scored |

`samples/code` contains a program, a copy with renamed variables (flagged) and an
independent solution to the same task (not flagged).

## Tests

    python -m unittest

26 automated tests cover identical and unrelated files, each disguise, empty and
damaged files, templates and quotations, the rolling hash, the winnowing guarantee,
exports and the web server.

## Project structure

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
      browser.py         same request handling for the online version
    web/                 interface (HTML, CSS, JavaScript, offline fonts and licences)
    samples/             demo essays, programs and a question paper
    tests/               automated tests
    deploy/              builds the online version
    docs/                guide and screenshots

**Built with:** the Python standard library, plain HTML, CSS and JavaScript, and SVG.
The Bangers and Barlow fonts are used under the SIL Open Font License
(see `web/licences`).

A longer explanation of the algorithms is in [docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md).

## Privacy and security

- Analysis runs on your own computer (or inside your browser online). Submissions are never uploaded.
- The local server accepts connections only from the same computer.
- File contents are shown as plain text, never executed as HTML.
- Only reviewer decisions are saved, in a local `decisions.json` file.

## Limits

- It compares only the files you give it, not the internet.
- A complete rewrite in new words, a translation or copied ideas will not be caught.
- The synonym list is small and the word-ending rules are for English.
- Very short programs that solve a textbook task in the same way can look alike.
- It cannot tell who copied from whom.

A high score is a reason to read both files, not proof of copying.
