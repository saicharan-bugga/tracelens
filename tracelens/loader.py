"""Stage 1 - read submissions safely.

Every file becomes a Document. A file that cannot be read never raises an
error to the caller; it becomes a Document whose `problem` field explains why.
"""

import io
import logging
import os
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass

MAX_FILE_BYTES = 5 * 1024 * 1024      # 5 MB per submission
MAX_XML_BYTES = 20 * 1024 * 1024      # protects against "zip bomb" .docx files
MAX_FILES = 300

TEXT_EXT = {".txt", ".md", ".rtf", ".text", ""}
CODE_EXT = {
    ".py": "python",
    ".java": "c-like", ".c": "c-like", ".h": "c-like", ".cpp": "c-like",
    ".cc": "c-like", ".cs": "c-like", ".js": "c-like", ".ts": "c-like",
    ".go": "c-like", ".kt": "c-like", ".php": "c-like",
}
DOC_EXT = {".docx", ".pdf"}


@dataclass
class Document:
    name: str
    text: str = ""
    kind: str = "prose"       # "prose" or "code"
    language: str = "text"    # "text", "python" or "c-like"
    problem: str = ""         # non-empty means the file could not be read

    @property
    def readable(self):
        return not self.problem


def _decode_text(data):
    """Turn bytes into text. Raises ValueError for binary content."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if b"\x00" in data[:4096]:
        raise ValueError("looks like a binary file, not text")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _read_docx(data):
    """A .docx file is a zip archive; the text lives in word/document.xml."""
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo("word/document.xml")
        if info.file_size > MAX_XML_BYTES:
            raise ValueError("document is too large after unzipping")
        root = ET.fromstring(archive.read(info))
    paragraphs = []
    for para in root.iter(ns + "p"):
        parts = []
        for node in para.iter():
            if node.tag == ns + "t" and node.text:
                parts.append(node.text)
            elif node.tag in (ns + "tab", ns + "br"):
                parts.append(" ")
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def _read_pdf(data):
    """PDF needs the optional 'pypdf' package."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("PDF support needs: pip install pypdf (or submit .txt/.docx)")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def load_bytes(name, data):
    """Build a Document from a file name and its raw bytes."""
    ext = os.path.splitext(name)[1].lower()
    doc = Document(name=name)
    if ext in CODE_EXT:
        doc.kind, doc.language = "code", CODE_EXT[ext]
    elif ext not in TEXT_EXT and ext not in DOC_EXT:
        doc.problem = "unsupported file type '%s'" % ext
        return doc
    if len(data) > MAX_FILE_BYTES:
        doc.problem = "file is larger than %d MB" % (MAX_FILE_BYTES // (1024 * 1024))
        return doc
    try:
        if ext == ".docx":
            doc.text = _read_docx(data)
        elif ext == ".pdf":
            doc.text = _read_pdf(data)
        else:
            doc.text = _decode_text(data)
    except zipfile.BadZipFile:
        doc.problem = "damaged .docx file (not a valid Word document)"
    except KeyError:
        doc.problem = "damaged .docx file (no text part inside)"
    except Exception as error:  # a bad file must never stop the whole run
        doc.problem = "could not read: %s" % (str(error) or type(error).__name__)
    doc.text = doc.text.replace("\r\n", "\n").replace("\r", "\n")
    return doc


def load_folder(path):
    """Read every file in a folder (including sub-folders).

    Returns (documents, warnings). Raises ValueError only when the folder
    itself is unusable, so the user gets a clear message.
    """
    path = (path or "").strip().strip('"')
    if not path:
        raise ValueError("Please enter a folder path.")
    if not os.path.exists(path):
        raise ValueError("Folder not found: %s" % path)
    if not os.path.isdir(path):
        raise ValueError("That path is a file. Please give a folder.")

    documents, warnings = [], []
    walk_errors = []
    for root, dirs, files in os.walk(path, onerror=walk_errors.append):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "__")))
        for filename in sorted(files):
            if filename.startswith((".", "~$")):
                continue
            if len(documents) >= MAX_FILES:
                warnings.append("Only the first %d files were read." % MAX_FILES)
                return documents, warnings
            full = os.path.join(root, filename)
            name = os.path.relpath(full, path).replace("\\", "/")
            try:
                if os.path.getsize(full) > MAX_FILE_BYTES:
                    documents.append(Document(name=name, problem="file is larger than 5 MB"))
                    continue
                with open(full, "rb") as handle:
                    data = handle.read()
            except OSError as error:
                documents.append(Document(name=name, problem="cannot open: %s" % error.strerror))
                continue
            documents.append(load_bytes(name, data))
    for error in walk_errors:
        warnings.append("Skipped a folder that cannot be opened: %s" % error.filename)
    if not documents:
        raise ValueError("The folder is empty. Add some submissions and try again.")
    return documents, warnings
