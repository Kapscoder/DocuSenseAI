from uuid import uuid4
from shutil import rmtree
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from app.api.services.vector_db_manager import VECTOR_DB, index_pdf
from app.api.utils.db_utils import save_file_details_in_db, get_file_history_by_user_id
from app.api.utils.session_utils import get_session_user_id

router = APIRouter()
LIMIT = 10 * 1024 * 1024


@router.post("/upload-file")
def file_upload(file: UploadFile = File(...), user_id: int = Depends(get_session_user_id)):
    content = file.file.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise HTTPException(413, "PDF exceeds 10 MB.")
    src = str(uuid4())
    directory = VECTOR_DB / src
    directory.mkdir(parents=True)
    try:
        index_pdf(content, directory)
        save_file_details_in_db(user_id, src, file.filename or "document.pdf")
    except Exception:
        rmtree(directory)
        raise
    return {"success": True, "src_id": src}


@router.post("/get-user-old-files")
def get_user_old_files(user_id: int = Depends(get_session_user_id)):
    return get_file_history_by_user_id(user_id)
