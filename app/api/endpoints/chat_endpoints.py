from uuid import UUID
from fastapi import APIRouter, Depends, Form, HTTPException
from app.api.processor.chat_processor import process_message
from app.api.services.vector_db_manager import VECTOR_DB, read_chunks
from app.api.utils.db_utils import append_chat, get_chat_history, verify_document_owner
from app.api.utils.session_utils import get_session_user_id

router = APIRouter()


@router.post("/chat")
def chat(query: str = Form(...), src_id: UUID = Form(...), user_id: int = Depends(get_session_user_id)):
    query = query.strip()
    if not query:
        raise HTTPException(422, "Enter a question.")
    src = str(src_id)
    messages = get_chat_history(src, user_id)
    answer = process_message(query, src, messages)
    append_chat(src, user_id, query, answer)
    return answer


@router.get("/source/{src_id}/{page}")
def source(src_id: UUID, page: int, user_id: int = Depends(get_session_user_id)):
    verify_document_owner(str(src_id), user_id)
    passages = [c["text"] for c in read_chunks(VECTOR_DB / str(src_id)) if c["page"] == page]
    if not passages:
        raise HTTPException(404, "Page not found.")
    return {"passages": passages}


@router.get("/get-chat-history/{src_id}")
def history(src_id: UUID, user_id: int = Depends(get_session_user_id)):
    return {"messages": get_chat_history(str(src_id), user_id)}
