"""Build the online (static) version into the 'dist' folder:  python deploy/build.py"""

import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/pyodide.js"


def build():
    os.makedirs(DIST, exist_ok=True)
    for name in ("app.js", "style.css", "fonts.css"):
        shutil.copy(os.path.join(ROOT, "web", name), DIST)
    shutil.copytree(os.path.join(ROOT, "web", "licences"), os.path.join(DIST, "licences"), dirs_exist_ok=True)
    shutil.copy(os.path.join(ROOT, "deploy", "browser.js"), DIST)

    with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as handle:
        page = handle.read()
    for name in ("style.css", "fonts.css"):
        page = page.replace('href="/%s"' % name, 'href="%s"' % name)
    page = page.replace('<script src="/app.js"></script>',
                        '<script src="%s"></script>\n<script src="browser.js"></script>\n<script src="app.js"></script>' % PYODIDE)
    # A folder path means nothing online, so that box is hidden there.
    page = page.replace('<div class="path">', '<p class="hint" id="engine" role="status">Loading the Python engine...</p>\n    <div class="path" hidden>')
    page = page.replace('<div class="divider"><span>or upload</span></div>', "")
    with open(os.path.join(DIST, "index.html"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)

    with zipfile.ZipFile(os.path.join(DIST, "python.zip"), "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("tracelens", "samples"):
            for base, dirs, files in os.walk(os.path.join(ROOT, folder)):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for name in files:
                    path = os.path.join(base, name)
                    archive.write(path, os.path.relpath(path, ROOT))
    print("Built", DIST)


if __name__ == "__main__":
    build()
