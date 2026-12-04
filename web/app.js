"use strict";

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));
let data = null;

/* Build elements without innerHTML, so text inside files can never run as code. */
function el(tag, attrs = {}, ...children) {
  const node = tag.startsWith("svg:")
    ? document.createElementNS("http://www.w3.org/2000/svg", tag.slice(4))
    : document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

async function api(url, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Cannot reach the program. Is 'python app.py' still running?");
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Request failed (" + response.status + ")");
  return result;
}

function say(selector, message, isError) {
  const node = $(selector);
  node.textContent = message;
  node.classList.toggle("error", Boolean(isError));
}

/* ------------------------------------------------------------ input */

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({
      name: file.webkitRelativePath || file.name,
      data: String(reader.result).split(",")[1] || "",
    });
    reader.onerror = () => reject(new Error("Could not open " + file.name));
    reader.readAsDataURL(file);
  });
}

async function readFiles(list) {
  const files = Array.from(list).filter((f) => !f.name.startsWith(".") && !f.name.startsWith("~$"));
  if (files.length > 300) throw new Error("Please choose at most 300 files.");
  const total = files.reduce((sum, f) => sum + f.size, 0);
  if (total > 40 * 1024 * 1024) throw new Error("The files are larger than 40 MB together. Use the folder path box.");
  const results = await Promise.allSettled(files.map(readBase64));
  // A file that cannot be opened is still sent (empty) so that it shows up in the list.
  return results.map((r, i) => (r.status === "fulfilled" ? r.value : { name: files[i].name, data: "" }));
}

async function analyse(source) {
  const buttons = $$("#input button");
  buttons.forEach((b) => (b.disabled = true));
  say("#status", "Reading and comparing...");
  try {
    const body = {
      ...(await source()),
      ignoreQuotes: $("#ignoreQuotes").checked,
      ignoreCommon: $("#ignoreCommon").checked,
      threshold: Number($("#threshold").value),
    };
    if ($("#templates").files.length) body.templates = await readFiles($("#templates").files);
    const started = performance.now();
    data = await api("/api/analyze", body);
    const seconds = ((performance.now() - started) / 1000).toFixed(2);
    say("#status", `Done: ${data.documents.length} files, ${data.pairs.length} pairs compared in ${seconds} s.`);
    $("#detail").hidden = true;
    $("#docDetail").hidden = true;
    render();
    showTab("pairs");
    if (data.pairs.length && data.pairs[0].passages) openPair(data.pairs[0].a, data.pairs[0].b, false);
  } catch (error) {
    say("#status", error.message, true);
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
}

$("#runFolder").onclick = () => {
  const folder = $("#folder").value.trim();
  if (!folder) return say("#status", "Please type a folder path first.", true);
  analyse(async () => ({ folder }));
};
$("#folder").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#runFolder").click(); });
for (const id of ["#pickFolder", "#pickFiles"]) {
  $(id).addEventListener("change", (e) => {
    const list = Array.from(e.target.files);
    e.target.value = "";
    if (list.length) analyse(async () => ({ files: await readFiles(list) }));
  });
}
$$("[data-sample]").forEach((b) => (b.onclick = () => analyse(async () => ({ sample: b.dataset.sample }))));

/* ------------------------------------------------------------ tabs */

function showTab(name) {
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((s) => (s.hidden = s.id !== "tab-" + name));
}
$$("#tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));

/* ------------------------------------------------------------ results */

const threshold = () => Number($("#threshold").value);
const badge = (cls, text) => el("span", { class: "badge " + cls }, text);
const bar = (value) => el("div", { class: "bar" }, el("i", { style: `width:${value}%` }));
const short = (name, n = 26) => (name.length > n ? "…" + name.slice(-n) : name);
const decisionText = { confirmed: "Confirmed", dismissed: "Dismissed", discuss: "Discuss" };

function render() {
  $$(".needs-data").forEach((n) => (n.hidden = true));
  $$(".has-data").forEach((n) => (n.hidden = false));
  $("#warnings").replaceChildren(...data.warnings.map((w) => el("div", { class: "warn" }, w)));
  renderSense();
  renderStats();
  renderPairs();
  renderMap();
  renderFiles();
}

function renderSense() {
  const flagged = data.pairs.filter((p) => p.score >= threshold());
  const box = $("#sense");
  box.className = "sense " + (flagged.length ? "alert" : "calm");
  box.replaceChildren(
    el("b", {}, flagged.length ? "Spider-sense tingling!" : "All quiet in the neighbourhood"),
    el("span", {}, flagged.length
      ? `${flagged.length} pair(s) need a closer look. Top: ${flagged[0].nameA} and ${flagged[0].nameB} (${flagged[0].score}%).`
      : "No pair reaches the flag threshold."));
  box.hidden = false;
}

function renderStats() {
  const judged = data.documents.filter((d) => d.status === "ok" || d.status === "short").length;
  const flagged = data.pairs.filter((p) => p.score >= threshold()).length;
  const signs = data.documents.filter((d) => d.forensics.invisible_chars || d.forensics.lookalike_words).length;
  const items = [
    [data.documents.length, "files read"],
    [data.documents.length - judged, "not judged (empty, tiny, unreadable)"],
    [flagged, "pairs flagged"],
    [data.clusters.length, "copy groups"],
    [signs, "files with hidden tricks"],
  ];
  $("#stats").replaceChildren(...items.map(([n, label]) =>
    el("div", { class: "stat" }, el("b", {}, String(n)), el("span", {}, label))));
}

function clickableRow(action, cells) {
  return el("tr", {
    class: "click", tabindex: "0", onclick: action,
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); action(); } },
  }, ...cells.map((c) => el("td", {}, ...[].concat(c))));
}

