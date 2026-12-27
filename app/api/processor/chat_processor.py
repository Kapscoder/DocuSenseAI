import re
from collections import OrderedDict
from functools import lru_cache
from fastapi import HTTPException
from app.api.services.prompts import rag_prompt
from app.api.services.llm_initializer import get_llm
from app.api.services.vector_db_manager import VECTOR_DB, embedding, local_search, ranked_chunks, read_chunks, keywords
from app.config import SEARCH_MODE

_FAISS_CACHE: OrderedDict[str, object] = OrderedDict()
_FAISS_CACHE_MAX = 8


@lru_cache
def compressor():
    from langchain_community.document_compressors import FlashrankRerank
    return FlashrankRerank(top_n=5)


def _load_faiss_store(directory):
    key = str(directory)
    store = _FAISS_CACHE.get(key)
    if store is not None:
        _FAISS_CACHE.move_to_end(key)
        return store
    from langchain_community.vectorstores import FAISS
    # Only server-generated indexes for the signed-in user's UUID are loaded.
    store = FAISS.load_local(key, embedding(), allow_dangerous_deserialization=True)
    _FAISS_CACHE[key] = store
    if len(_FAISS_CACHE) > _FAISS_CACHE_MAX:
        _FAISS_CACHE.popitem(last=False)
    return store


_FOLLOW_UP = re.compile(
    r"\b(it|its|that|this|these|those|they|them|their)\b|^(and|what about|how about|tell me more|explain more)\b",
    re.I,
)
_CITE_RE = re.compile(r"\[((?:D\d+\s+)?Page\s+\d+)\]", re.I)


def process_message(query, src_id, messages, extras=()):
    for event in message_events(query, src_id, messages, extras):
        if "answer" in event:
            return event["answer"]


def message_events(query, src_id, messages, extras=()):
    directory = VECTOR_DB / src_id
    recent = messages[-6:]
    topic = ""
    if _FOLLOW_UP.search(query):
        topic = next((m["content"][:400] for m in reversed(recent)
                      if m["role"] == "user" and keywords(m["content"])), "")
    ids = [src_id, *extras]
    multi = len(ids) > 1
    if SEARCH_MODE == "local":
        if not multi:
            yield {"answer": local_search(directory, query, topic)}
            return
        sections, sources = [], []
        for number, doc in enumerate(ids, 1):
            matches = ranked_chunks(read_chunks(VECTOR_DB / doc), query, topic, limit=2)
            excerpts = []
            for chunk in matches:
                page = chunk["page"]
                excerpts.append(f"[D{number} Page {page}]\n{chunk['text']}")
                source = {"src_id": doc, "page": page}
                if source not in sources:
                    sources.append(source)
            sections.append("\n\n".join(excerpts) or f"D{number} · No matching passage.")
        yield {"answer": {"content": "\n\n".join(sections), "sources": sources, "extra_ids": extras}}
        return

    from groq import APIError
    passages, labels = [], {}
    for number, doc in enumerate(ids, 1):
        if SEARCH_MODE == "rag":
            from langchain_core.documents import Document
            docs = [Document(page_content=c["text"], metadata={"page": c["page"]})
                    for c in ranked_chunks(read_chunks(VECTOR_DB / doc), query, topic, limit=5)]
        else:
            docs = retrieve(VECTOR_DB / doc, query, topic)
        for match in docs[:2 if multi else 5]:
            page = match.metadata["page"]
            label = f"D{number} Page {page}" if multi else f"Page {page}"
            labels[label.lower()] = {"src_id": doc, "page": page}
            passages.append(f"[{label}]\n{match.page_content}")
    if not passages:
        yield {"answer": {"content": "No matching PDF passages found.", "pages": [], "extra_ids": extras}}
        return
    llm = get_llm()
    context = "\n\n".join(passages)
    history = "\n".join(f"{m['role']}: {m['content'][:800]}" for m in recent)
    try:
        parts = []
        for chunk in llm.stream(rag_prompt.format(data=context, history=history, input=query)):
            if chunk.content:
                parts.append(chunk.content)
                yield {"delta": chunk.content}
        answer = "".join(parts)
        if not answer.strip():
            raise HTTPException(502, "No answer received. Please try again.")
    except APIError:
        raise HTTPException(502, "Groq request failed. Check the key, model and connection.")
    cited = []

    def check_label(match):
        canonical = " ".join(match[1].split())
        source = labels.get(canonical.lower())
        if not source:
            return "[unverified source]"
        if source not in cited:
            cited.append(source)
        return f"[{canonical}]"

    content = _CITE_RE.sub(check_label, answer)
    if multi:
        yield {"answer": {"content": content, "sources": cited, "extra_ids": extras}}
    else:
        yield {"answer": {"content": content, "pages": [c["page"] for c in cited]}}


def retrieve(directory, query, topic):
    if not (directory / "index.faiss").exists():
        raise HTTPException(409, "Re-upload this PDF in semantic mode.")
    from langchain_core.documents import Document
    store = _load_faiss_store(directory)
    chunks = read_chunks(directory)
    search = f"{query}\nPrevious question: {topic}" if topic else query
    # Older indexes stored only text. Recover page numbers lazily from the saved chunks.
    by_text = None
    passages = {}
    for doc in store.similarity_search(search, k=20):
        page = doc.metadata.get("page")
        if not page:
            if by_text is None:
                by_text = {c["text"]: c["page"] for c in chunks}
            page = by_text.get(doc.page_content)
        if page:
            passages[page, doc.page_content] = None
    for chunk in ranked_chunks(chunks, query, topic, limit=5):
        passages[chunk["page"], chunk["text"]] = None
    candidates = [Document(page_content=text, metadata={"page": page}) for page, text in passages]
    return compressor().compress_documents(candidates, search) if candidates else []
