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


def process_message(query, src_id, messages):
    for event in message_events(query, src_id, messages):
        if "answer" in event:
            return event["answer"]


def message_events(query, src_id, messages):
    directory = VECTOR_DB / src_id
    recent = messages[-6:]
    topic = ""
    if _FOLLOW_UP.search(query):
        topic = next((m["content"][:400] for m in reversed(recent)
                      if m["role"] == "user" and keywords(m["content"])), "")
    if SEARCH_MODE == "local":
        yield {"answer": local_search(directory, query, topic)}
        return
    if not (directory / "index.faiss").exists():
        raise HTTPException(409, "Re-upload this PDF in semantic mode.")
    from groq import APIError
    from langchain_core.documents import Document
    llm = get_llm()
    store = _load_faiss_store(directory)
    chunks = read_chunks(directory)
    search = f"{query}\nPrevious question: {topic}" if topic else query
    # Older indexes stored only text. Recover page numbers from the saved chunks.
    by_text = {c["text"]: c["page"] for c in chunks}
    passages = {}
    for doc in store.similarity_search(search, k=20):
        page = doc.metadata.get("page") or by_text.get(doc.page_content)
        if page:
            passages[page, doc.page_content] = None
    for chunk in ranked_chunks(chunks, query, topic, limit=5):
        passages[chunk["page"], chunk["text"]] = None
    candidates = [Document(page_content=text, metadata={"page": page}) for page, text in passages]
    if not candidates:
        yield {"answer": {"content": "No matching PDF passages found.", "pages": []}}
        return
    docs = compressor().compress_documents(candidates, search)
    context = "\n\n".join(f"[Page {d.metadata['page']}]\n{d.page_content}" for d in docs)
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
    pages = {d.metadata["page"] for d in docs}
    cited = []

    def check_page(match):
        page = int(match[1])
        if page not in pages:
            return "[unverified source]"
        if page not in cited:
            cited.append(page)
        return match[0]

    content = re.sub(r"\[Page (\d{1,9})\]", check_page, answer, flags=re.I)
    yield {"answer": {"content": content, "pages": cited}}