function table(target, headings, rows, emptyText) {
  const body = rows.length ? rows : [el("tr", {}, el("td", { colspan: headings.length }, emptyText))];
  $(target).replaceChildren(
    el("thead", {}, el("tr", {}, ...headings.map((h) => el("th", {}, h)))),
    el("tbody", {}, ...body));
}

function renderPairs() {
  const needle = $("#filter").value.toLowerCase();
  const only = $("#flaggedOnly").checked;
  const matching = data.pairs.filter((p) =>
    (!only || p.score >= threshold()) && (p.nameA + " " + p.nameB).toLowerCase().includes(needle));
  const rows = matching.slice(0, 500).map((p, n) => clickableRow(() => openPair(p.a, p.b, true), [
    String(n + 1),
    p.nameA,
    p.nameB,
    [el("b", {}, p.score + "%"), bar(p.score)],
    [badge(p.verdict, p.label), p.lowConfidence ? " (short)" : ""],
    `${p.passages} (${p.exact} exact, ${p.reworded} edited)`,
    decisionText[p.decision.status] || "—",
  ]));
  if (matching.length > 500) rows.push(el("tr", {}, el("td", { colspan: 7 }, "Showing the top 500. Download the CSV for all.")));
  table("#pairTable", ["#", "File A", "File B", "Similarity", "Verdict", "Passages", "Your decision"], rows, "No pairs to show.");
}
$("#filter").oninput = () => data && renderPairs();
$("#flaggedOnly").onchange = () => data && renderPairs();
$("#threshold").oninput = () => ($("#thresholdValue").textContent = threshold() + "%");
$("#threshold").onchange = async () => {
  if (!data) return;
  try {
    data = await api("/api/summary?t=" + threshold());
    render();
  } catch (error) { say("#status", error.message, true); }
};

function textPane(segments, isCode) {
  return el("div", { class: "text" + (isCode ? " code" : ""), tabindex: "0" }, ...segments.map((s) => {
    if (s.passage) {
      return el("mark", {
        class: s.exact ? "exact" : "reworded", "data-p": s.passage,
        title: s.exact ? "Word-for-word match" : "Matches after undoing edits",
        onclick: (e) => focusPassage(e.currentTarget),
      }, el("sup", {}, String(s.passage)), s.text);
    }
    if (s.source !== undefined) return el("mark", { class: "s" + (s.source % 6), title: "Matches " + s.sourceName }, s.text);
    if (s.ignored) return el("span", { class: "ignored", title: "Ignored: template, quotation or common phrase" }, s.text);
    return document.createTextNode(s.text);
  }));
}

/* Clicking a highlight scrolls the other file to the same passage. */
function focusPassage(mark) {
  const root = mark.closest(".two");
  root.querySelectorAll("mark.focus").forEach((m) => m.classList.remove("focus"));
  root.querySelectorAll(`mark[data-p="${mark.dataset.p}"]`).forEach((m) => {
    m.classList.add("focus");
    const pane = m.parentElement;
    pane.scrollTop += m.getBoundingClientRect().top - pane.getBoundingClientRect().top - 60;
  });
}

function comparison(view) {
  const isCode = view.kind === "code";
  return [
    el("p", { class: "hint" },
      el("span", { class: "key", style: "background:var(--exact)" }, "word for word"),
      el("span", { class: "key", style: "background:var(--reworded)" }, "same after undoing edits"),
      el("span", { class: "ignored" }, "ignored text"),
      " — click a highlight to jump to its partner."),
    el("div", { class: "two" },
      el("div", {}, el("h3", {}, view.nameA), textPane(view.segmentsA, isCode)),
      el("div", {}, el("h3", {}, view.nameB), textPane(view.segmentsB, isCode))),
  ];
}

