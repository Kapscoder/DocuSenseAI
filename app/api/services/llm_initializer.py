import os
from functools import lru_cache
from fastapi import HTTPException


@lru_cache
def get_llm():
    from langchain_groq import ChatGroq
    if not os.getenv("GROQ_API_KEY"):
        raise HTTPException(503, "Set GROQ_API_KEY in .env and restart.")
    return ChatGroq(model=os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile",
                    temperature=0.1, timeout=30, max_retries=1)
