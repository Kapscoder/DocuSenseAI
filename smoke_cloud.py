"""Database-backed PDF storage and AI regression; only synthetic fixture data."""
import os, sys, tempfile, uuid
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

HOSTED = "--hosted" in sys.argv
folder = tempfile.TemporaryDirectory()
if not HOSTED:
    os.environ.update(DB_BACKEND="sqlite", DOCUMENT_STORAGE="database", SEARCH_MODE="rag", DOCUSENSE_DATA=folder.name, SECRET_KEY="local-test-only")

import pymupdf
from fastapi.testclient import TestClient
from main import app
from app.config import DOCUMENT_STORAGE, SEARCH_MODE
from app.api.utils.db_utils import backend, engine
from app.api.processor import chat_processor

assert DOCUMENT_STORAGE == "database" and SEARCH_MODE == "rag"
if HOSTED:
    assert backend == "postgres", "Use a separate DocuSense PostgreSQL database"
account = {"email": f"fixture-{uuid.uuid4().hex[:12]}@example.org", "password": uuid.uuid4().hex}
auth="/api/login-register/"; files="/api/file-handler/"; chat="/api/chat-handler/"
try:
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.post(auth+"register", data=account).status_code == 201
        assert client.post(auth+"login", data=account).status_code == 200
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72,72), "The blue orchard has exactly 42 apple trees.")
            content = pdf.tobytes()
        response = client.post(files+"upload-file", files={"file":("synthetic-orchard.pdf",content,"application/pdf")})
        assert response.status_code == 200, response.status_code
        src = response.json()["src_id"]
        assert not (chat_processor.VECTOR_DB/src).exists(), "Unexpected disk index"
        assert client.get(files+"preview/"+src+"/1").content.startswith(b"\x89PNG")
        assert "42 apple" in client.get(chat+"source/"+src+"/1").json()["passages"][0]
        assert client.get(chat+"overview/"+src).json()["page_count"] == 1
        payload=dict(query="How many apple trees are in the blue orchard?",src_id=src)
        if HOSTED:
            answer=client.post(chat+"chat",data=payload)
        else:
            with patch.object(chat_processor,"get_llm") as llm:
                llm.return_value.stream.return_value=[SimpleNamespace(content="42 apple trees [Page\u202f1]")]
                answer=client.post(chat+"chat",data=payload)
        assert answer.status_code==200 and "42" in answer.json()["content"] and 1 in answer.json()["pages"]
        assert client.get(chat+"get-chat-history/"+src).json()["messages"][-1]["content"]==answer.json()["content"]
        client.get("/logout")
        assert client.get(files+"preview/"+src+"/1").status_code==401
        other=dict(account,email=f"fixture-{uuid.uuid4().hex[:12]}@example.org")
        assert client.post(auth+"register",data=other).status_code==201
        assert client.post(auth+"login",data=other).status_code==200
        assert client.get(files+"preview/"+src+"/1").status_code==404
        assert client.post(chat+"chat",data=payload).status_code==404
    with TestClient(app) as restarted:
        assert restarted.post(auth+"login",data=account).status_code==200
        assert restarted.get(files+"preview/"+src+"/1").status_code==200
        assert restarted.get(chat+"get-chat-history/"+src).json()["messages"][-1]["content"]==answer.json()["content"]
    print("PASS: persistent upload, preview, citation, AI answer, history, restart, account isolation", "HOSTED" if HOSTED else "LOCAL (mock LLM)")
finally:
    engine.dispose()
    folder.cleanup()