const stat = (value, label) => el("div", { class: "stat" }, el("b", {}, value), el("span", {}, label));

async function openPair(a, b, scroll) {
  const box = $("#detail");
  try {
    const view = await api(`/api/pair?a=${a}&b=${b}`);
    const select = el("select", { id: "decision" },
      ...[["", "Not reviewed"], ["confirmed", "Confirmed copying"], ["dismissed", "Dismissed (false alarm)"], ["discuss", "Discuss with students"]]
        .map(([v, t]) => el("option", { value: v }, t)));
    select.value = view.decision.status || "";
    const note = el("input", { type: "text", maxlength: "500", placeholder: "Reviewer note" });
    note.value = view.decision.note || "";
    const saved = el("span", { role: "status" });
    const save = el("button", {
      class: "primary",
      onclick: async () => {
        try {
          await api("/api/decision", { a: view.a, b: view.b, status: select.value, note: note.value });
          data = await api("/api/summary?t=" + threshold());
          renderPairs();
          saved.textContent = "Saved.";
        } catch (error) { saved.textContent = error.message; }
      },
    }, "Save decision");

    box.replaceChildren(
      el("h2", {}, "Evidence ", badge(view.verdict, view.label)),
      el("div", { class: "big" },
        stat(view.score + "%", "overall similarity"),
        stat(view.coverA + "%", "of A is found in B"),
        stat(view.coverB + "%", "of B is found in A"),
        view.topic == null ? null : stat(view.topic + "%", "topic similarity (words used)")),
      el("ul", {}, ...view.reasons.map((r) => el("li", {}, r))),
      ...comparison(view),
      el("h3", {}, "Reviewer decision"),
      el("div", { class: "row" }, el("label", {}, "Decision", select), el("label", { class: "grow" }, "Note", note), save, saved));
    box.hidden = false;
    if (scroll) { showTab("pairs"); box.scrollIntoView({ behavior: "smooth" }); }
  } catch (error) { say("#status", error.message, true); }
}

/* ------------------------------------------------------------ class map */

function renderMap() {
  const docs = data.documents.filter((d) => d.status === "ok" || d.status === "short").slice(0, 60);
  const size = 640, centre = size / 2, radius = 220;
  const place = new Map(docs.map((d, n) => {
    const angle = (2 * Math.PI * n) / Math.max(1, docs.length) - Math.PI / 2;
    return [d.index, [centre + radius * Math.cos(angle), centre + radius * Math.sin(angle), angle]];
  }));
  const links = data.pairs.filter((p) => p.score >= threshold() && place.has(p.a) && place.has(p.b));
  const linked = new Set(links.flatMap((p) => [p.a, p.b]));
  const svg = el("svg:svg", { viewBox: `-130 0 ${size + 260} ${size}`, role: "img", "aria-label": "Network of similar files" });
  for (const p of links) {
    const [x1, y1] = place.get(p.a), [x2, y2] = place.get(p.b);
    svg.append(el("svg:line", {
      x1, y1, x2, y2, stroke: p.verdict === "high" ? "#b3261e" : "#b86e00",
      "stroke-width": 2 + p.score / 14, "stroke-opacity": 0.75, onclick: () => openPair(p.a, p.b, true),
    }, el("svg:title", {}, `${p.nameA} ↔ ${p.nameB}: ${p.score}%`)));
  }
  for (const d of docs) {
    const [x, y, angle] = place.get(d.index);
    const right = Math.cos(angle) >= -0.01;
    svg.append(
      el("svg:circle", { cx: x, cy: y, r: 11, fill: linked.has(d.index) ? "#b3261e" : "#3d7a46" }, el("svg:title", {}, d.name)),
      el("svg:text", { x: x + (right ? 18 : -18), y: y + 5, "text-anchor": right ? "start" : "end", "font-size": 14 }, short(d.name, 22)));
  }
  $("#network").replaceChildren(docs.length ? svg : el("p", {}, "No files with enough text."));
  $("#clusters").replaceChildren(...(data.clusters.length
    ? data.clusters.map((g, n) => el("p", {}, el("b", {}, `Group ${n + 1}: `), g.map((d) => d.name).join(", ")))
    : [el("p", {}, "No copy groups at this threshold.")]));

  const score = new Map(data.pairs.map((p) => [p.a + ":" + p.b, p]));
  const shown = docs.slice(0, 30);
  const grid = el("div", { class: "heat", style: `grid-template-columns:190px repeat(${shown.length},38px)` });
  grid.append(el("span", { class: "name" }), ...shown.map((_, n) => el("span", {}, String(n + 1))));
  shown.forEach((row, r) => {
    grid.append(el("span", { class: "name", title: row.name }, `${r + 1}. ${short(row.name, 22)}`));
    shown.forEach((col) => {
      const p = score.get(row.index + ":" + col.index) || score.get(col.index + ":" + row.index);
      if (!p) return grid.append(el("span", {}, row === col ? "—" : "·"));
      grid.append(el("button", {
        style: `background:rgba(179,38,30,${0.06 + 0.94 * p.score / 100});color:${p.score > 50 ? "#fff" : "#17232b"}`,
        title: `${p.nameA} ↔ ${p.nameB}: ${p.score}%`, onclick: () => openPair(p.a, p.b, true),
      }, String(Math.round(p.score))));
    });
  });
  $("#heat").replaceChildren(grid, docs.length > 30 ? el("p", { class: "hint" }, "Heat map shows the first 30 files.") : "");
}

