"""Run with:  python -m unittest -v"""

import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from tracelens import compare, engine, fingerprint, lab, loader, report, server, textprep, views
from tracelens.loader import Document

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")

TEXT = ("Water is the most important natural resource on our planet. Every city needs a steady "
        "supply of clean water for homes, farms and factories. Rainwater harvesting is a simple "
        "method that helps people store water during the monsoon season. When rooftops collect "
        "rain and send it into underground tanks, the pressure on rivers and borewells decreases. "
        "Schools can teach students to repair leaking taps and avoid waste. If every family saves "
        "a small amount each day, the whole community will benefit during dry summers."
        " Local councils can also publish monthly usage charts so that citizens notice sudden leaks, compare neighbourhoods fairly and celebrate genuine progress together.")

OTHER = ("Chess rewards patience because a careless pawn move can ruin an entire middle game. My "
         "coach insists that beginners study endings first, since king activity decides most close "
         "contests. We record every tournament round in a notebook, replay the blunders on Friday "
         "evenings and argue about knight sacrifices. Online puzzles sharpen tactics, yet nothing "
         "replaces sitting across a real opponent while the clock keeps ticking loudly beside you. "
         "Winning feels pleasant, but a thoughtful defeat usually teaches considerably more.")


def run(*texts, **kwargs):
    docs = [Document("f%d.txt" % n, t) for n, t in enumerate(texts)]
    return engine.analyse(docs, **kwargs)


class Similarity(unittest.TestCase):
    def test_identical_files_score_100(self):
        self.assertEqual(run(TEXT, TEXT).pairs[0].score, 1.0)

    def test_unrelated_files_are_clear(self):
        self.assertEqual(run(TEXT, OTHER).pairs[0].verdict, "clear")

    def test_every_disguise_is_still_caught(self):
        for name in lab.ATTACKS:
            result = lab.run(TEXT, [name])
            expected = ("high", "review") if name == "trim" else ("high",)   # half copied
            self.assertIn(result["pair"]["verdict"], expected, "%s: %s" % (name, result["pair"]["score"]))

    def test_all_disguises_together(self):
        result = lab.run(TEXT, list(lab.ATTACKS))
        self.assertGreaterEqual(result["pair"]["score"], 40)
        self.assertLess(result["naive"], 10)

    def test_ranking_is_most_similar_first(self):
        scores = [p.score for p in run(TEXT, OTHER, TEXT + " " + OTHER, TEXT).pairs]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_partial_copy_reports_direction(self):
        pair = run(TEXT, OTHER + " " + TEXT).pairs[0]
        self.assertGreater(pair.cover_a, 0.95)
        self.assertLess(pair.cover_b, 0.7)

    def test_highlight_positions_point_at_original_text(self):
        analysis = run(TEXT, "Intro words here. " + TEXT)
        view = views.pair_view(analysis, analysis.pairs[0], {})
        self.assertEqual("".join(s["text"] for s in view["segmentsA"]), TEXT)
        self.assertTrue(any(s.get("exact") for s in view["segmentsA"]))


class FalseAlarms(unittest.TestCase):
    def test_empty_and_tiny_files_are_not_paired(self):
        analysis = run("", "   \n ", "Hello there.", "Hello there.", TEXT)
        self.assertEqual(analysis.pairs, [])
        self.assertEqual([i.status for i in analysis.items], ["empty", "empty", "tiny", "tiny", "ok"])
        self.assertTrue(any("identical" in w for w in analysis.warnings))

    def test_template_text_is_ignored(self):
        question = Document("q.txt", TEXT)
        pair_list = run(TEXT + " " + OTHER, TEXT + " Completely different answer about volcanoes, "
                        "magma chambers, ash clouds, tectonic plates, eruptions, geologists, craters, "
                        "lava tubes, seismic sensors, evacuation maps, pumice stones, sulphur vents, "
                        "island arcs, hot springs, basalt columns, ocean ridges, mantle plumes, "
                        "cinder cones, fertile soils, ancient cities and buried harbours.",
                        templates=[question]).pairs
        self.assertEqual(pair_list[0].verdict, "clear")

    def test_quotations_are_ignored(self):
        quote = '"the quick adventurous explorer crossed seven frozen mountain ranges carrying heavy maps"'
        pair = run(TEXT + " " + quote, OTHER + " " + quote).pairs[0]
        self.assertEqual(pair.passages, [])

    def test_common_class_phrases_are_ignored(self):
        shared = "Our assigned laboratory experiment measured copper sulphate crystal growth carefully overnight. "
        topics = ["volcano magma ash crater basalt", "violin sonata tempo rhythm melody",
                  "glacier moraine iceberg tundra frost", "market tariff inflation budget revenue",
                  "neuron synapse cortex reflex memory", "orbit comet nebula telescope quasar",
                  "sonnet metaphor stanza rhyme poet"]
        docs = [shared + " ".join("%s%s" % (w, c) for w in t.split() for c in "abcdefghijkl") for t in topics]
        analysis = run(*docs)
        self.assertGreater(analysis.common_removed, 0)
        self.assertTrue(all(p.verdict == "clear" for p in analysis.pairs))


