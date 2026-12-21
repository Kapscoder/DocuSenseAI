"""Run from the project root with python smoke_test.py."""
import os
import json
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient


def check_semantic(src, client, other):
    from app.api.processor import chat_processor as processor
    from langchain_core.documents import Document

    (processor.VECTOR_DB / src / "index.faiss").touch()
    with (patch.object(processor, "SEARCH_MODE", "semantic"),
          patch.object(processor, "_load_faiss_store") as store,
          patch.object(processor, "compressor") as ranker,
          patch.object(processor, "get_llm") as model):
        store.return_value.similarity_search.return_value = [
            Document(page_content="The blue orchard contains 42 apple trees.")]
        ranker.return_value.compress_documents.side_effect = lambda docs, query: docs
        stream = model.return_value.stream
        stream.return_value = [SimpleNamespace(content=s) for s in ("30 days", " [Page 3] [Page 99]")]
        messages = [{"role": "user", "content": "Explain refunds"},
                    {"role": "ai", "content": "Refunds are available."}]
        result = processor.process_message("What is its deadline?", src, messages)
        prompt = stream.call_args.args[0]
        assert "Explain refunds" in store.return_value.similarity_search.call_args.args[0]
        assert "Refunds are available." in prompt
        assert "[Page 1]" in prompt and "[Page 3]" in prompt
        assert result["pages"] == [3] and "[Page 99]" not in result["content"]
        url = "/api/chat-handler/"
        data = dict(src_id=src, query="refund deadline", stream=True)
        events = [json.loads(line) for line in client.post(url + "chat", data=data).iter_lines()]
        assert events[0] == {"delta": "30 days"} and events[2]["answer"] == result
        saved = client.get(url + "get-chat-history/" + src).json()
        assert saved["messages"][-1] == dict(role="ai", **result)

        def interrupted():
            from fastapi import HTTPException
            yield SimpleNamespace(content="partial")
            raise HTTPException(502, "Interrupted")

        stream.return_value = interrupted()
        events = [json.loads(line) for line in client.post(url + "chat", data=data).iter_lines()]
        assert events[-1] == {"error": "Interrupted"}
        assert client.get(url + "get-chat-history/" + src).json() == saved
        (processor.VECTOR_DB / other / "index.faiss").touch()
        stream.return_value = [SimpleNamespace(content="Compare [D1 Page 1] [D2 Page 1] [D2 Page 9]")]
        result = client.post(url + "chat", data=dict(src_id=src, extra_ids=[other], query="apple shipping")).json()
        assert result["sources"] == [{"src_id": src, "page": 1}, {"src_id": other, "page": 1}]
        assert "[D2 Page 9]" not in result["content"]
        original = processor.VECTOR_DB / src / "original.pdf"
        original.rename(original.with_suffix(".backup"))
        legacy = client.get(url + "get-chat-history/" + src).json()
        assert legacy["text_only"] and legacy["page_count"] == 4
        original.with_suffix(".backup").rename(original)
    print("Offline hybrid retrieval, AI memory and citation checks passed")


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
        pdf.new_page().insert_text((72, 72), "Refund status. Refund forms. Refund requests.")
        pdf.new_page().insert_text((72, 72), "The refund deadline is 30 days.")
        pdf.new_page().insert_text((72, 72), "The shipping deadline is 14 days.")
        pdf_bytes = pdf.tobytes()
        upload = client.post(files + "upload-file", files={"file": ("sample.pdf", pdf_bytes)})
    assert upload.status_code == 200, upload.text
    src = upload.json()["src_id"]
    assert client.post(files + "get-user-old-files").json()[0]["src_id"] == src
    query = dict(query="How many apple trees?", src_id=src)
    answer = client.post(chat + "chat", data=query).json()["content"]
    assert "42 apple trees" in answer and "Page 1" in answer
    source = chat + "source/" + src
    assert "30 days" in client.get(source + "/3").json()["passages"][0]
    assert client.get(source + "/99").status_code == 404

    def ask(question):
        return client.post(chat + "chat", data=dict(query=question, src_id=src)).json()

    assert ask("refund deadline")["pages"][0] == 3
    assert ask("shipping")["pages"] == [4]
    assert ask("What is its deadline?")["pages"][0] == 4
    assert ask("unrelatedword")["pages"] == []
    preview = files + "preview/" + src
    image = client.get(preview + "/3")
    assert image.content.startswith(b"\x89PNG") and image.headers["X-Page-Count"] == "4"
    assert client.get(preview + "/5").status_code == 404
    info = client.get(chat + "overview/" + src).json()
    assert info["page_count"] == 4 and "42 apple" in info["summary"][0]["text"]
    with pymupdf.open() as original, pymupdf.open() as scan:
        page = original.new_page()
        page.insert_text((55, 100), "Shipping deadline is 27 days.", fontsize=27)
        image = scan.new_page()
        image.insert_image(image.rect, stream=page.get_pixmap().tobytes())
        assert not image.get_text().strip()
        scanned = client.post(files + "upload-file", files={"file": ("scan.pdf", scan.tobytes())})
    assert scanned.status_code == 200, scanned.text
    other = scanned.json()["src_id"]
    info = client.get(chat + "overview/" + other).json()
    assert info["ocr_pages"] == [1] and "27 days" in info["summary"][0]["text"]
    data = dict(src_id=src, query="shipping", extra_ids=[other], stream=True)
    combined = json.loads(client.post(chat + "chat", data=data).text)["answer"]
    assert "27 days" in combined["content"] and "14 days" in combined["content"]
    assert combined["sources"] == [{"src_id": src, "page": 4}, {"src_id": other, "page": 1}]
    assert client.get(chat + "get-chat-history/" + src).json()["messages"][-1]["extra_ids"] == [other]
    assert not client.get(chat + "get-chat-history/" + other).json()["messages"]
    print("Automatic summaries, English OCR and multi-PDF search passed")
    check_semantic(src, client, other)
    print("PDF validation, upload and search passed")
    history = chat + "get-chat-history/" + src
    client.get("/logout")
    assert client.get(history).status_code == 401
    assert client.get(source + "/3").status_code == 401
    assert client.get(preview + "/3").status_code == 401
    assert client.post(auth + "login", data=account).status_code == 200
    assert client.get(history).json()["messages"][1]["content"] == answer
    assert client.get(history).json()["messages"][3]["pages"][0] == 3
    second = dict(account, email="second@example.org")
    assert client.post(auth + "register", data=second).status_code == 201
    assert client.post(auth + "login", data=second).status_code == 200
    assert client.get(history).status_code == 404
    assert client.get(source + "/3").status_code == 404
    assert client.get(preview + "/3").status_code == 404
    assert client.post(chat + "chat", data=query).status_code == 404
    assert client.post(files + "get-user-old-files", data={"user_id": 1}).json() == []
    assert client.get(chat + "overview/" + src).status_code == 404
    own = client.post(files + "upload-file", files={"file": ("own.pdf", pdf_bytes)}).json()["src_id"]
    assert client.post(chat + "chat", data=dict(data, src_id=own)).status_code == 404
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