/* ------------------------------------------------------------ files */

const statusBadge = {
  ok: ["clear", "Compared"], short: ["low", "Short"], tiny: ["grey", "Too short"],
  empty: ["grey", "Empty"], unreadable: ["high", "Unreadable"],
};

function tricks(f) {
  const found = [];
  if (f.invisible_chars) found.push(`${f.invisible_chars} hidden characters`);
  if (f.lookalike_words) found.push(`${f.lookalike_words} look-alike words (${f.examples.join(", ")})`);
  return found.join("; ");
}

function renderFiles() {
  table("#fileTable", ["File", "Status", "Words", "Original", "Tampering signs", "Notes"],
    data.documents.map((d) => clickableRow(() => openDoc(d.index), [
      d.name,
      badge(...statusBadge[d.status]),
      String(d.words),
      d.originality == null ? "—" : [d.originality + "%", bar(d.originality)],
      tricks(d.forensics) ? badge("high", tricks(d.forensics)) : "none",
      [d.patchwork ? badge("review", "Patchwork: several sources") : "", " " + d.note],
    ])), "No files.");
}

async function openDoc(index) {
  const box = $("#docDetail");
  try {
    const view = await api("/api/doc?i=" + index);
    box.replaceChildren(
      el("h2", {}, view.name),
      view.note ? el("p", {}, view.note) : null,
      el("p", {}, view.originality == null ? "This file was not judged." : `${view.originality}% of the meaningful text is not found in any other file.`),
      el("p", {}, ...view.sources.map((s, n) => el("span", { class: "key s" + (n % 6) }, `${s.name}: ${s.share}%`))),
      el("div", { class: "text" + (view.kind === "code" ? " code" : "") }, ...Array.from(textPane(view.segments).childNodes)));
    box.hidden = false;
    box.scrollIntoView({ behavior: "smooth" });
  } catch (error) { say("#status", error.message, true); }
}

/* ------------------------------------------------------------ cheat lab */

$("#runLab").onclick = async () => {
  const attacks = $$("#attacks input:checked").map((c) => c.value);
  say("#labStatus", "Working...");
  $("#labResult").hidden = true;
  try {
    const result = await api("/api/lab", { text: $("#labText").value, attacks });
    const p = result.pair;
    $("#labResult").replaceChildren(
      el("div", { class: "big" },
        stat(result.naive + "%", "simple identical-sentence check"),
        stat(p.score + "%", "TraceLens similarity"),
        stat(p.label, "verdict")),
      el("p", {}, tricks(result.forensics) ? "Tricks detected: " + tricks(result.forensics) : "No hidden-character tricks detected."),
      ...comparison(p));
    $("#labResult").hidden = false;
    say("#labStatus", "");
  } catch (error) { say("#labStatus", error.message, true); }
};

/* Direct links such as /#essays, /#essays:map or /#lab open a ready-made demo. */
const [wanted, view] = location.hash.slice(1).split(":");
if (wanted === "essays" || wanted === "code") {
  analyse(async () => ({ sample: wanted })).then(() => view && showTab(view));
}
if (wanted === "lab") { showTab("lab"); $("#runLab").click(); }

/* ------------------------------------------------------------ opening animation */

const intro = $("#intro");
if (intro) {
  const close = () => {
    intro.remove();
    document.removeEventListener("keydown", close);
  };
  intro.addEventListener("click", close);
  document.addEventListener("keydown", close);
  intro.addEventListener("animationend", (e) => { if (e.target === intro) close(); });
}
