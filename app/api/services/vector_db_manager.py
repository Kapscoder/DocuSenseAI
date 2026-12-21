import heapq
import json
import math
import re
from collections import Counter
from functools import lru_cache
from threading import Lock

import pymupdf
from fastapi import HTTPException
from langchain_core.embeddings import Embeddings
from app.config import DATA, SEARCH_MODE

VECTOR_DB = DATA / "vectorDB"
pdf_lock = Lock()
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


def index_pdf(content, directory):
    if not content.startswith(b"%PDF-"):
        raise HTTPException(400, "Select a valid PDF.")
    try:
        with pdf_lock, pymupdf.open(stream=content, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise HTTPException(400, "Please unlock this PDF before uploading.")
            pages = [page.get_text().strip() for page in pdf]
    except (RuntimeError, ValueError, pymupdf.FileDataError):
        raise HTTPException(400, "Unable to read this PDF.")
    if not any(pages):
        raise HTTPException(400, "This PDF has no selectable text. Run OCR first.")
    splitter = _text_splitter()
    chunks = [{"page": n, "text": part} for n, page in enumerate(pages, 1)
              for part in splitter.split_text(page)]
    (directory / "chunks.json").write_text(json.dumps(chunks), encoding="utf8")
    if SEARCH_MODE == "semantic":
        from langchain_community.vectorstores import FAISS
        store = FAISS.from_texts([c["text"] for c in chunks], embedding(),
                                 metadatas=[{"page": c["page"]} for c in chunks])
        store.save_local(str(directory))


def read_chunks(directory):
    path = directory / "chunks.json"
    if not path.is_file():
        raise HTTPException(409, "Re-upload this PDF to use local search.")
    return json.loads(path.read_text(encoding="utf8"))


def keywords(text):
    return set(_WORD_RE.findall(text.casefold())) - _STOP_WORDS


def ranked_chunks(chunks, query, topic="", limit=3):
    """Rank with BM25, using the previous topic only to refine current matches."""
    terms = keywords(query) or keywords(topic)
    extra = keywords(topic) - terms
    if not terms or not chunks:
        return []
    frequencies = Counter()
    candidates = []
    total = 0
    for i, chunk in enumerate(chunks):
        words = _WORD_RE.findall(chunk["text"].casefold())
        total += len(words)
        counts = Counter(w for w in words if w in terms or w in extra)
        frequencies.update(counts.keys())
        if not terms.isdisjoint(counts):
            candidates.append((i, len(words), counts))

    n = len(chunks)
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