class BadInput(unittest.TestCase):
    def test_damaged_and_binary_files_do_not_crash(self):
        for name, data in (("a.docx", b"not a zip"), ("b.txt", b"\x00\x01\x02"),
                           ("c.exe", b"MZ"), ("d.pdf", b"garbage")):
            doc = loader.load_bytes(name, data)
            self.assertFalse(doc.readable, name)

    def test_other_encodings_are_read(self):
        self.assertEqual(loader.load_bytes("a.txt", "caf\u00e9".encode("cp1252")).text, "caf\u00e9")
        self.assertEqual(loader.load_bytes("b.txt", "hello".encode("utf-16")).text, "hello")

    def test_bad_folders_give_clear_messages(self):
        for path in ("", "no/such/folder", __file__):
            with self.assertRaises(ValueError):
                loader.load_folder(path)
        with tempfile.TemporaryDirectory() as empty, self.assertRaises(ValueError):
            loader.load_folder(empty)

    def test_hidden_character_tricks_are_reported(self):
        words, forensics = textprep.split_words("p\u0430per and wa\u200bter")
        self.assertEqual([w[0] for w in words], ["paper", "and", "water"])
        self.assertEqual((forensics["lookalike_words"], forensics["invisible_chars"]), (1, 1))

    def test_real_foreign_language_is_not_flagged(self):
        forensics = textprep.split_words("\u043f\u0440\u0438\u0432\u0435\u0442 \u043c\u0438\u0440 \u0432\u043e\u0434\u0430")[1]
        self.assertEqual(forensics["lookalike_words"], 0)


class Algorithms(unittest.TestCase):
    def test_rolling_hash_equals_fresh_hash(self):
        keys = "a b c d e f g".split()
        rolled = fingerprint.kgram_hashes(keys, 3)
        fresh = [fingerprint.kgram_hashes(keys[i:i + 3], 3)[0] for i in range(5)]
        self.assertEqual(rolled, fresh)

    def test_winnowing_guarantee(self):
        shared = "s1 s2 s3 s4 s5 s6 s7".split()               # w + k - 1 = 7
        a = fingerprint.winnow(fingerprint.kgram_hashes(["a", "b"] + shared + ["c"], 4), 4)
        b = fingerprint.winnow(fingerprint.kgram_hashes(["x", "y", "z"] + shared, 4), 4)
        self.assertTrue(a & b)

    def test_cosine_limits(self):
        a, b = compare.tfidf_vectors([["x", "y"], ["p", "q"]])
        self.assertAlmostEqual(compare.cosine(a, a), 1.0)
        self.assertEqual(compare.cosine(a, b), 0)


class Samples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docs = loader.load_folder(os.path.join(SAMPLES, "essays"))[0]
        template = loader.load_folder(os.path.join(SAMPLES, "template"))[0]
        cls.analysis = engine.analyse(docs, template)

    def score(self, first, second):
        index = {i.doc.name[:2]: i.index for i in self.analysis.items}
        return self.analysis.pair(index[first], index[second]).score

    def test_copies_are_found_and_honest_work_is_clear(self):
        self.assertGreater(self.score("01", "02"), 0.7)
        self.assertGreater(self.score("01", "03"), 0.7)
        self.assertGreater(self.score("05", "06"), 0.4)
        self.assertLess(self.score("01", "04"), 0.1)
        self.assertLess(self.score("04", "07"), 0.1)

    def test_patchwork_file_has_two_sources(self):
        row = [views.doc_row(self.analysis, i) for i in self.analysis.items if i.doc.name.startswith("06")][0]
        self.assertTrue(row["patchwork"])

    def test_renamed_program_is_caught(self):
        analysis = engine.analyse(loader.load_folder(os.path.join(SAMPLES, "code"))[0])
        self.assertEqual(analysis.pairs[0].verdict, "high")
        self.assertEqual([p.verdict for p in analysis.pairs[1:]], ["clear", "clear"])

    def test_exports(self):
        self.assertIn("01_aarav.txt", report.to_csv(self.analysis, {}))
        self.assertIn("<mark", report.to_html(self.analysis, {}))
        evil = engine.analyse([Document("=<script>.txt", TEXT), Document("b.txt", TEXT)])
        self.assertNotIn("<script>", report.to_html(evil, {}))
        self.assertIn("'=<script>", report.to_csv(evil, {}))


class WebServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = server.create_server(8765)
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.web.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.web.shutdown()
        cls.web.server_close()

    def call(self, path, body=None, headers=None):
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        request = urllib.request.Request(self.base + path, data, headers or {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def test_pages_load(self):
        for path in ("/", "/app.js", "/style.css", "/fonts.css"):
            self.assertEqual(self.call(path)[0], 200)

    def test_upload_then_open_pair(self):
        encode = lambda t: base64.b64encode(t.encode()).decode()
        status, body = self.call("/api/analyze", {"files": [
            {"name": "a.txt", "data": encode(TEXT)}, {"name": "b.txt", "data": encode(TEXT)}]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["pairs"][0]["score"], 100)
        for path in ("/api/pair?a=0&b=1", "/api/doc?i=0", "/api/export.csv", "/api/report.html"):
            self.assertEqual(self.call(path)[0], 200, path)

    def test_errors_are_messages_not_crashes(self):
        self.assertEqual(self.call("/api/analyze", {"folder": "no/such/place"})[0], 400)
        self.assertEqual(self.call("/api/analyze", b"{broken")[0], 400)
        self.assertEqual(self.call("/api/analyze", {"files": [{"name": "a"}]})[0], 400)
        self.assertEqual(self.call("/api/lab", {"text": "too short", "attacks": []})[0], 400)
        self.assertEqual(self.call("/api/doc?i=abc")[0], 400)
        self.assertEqual(self.call("/nothing")[0], 404)
        self.assertEqual(self.call("/api/analyze", {}, {"Content-Type": "text/plain"})[0], 415)


if __name__ == "__main__":
    unittest.main()
