"""Turn analysis objects into plain dictionaries for the web page and reports."""

from . import compare, engine


def percent(value):
    return None if value is None else round(100 * value, 1)


def pair_row(analysis, pair, decisions):
    a, b = analysis.items[pair.a], analysis.items[pair.b]
    return {
        "a": pair.a, "b": pair.b, "nameA": a.doc.name, "nameB": b.doc.name,
        "kind": a.doc.kind, "score": percent(pair.score),
        "coverA": percent(pair.cover_a), "coverB": percent(pair.cover_b),
        "topic": percent(pair.topic) if a.doc.kind == "prose" else None,
        "verdict": pair.verdict, "label": compare.VERDICT_LABEL[pair.verdict],
        "passages": len(pair.passages), "exact": pair.exact_passages,
        "reworded": pair.reworded_passages, "reasons": pair.reasons,
        "lowConfidence": "short" in (a.status, b.status),
        "decision": decisions.get(pair.key, {}),
    }


def doc_row(analysis, item):
    sources, originality = engine.sources_of(analysis, item.index) if item.judged else ([], None)
    big = [s for s in sources if len(s[1]) / item.eligible >= 0.10]
    return {
        "index": item.index, "name": item.doc.name, "kind": item.doc.kind,
        "status": item.status, "note": item.note, "words": item.word_count,
        "originality": percent(originality),
        "patchwork": len(big) >= 2,
        "sources": [{"index": other, "name": analysis.items[other].doc.name,
                     "share": percent(len(tokens) / item.eligible)} for other, tokens in sources],
        "forensics": item.forensics,
    }


def summary(analysis, threshold, decisions):
    pairs = [pair_row(analysis, p, decisions) for p in analysis.pairs]
    clusters = engine.find_clusters(analysis.pairs, threshold)
    return {
        "documents": [doc_row(analysis, i) for i in analysis.items],
        "pairs": pairs,
        "clusters": [[{"index": n, "name": analysis.items[n].doc.name} for n in g] for g in clusters],
        "warnings": analysis.warnings,
        "commonRemoved": analysis.common_removed,
        "threshold": threshold,
    }


def segments(text, spans):
    """Cut text into pieces. spans = [(start, end, info_dict)], non-overlapping."""
    pieces, cursor = [], 0
    for start, end, info in sorted(spans, key=lambda s: s[0]):
        if start < cursor:
            continue
        if start > cursor:
            pieces.append({"text": text[cursor:start]})
        piece = {"text": text[start:end]}
        piece.update(info)
        pieces.append(piece)
        cursor = end
    if cursor < len(text):
        pieces.append({"text": text[cursor:]})
    return pieces


def _ignored_spans(item, taken):
    spans, run = [], []
    for position in sorted(item.ignored) + [None]:
        if position is not None and position >= len(item.tokens):
            continue
        if run and (position is None or position != run[-1] + 1):
            start, end = item.tokens[run[0]].start, item.tokens[run[-1]].end
            if not any(start < e and s < end for s, e, _ in taken):
                spans.append((start, end, {"ignored": True}))
            run = []
        if position is not None:
            run.append(position)
    return spans


def pair_view(analysis, pair, decisions):
    a, b = analysis.items[pair.a], analysis.items[pair.b]
    spans_a, spans_b = [], []
    # Number passages in the order they appear in the first file.
    for number, (i, j, length) in enumerate(sorted(pair.passages), start=1):
        info = {"passage": number, "exact": engine.is_exact(a, b, (i, j, length))}
        spans_a.append((a.tokens[i].start, a.tokens[i + length - 1].end, info))
        spans_b.append((b.tokens[j].start, b.tokens[j + length - 1].end, info))
    spans_a += _ignored_spans(a, spans_a)
    spans_b += _ignored_spans(b, spans_b)
    view = pair_row(analysis, pair, decisions)
    view["segmentsA"] = segments(a.doc.text, spans_a)
    view["segmentsB"] = segments(b.doc.text, spans_b)
    return view


def doc_view(analysis, index):
    """One file with every borrowed part coloured by the file it matches."""
    item = analysis.items[index]
    view = doc_row(analysis, item)
    spans = []
    if item.judged:
        sources, _ = engine.sources_of(analysis, index)
        for colour, (other, tokens) in enumerate(sources):
            run = []
            for position in sorted(tokens) + [None]:
                if run and (position is None or position != run[-1] + 1):
                    spans.append((item.tokens[run[0]].start, item.tokens[run[-1]].end,
                                  {"source": colour, "sourceName": analysis.items[other].doc.name}))
                    run = []
                if position is not None:
                    run.append(position)
    view["segments"] = segments(item.doc.text, spans)
    return view
