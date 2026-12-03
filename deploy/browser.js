"use strict";
/* Online version: Python runs inside the browser (Pyodide), so no server is needed. */
(() => {
  const realFetch = window.fetch.bind(window);
  const KEY = "tracelens-decisions";

  const ready = (async () => {
    const pyodide = await loadPyodide();
    const archive = await (await realFetch("python.zip")).arrayBuffer();
    pyodide.unpackArchive(archive, "zip", { extractDir: "/app" });
    pyodide.runPython("import sys; sys.path.insert(0, '/app')");
    const saved = localStorage.getItem(KEY);
    if (saved) pyodide.FS.writeFile("/app/decisions.json", saved);
    return { pyodide, handle: pyodide.pyimport("tracelens.browser").handle };
  })();

  async function call(method, path, body) {
    const { pyodide, handle } = await ready;
    const proxy = handle(method, path, body || "");
    const [status, text, type, download] = proxy.toJs();
    proxy.destroy();
    if (path === "/api/decision" && status === 200) {
      localStorage.setItem(KEY, pyodide.FS.readFile("/app/decisions.json", { encoding: "utf8" }));
    }
    return { status, text, type, download };
  }

  window.fetch = async (url, options = {}) => {
    if (typeof url !== "string" || !url.startsWith("/api/")) return realFetch(url, options);
    const r = await call(options.method || "GET", url, options.body);
    return new Response(r.text, { status: r.status, headers: { "Content-Type": r.type } });
  };

  document.addEventListener("click", async (event) => {
    const link = event.target.closest('a[href^="/api/"]');
    if (!link) return;
    event.preventDefault();
    const r = await call("GET", link.getAttribute("href"));
    if (r.status !== 200) return alert("Run a check first.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([r.text], { type: r.type }));
    a.download = r.download;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  const note = document.querySelector("#engine");
  ready.then(() => (note.textContent = "Ready. Your files are checked inside this browser and are never uploaded."))
    .catch(() => (note.textContent = "Could not load the Python engine. Check the internet connection and refresh."));
})();
