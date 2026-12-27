from collections import OrderedDict
from uuid import UUID, uuid4
from shutil import rmtree
import pymupdf
from fastapi.responses import Response
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from app.api.services.vector_db_manager import VECTOR_DB, index_pdf, extract_pdf_data
from app.config import DOCUMENT_STORAGE, ON_VERCEL
from app.api.utils.db_utils import save_file_details_in_db, get_file_history_by_user_id, verify_document_owner, read_document_asset
from app.api.services.vector_db_manager import pdf_lock
from app.api.utils.session_utils import get_session_user_id

router = APIRouter()
LIMIT = (4 if ON_VERCEL else 10) * 1024 * 1024
_PREVIEW_CACHE: OrderedDict[tuple[str, int], tuple[bytes, int]] = OrderedDict()
_PREVIEW_CACHE_MAX = 24


@router.post("/upload-file")
def file_upload(file: UploadFile = File(...), user_id: int = Depends(get_session_user_id)):
    content = file.file.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise HTTPException(413, f"PDF exceeds {LIMIT // (1024 * 1024)} MB.")
    src = str(uuid4())
    if DOCUMENT_STORAGE == "database":
        chunks, info = extract_pdf_data(content)
        save_file_details_in_db(user_id, src, file.filename or "document.pdf", (content, chunks, info))
        return {"success": True, "src_id": src}
    directory = VECTOR_DB / src
    directory.mkdir(parents=True)
    try:
        index_pdf(content, directory)
        (directory / "original.pdf").write_bytes(content)
        save_file_details_in_db(user_id, src, file.filename or "document.pdf")
    except Exception:
        rmtree(directory)
        raise
    return {"success": True, "src_id": src}


@router.get("/preview/{src_id}/{page}")
def preview(src_id: UUID, page: int, user_id: int = Depends(get_session_user_id)):
    verify_document_owner(str(src_id), user_id)
    key = (str(src_id), page)
    cached = _PREVIEW_CACHE.get(key)
    if cached is not None:
        _PREVIEW_CACHE.move_to_end(key)
        image, page_count = cached
        return Response(image, media_type="image/png",
                        headers={"Cache-Control": "private, no-store", "X-Page-Count": str(page_count)})
    path = VECTOR_DB / str(src_id) / "original.pdf"
    if DOCUMENT_STORAGE == "database":
        pdf_args = {"stream": read_document_asset(str(src_id), "original_pdf"), "filetype": "pdf"}
    else:
        if not path.is_file():
            raise HTTPException(409, "Re-upload this document for visual preview.")
        pdf_args = {"filename": str(path)}
    with pdf_lock, pymupdf.open(**pdf_args) as pdf:
        page_count = len(pdf)
        if not 1 <= page <= page_count:
            raise HTTPException(404, "Page not found.")
        sheet = pdf[page - 1]
        scale = min(2, 1800 / max(sheet.rect.width, sheet.rect.height, 1))
        image = sheet.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    _PREVIEW_CACHE[key] = (image, page_count)
    if len(_PREVIEW_CACHE) > _PREVIEW_CACHE_MAX:
        _PREVIEW_CACHE.popitem(last=False)
    return Response(image, media_type="image/png",
                    headers={"Cache-Control": "private, no-store", "X-Page-Count": str(page_count)})


@router.post("/get-user-old-files")
def get_user_old_files(user_id: int = Depends(get_session_user_id)):
    return get_file_history_by_user_id(user_id)
