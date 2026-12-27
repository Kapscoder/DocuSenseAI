from uuid import UUID
from fastapi import APIRouter, Depends, Form, HTTPException
import json
import logging
from fastapi.responses import StreamingResponse
from app.api.processor.chat_processor import process_message, message_events
from app.api.services.vector_db_manager import VECTOR_DB, read_chunks, overview
from app.api.utils.db_utils import append_chat, get_chat_history, verify_document_owner, has_document_asset
from app.config import DOCUMENT_STORAGE
from app.api.utils.session_utils import get_session_user_id

router = APIRouter()


@router.post("/chat")
def chat(query: str = Form(...), src_id: UUID = Form(...), user_id: int = Depends(get_session_user_id),
         stream: bool = Form(False), extra_ids: list[UUID] = Form(default=[])):
    query = query.strip()
    if not query:
        raise HTTPException(422, "Enter a question.")
    src = str(src_id)
    messages = get_chat_history(src, user_id)
    extras = list(dict.fromkeys(str(doc) for doc in extra_ids if str(doc) != src))
    if len(extras) > 4:
        raise HTTPException(422, "Select up to five documents.")
    for doc in extras:
        verify_document_owner(doc, user_id)
    messages = [m for m in messages if m.get("extra_ids", []) == extras]
    if stream:
        def events():
            try:
                for event in message_events(query, src, messages, extras):
                    if "answer" in event:
                        append_chat(src, user_id, query, event["answer"])
                    yield json.dumps(event) + "\n"
            except HTTPException as error:
                yield json.dumps({"error": error.detail}) + "\n"
            except Exception:
                logging.exception("Chat stream failed")
                yield json.dumps({"error": "Answer interrupted. Please try again."}) + "\n"

        return StreamingResponse(events(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    answer = process_message(query, src, messages, extras)
    append_chat(src, user_id, query, answer)
    return answer


@router.get("/source/{src_id}/{page}")
def source(src_id: UUID, page: int, user_id: int = Depends(get_session_user_id)):
    verify_document_owner(str(src_id), user_id)
    passages = [c["text"] for c in read_chunks(VECTOR_DB / str(src_id)) if c["page"] == page]
    if not passages:
        raise HTTPException(404, "Page not found.")
    return {"passages": passages}


@router.get("/overview/{src_id}")
def document_info(src_id: UUID, user_id: int = Depends(get_session_user_id)):
    verify_document_owner(str(src_id), user_id)
    directory = VECTOR_DB / str(src_id)
    return dict(overview(directory), text_only=not (has_document_asset(str(src_id)) if DOCUMENT_STORAGE == "database" else (directory / "original.pdf").is_file()))


@router.get("/get-chat-history/{src_id}")
def history(src_id: UUID, user_id: int = Depends(get_session_user_id)):
    messages = get_chat_history(str(src_id), user_id)
    directory = VECTOR_DB / str(src_id)
    stored = has_document_asset(str(src_id)) if DOCUMENT_STORAGE == "database" else (directory / "original.pdf").is_file()
    result = {"messages": messages, "text_only": not stored}
    if stored or (DOCUMENT_STORAGE == "filesystem" and (directory / "chunks.json").is_file()):
        result.update(overview(directory))
    return result
