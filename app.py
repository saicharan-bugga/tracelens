"""TraceLens - Assignment Similarity Detector.

    python app.py                      start the web app
    python app.py --folder PATH        check a folder in the terminal
    python app.py --folder PATH --template PATH --csv out.csv --html out.html
"""

import argparse
import sys
import webbrowser

from tracelens import compare, engine, loader, report, server


def command_line(args):
    documents, warnings = loader.load_folder(args.folder)
    templates = loader.load_folder(args.template)[0] if args.template else []
    analysis = engine.analyse(documents, templates, warnings=warnings)

    print("\nFiles read: %d" % len(analysis.items))
    for item in analysis.items:
        if item.note:
            print("  ! %-32s %s" % (item.doc.name, item.note))
    for warning in analysis.warnings:
        print("  ! %s" % warning)
    print("\n%-4s %-7s %-14s %s" % ("#", "Score", "Verdict", "Pair"))
    for rank, pair in enumerate(analysis.pairs[: args.top], start=1):
        print("%-4d %5.1f%%  %-14s %s  <->  %s" % (
            rank, 100 * pair.score, compare.VERDICT_LABEL[pair.verdict],
            analysis.items[pair.a].doc.name, analysis.items[pair.b].doc.name))
    if analysis.pairs and analysis.pairs[0].passages:
        top = analysis.pairs[0]
        a = analysis.items[top.a]
        i, _, length = top.passages[0]
        print("\nLongest shared passage in the top pair:\n  \"%s\""
              % a.doc.text[a.tokens[i].start:a.tokens[i + length - 1].end][:300])
    if args.csv:
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as handle:
            handle.write(report.to_csv(analysis, {}))
        print("CSV saved to", args.csv)
    if args.html:
        with open(args.html, "w", encoding="utf-8") as handle:
            handle.write(report.to_html(analysis, {}))
        print("Report saved to", args.html)


def main():
    parser = argparse.ArgumentParser(description="Assignment Similarity Detector")
    parser.add_argument("--folder", help="check this folder in the terminal")
    parser.add_argument("--template", help="folder with the question paper / starter code")
    parser.add_argument("--csv", help="save the ranking as CSV")
    parser.add_argument("--html", help="save a printable report")
    parser.add_argument("--top", type=int, default=15, help="pairs to print (default 15)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        if args.folder:
            command_line(args)
            return
        web = server.create_server(args.port)
    except (ValueError, OSError) as error:
        sys.exit("Error: %s" % error)
    address = "http://127.0.0.1:%d" % web.server_address[1]
    print("TraceLens is running at %s   (press Ctrl+C to stop)" % address)
    if not args.no_browser:
        webbrowser.open(address)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
