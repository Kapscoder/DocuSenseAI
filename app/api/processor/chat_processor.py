from functools import lru_cache
from fastapi import HTTPException
from app.api.services.prompts import rag_prompt
from app.api.services.llm_initializer import get_llm
from app.api.services.vector_db_manager import VECTOR_DB, embedding, local_search
from app.config import SEARCH_MODE


@lru_cache
def compressor():
    from langchain_community.document_compressors import FlashrankRerank
    return FlashrankRerank(top_n=5)


def process_message(query, src_id):
    directory = VECTOR_DB / src_id
    if SEARCH_MODE == "local":
        return local_search(directory, query)
    if not (directory / "index.faiss").exists():
        raise HTTPException(409, "Re-upload this PDF in semantic mode.")
    from langchain_community.vectorstores import FAISS
    from groq import APIError
    llm = get_llm()
    # Only server-generated indexes for the signed-in user's UUID are loaded.
    store = FAISS.load_local(str(directory), embedding(), allow_dangerous_deserialization=True)
    docs = compressor().compress_documents(store.similarity_search(query, k=20), query)
    context = "\n".join(doc.page_content for doc in docs)
    try:
        return llm.invoke(rag_prompt.format(data=context, input=query)).content
    except APIError:
        raise HTTPException(502, "Groq request failed. Check the key, model and connection.")
