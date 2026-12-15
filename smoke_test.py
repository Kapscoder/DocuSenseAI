"""Run from the project root with python smoke_test.py."""
import os
from tempfile import TemporaryDirectory

import pymupdf
from fastapi.testclient import TestClient


def check(client):
    auth = "/api/login-register/"
    files = "/api/file-handler/"
    chat = "/api/chat-handler/"
    account = dict(email="test@example.org", password="test-password")
    assert client.get("/").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.post(files + "get-user-old-files").status_code == 401
    assert client.post(auth + "register", data=account).status_code == 201
    assert client.post(auth + "register", data=account).status_code == 409
    assert client.post(auth + "login", data=dict(account, password="incorrect")).status_code == 401
    assert client.post(auth + "login", data=account).status_code == 200
    assert "Search PDF text locally" in client.get("/index").text
    print("Registration, login and session checks passed")
    assert client.post(files + "upload-file", files={"file": ("bad.pdf", b"bad")}).status_code == 400
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "The blue orchard contains 42 apple trees.")
        upload = client.post(files + "upload-file", files={"file": ("sample.pdf", pdf.tobytes())})
    assert upload.status_code == 200, upload.text
    src = upload.json()["src_id"]
    assert client.post(files + "get-user-old-files").json()[0]["src_id"] == src
    query = dict(query="How many apple trees?", src_id=src)
    answer = client.post(chat + "chat", data=query).json()["content"]
    assert "42 apple trees" in answer and "Page 1" in answer
    print("PDF validation, upload and search passed")
    history = chat + "get-chat-history/" + src
    client.get("/logout")
    assert client.get(history).status_code == 401
    assert client.post(auth + "login", data=account).status_code == 200
    assert client.get(history).json()["messages"][1]["content"] == answer
    second = dict(account, email="second@example.org")
    assert client.post(auth + "register", data=second).status_code == 201
    assert client.post(auth + "login", data=second).status_code == 200
    assert client.get(history).status_code == 404
    assert client.post(chat + "chat", data=query).status_code == 404
    assert client.post(files + "get-user-old-files", data={"user_id": 1}).json() == []
    print("History persistence and account isolation passed")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        os.environ.update(DOCUSENSE_DATA=folder, DB_BACKEND="sqlite", SEARCH_MODE="local")
        from main import app
        from app.api.utils.db_utils import engine
        try:
            with TestClient(app) as client:
                check(client)
        finally:
            engine.dispose()
