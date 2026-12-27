import heapq
import json
import math
import re
import sys
from pathlib import Path
from collections import Counter, OrderedDict
from functools import lru_cache
from threading import Lock

import pymupdf
from fastapi import HTTPException
from langchain_core.embeddings import Embeddings
from app.config import DATA, SEARCH_MODE, DOCUMENT_STORAGE
from app.api.utils.db_utils import read_document_asset, has_document_asset

VECTOR_DB = DATA / "vectorDB"
pdf_lock = Lock()
TESSDATA = Path(sys.prefix) / "tessdata"
_WORD_RE = re.compile(r"\w+")
_STOP_WORDS = frozenset(
    "what when why who how where is are was were the a an of in for to this and does did it "
    "about that its they their those them these do can you me tell more explain".split()
)


class PDFEmbeddings(Embeddings):
    """Use FastEmbed directly to avoid the community wrapper's string version check."""

    def __init__(self):
        from fastembed import TextEmbedding
        self.model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(self.model.query_embed(text)).tolist()


@lru_cache
def embedding():
    return PDFEmbeddings()


@lru_cache
def _text_splitter():
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    return RecursiveCharacterTextSplitter(chunk_size=1600, chunk_overlap=60)


def extract_pages(pdf):
    pages, scanned, skipped = [], [], []
    for page in pdf:
        text = page.get_text().strip()
        if not text and page.get_image_info():
            # Bound the raster size even for oversized sheets.
            dpi = min(200, int(2400 * 72 / max(page.rect.width, page.rect.height, 1)))
            try:
                if dpi < 1:
                    raise ValueError("Page too large")
                data = str(TESSDATA) if (TESSDATA / "eng.traineddata").exists() else None
                layer = page.get_textpage_ocr(language="eng", dpi=dpi, full=True, tessdata=data)
                text = page.get_text(textpage=layer).strip()
            except (RuntimeError, ValueError):
                text = ""
            (scanned if text else skipped).append(page.number + 1)
        pages.append(text)
    if not any(pages):
        if skipped:
            raise HTTPException(400, "No readable text. Check scan quality and run setup_ocr.py for English OCR.")
        raise HTTPException(400, "This PDF has no readable text.")
    return pages, scanned, skipped


def summarize(chunks):
    """Pick representative, distinct sentences in reading order across the PDF."""
    candidates = []
    counts = Counter()
    seen = set()
    for chunk in chunks:
        for line in re.split(r"(?<=[.!?])\s+|\n\s*\n", chunk["text"]):
            text = " ".join(line.split())
            if not text or text.casefold() in seen:
                continue
            seen.add(text.casefold())
            if len(text) > 300:
                text = text[:300].rsplit(" ", 1)[0] + "…"
            terms = keywords(text)
            counts.update(terms)
            candidates.append((chunk["page"], text, terms))

    def score(item):
        terms = item[2]
        return sum(math.log1p(counts[t]) for t in terms) / max(1, len(terms)) ** .7

    n = len(candidates)
    size = min(4, n)
    summary = []
    for i in range(size):
        section = candidates[i * n // size:(i + 1) * n // size]
        page, text, _ = max(section, key=score)
        summary.append({"page": page, "text": text})
    return summary


def overview(directory):
    if DOCUMENT_STORAGE == "database":
        return read_document_asset(directory.name, "overview_json")
    path = directory / "overview.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf8"))
    chunks = read_chunks(directory)
    return {"summary": summarize(chunks), "page_count": max((c["page"] for c in chunks), default=1)}


def extract_pdf_data(content):
    if not content.startswith(b"%PDF-"):
        raise HTTPException(400, "Select a valid PDF.")
    try:
        with pdf_lock, pymupdf.open(stream=content, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise HTTPException(400, "Please unlock this PDF before uploading.")
            pages, scanned, skipped = extract_pages(pdf)
    except (RuntimeError, ValueError, pymupdf.FileDataError):
        raise HTTPException(400, "Unable to read this PDF.")
    splitter = _text_splitter()
    chunks = [{"page": n, "text": part} for n, page in enumerate(pages, 1)
              for part in splitter.split_text(page)]
    info = dict(summary=summarize(chunks), page_count=len(pages), ocr_pages=scanned, skipped_pages=skipped)
    return chunks, info


def index_pdf(content, directory):
    chunks, info = extract_pdf_data(content)
    (directory / "chunks.json").write_text(json.dumps(chunks), encoding="utf8")
    (directory / "overview.json").write_text(json.dumps(info), encoding="utf8")
    if SEARCH_MODE == "semantic":
        from langchain_community.vectorstores import FAISS
        store = FAISS.from_texts([c["text"] for c in chunks], embedding(),
                                 metadatas=[{"page": c["page"]} for c in chunks])
        store.save_local(str(directory))


_CHUNKS_CACHE: OrderedDict[str, tuple[int, list]] = OrderedDict()
_CHUNKS_CACHE_MAX = 16


def read_chunks(directory):
    if DOCUMENT_STORAGE == "database":
        return read_document_asset(directory.name, "chunks_json")
    path = directory / "chunks.json"
    if not path.is_file():
        raise HTTPException(409, "Re-upload this PDF to use local search.")
    key = str(path)
    mtime = path.stat().st_mtime_ns
    cached = _CHUNKS_CACHE.get(key)
    if cached is not None and cached[0] == mtime:
        _CHUNKS_CACHE.move_to_end(key)
        return cached[1]
    chunks = json.loads(path.read_text(encoding="utf8"))
    _CHUNKS_CACHE[key] = (mtime, chunks)
    if len(_CHUNKS_CACHE) > _CHUNKS_CACHE_MAX:
        _CHUNKS_CACHE.popitem(last=False)
    return chunks


def keywords(text):
    return set(_WORD_RE.findall(text.casefold())) - _STOP_WORDS


def ranked_chunks(chunks, query, topic="", limit=3):
    """Rank with BM25, using the previous topic only to refine current matches."""
    terms = keywords(query) or keywords(topic)
    extra = keywords(topic) - terms
    if not terms or not chunks:
        return []
    allowed = terms | extra
    frequencies = Counter()
    candidates = []
    total = 0
    for i, chunk in enumerate(chunks):
        words = _WORD_RE.findall(chunk["text"].casefold())
        total += len(words)
        counts = Counter(w for w in words if w in allowed)
        frequencies.update(counts.keys())
        if not terms.isdisjoint(counts):
            candidates.append((i, len(words), counts))

    n = len(chunks)
    total = max(1, total)
    weights = {word: math.log((n + 1) / (df + .5)) for word, df in frequencies.items()}

    def score(candidate):
        i, length, counts = candidate
        norm = 1.2 * (.25 + .75 * length * n / total)
        relevance = sum(weights[w] * 2.2 * count / (count + norm)
                        * (.6 if w in extra else 1) for w, count in counts.items())
        return relevance, -i

    return [chunks[i] for i, _, _ in heapq.nlargest(limit, candidates, key=score)]


def local_search(directory, query, topic=""):
    matches = ranked_chunks(read_chunks(directory), query, topic)
    if not matches:
        return {"content": "Local search found no matching text. Try a keyword from the PDF.", "pages": []}
    content = "Local search • PDF excerpts\n\n" + "\n\n".join(
        f"Page {c['page']}\n{c['text']}" for c in matches)
    return {"content": content, "pages": list(dict.fromkeys(c["page"] for c in matches))}
