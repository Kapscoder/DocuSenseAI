import heapq
import json
import re
from collections import Counter
from functools import lru_cache

import pymupdf
from fastapi import HTTPException
from langchain_core.embeddings import Embeddings
from app.config import DATA, SEARCH_MODE

VECTOR_DB = DATA / "vectorDB"
_WORD_RE = re.compile(r"\w+")
_STOP_WORDS = frozenset(
    "what when why who how where is are was were the a an of in for to this and does did it".split()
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
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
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
        store = FAISS.from_texts([c["text"] for c in chunks], embedding())
        store.save_local(str(directory))


def local_search(directory, query):
    path = directory / "chunks.json"
    if not path.is_file():
        raise HTTPException(409, "Re-upload this PDF to use local search.")
    chunks = json.loads(path.read_text(encoding="utf8"))
    terms = set(_WORD_RE.findall(query.casefold())) - _STOP_WORDS
    if not terms:
        return "Local search found no matching text. Try a keyword from the PDF."

    def score(chunk):
        counts = Counter(_WORD_RE.findall(chunk["text"].casefold()))
        return sum(min(counts[t], 3) for t in terms)

    scored = ((s, -idx, c) for idx, c in enumerate(chunks) if (s := score(c)) > 0)
    matches = [c for _, _, c in heapq.nlargest(3, scored)]
    if not matches:
        return "Local search found no matching text. Try a keyword from the PDF."
    return "Local search • PDF excerpts\n\n" + "\n\n".join(
        f"Page {c['page']}\n{c['text']}" for c in matches)
