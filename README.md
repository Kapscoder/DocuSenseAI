# DocuSenseAI

Register an account, sign in, and upload a PDF up to 10 MB locally or 4 MB on Vercel. Local search returns matching passages with page numbers. Select a file in the sidebar to reopen its history.

## Summaries, scans and comparisons

The document summary selects up to four representative excerpts locally, with page links. Older uploads get summaries from their existing text. For new uploads, pages containing images and no selectable text use English OCR locally. Scans can take longer to process. Verify important details in the preview. Re-upload older files to index previously skipped scans.

Upload files individually, open one, then use **Choose documents** to include up to four more. Try searching for "shipping deadline". Local search groups matches by document. AI mode can compare passages across the selected PDFs. Use D1, D2 and the other document numbers shown in the picker to refer to files. Each citation opens its own PDF. History stays with the open document and follow-ups use messages from the same selection.

Local search uses BM25 to rank passages. Try searching for "shipping" and then asking "What is its deadline?" Simple follow-ups use keywords from a recent question in the same document. New answers include page buttons when sources are available. Select a button to read extracted text from that page. Long pages can have overlapping passages. Older saved answers keep their original formatting.

## Reading workspace

Use Preview or a page citation to open the document. Wide screens show the preview beside chat. On smaller screens, close the preview to return to chat. Use the arrows or page number to navigate, + and − to zoom, and Text for selectable passages. Documents uploaded before visual preview was added have text only. Upload them again to create a new document with the original layout. Previous chats stay with the previous upload.

Filter the sidebar by filename and switch between light and dark mode. The browser remembers the theme. AI answers appear as they are generated. Only completed answers are saved. Local searches return all matching excerpts together.

## Windows setup

Run these commands in PowerShell from the project directory with Python 3.13.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_ocr.py
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe main.py
```

Open http://127.0.0.1:8000/register. Stop the server with Ctrl+C. After setup only the last command is needed. Restart after changing settings. The OCR setup downloads and verifies Tesseract's English language model in the virtual environment. Repeat it if you recreate the environment. The smoke test uses this model on a generated scan.

## Local storage and configuration

SQLite creates docusense.sqlite3 at startup. No PostgreSQL credentials or AI key are needed for local search. SQLite starts with its own accounts and history. Existing PostgreSQL data is separate.

The server stores the original PDF, extracted text and optional indexes under vectorDB for each new upload. It stores account information and conversations in the database. Keep these folders and .env private. Use only indexes created by this app. If this directory syncs through OneDrive, original PDFs and other local files may also sync.

Set SECRET_KEY to a random private string for persistent session signing across restarts. If blank, a new signing key is generated on startup. Sessions expire after one hour.

## Optional PostgreSQL

Create a database and apply schema.sql to a new database using psql or pgAdmin. For an existing database, check the columns against schema.sql before switching. The app does not migrate records. Set DB_BACKEND=postgres and configure DB_NAME, DB_USER, DB_PASSWORD, DB_HOST and DB_PORT in .env. Restart the app.

## Optional AI answers

Install `requirements-semantic.txt` for local FAISS/FastEmbed/FlashRank mode. Set SEARCH_MODE=semantic and supply a valid GROQ_API_KEY and GROQ_MODEL in .env. Restart and upload the document again if it was indexed in local mode. The first upload and question require network access to download FastEmbed and FlashRank models. The app combines keyword and vector matches and reranks them locally. Groq receives the question, retrieved text and up to six recent messages from the same document (800 characters each). Only use documents and conversations you are authorized to share. Local mode sends no questions or passages to Groq.

AI page buttons correspond to page labels cited by the model and present in the retrieved passages. Check the page text to verify the claim.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe smoke_test.py
```

The smoke test uses a temporary SQLite database and a generated sample PDF. It checks authentication, upload validation, ranking, follow-ups, citations, saved history and isolation between two accounts. It simulates vector search, reranking and Groq responses. It does not call Groq or PostgreSQL.

## Deploy to Vercel with Neon PostgreSQL

Set these environment variables in Vercel (Production and Preview as appropriate): `DB_BACKEND=postgres`, `DATABASE_URL` (Neon connection URI with TLS), `DOCUMENT_STORAGE=database`, `SEARCH_MODE=rag`, `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`, and a stable random `SECRET_KEY`. Keep secrets outside Git. On first request the app creates missing tables idempotently; existing rows are not deleted or migrated. Use a separate database for DocuSense.

Cloud mode stores PDF bytes, extracted chunks, summaries, user accounts, and chats in PostgreSQL. Retrieval uses BM25 plus live Groq generation with page citations; local semantic mode remains optional and uses FAISS. No filesystem persistence is assumed. Vercel accepts PDFs up to 4 MB; scanned PDF OCR requires locally installed Tesseract data and may be unavailable on Vercel. No MongoDB needed. Use only documents authorized to be sent to Groq.

`python smoke_cloud.py` checks database-backed document storage and ownership using a temporary SQLite database; `python smoke_cloud.py --hosted` exercises the configured hosted database and real Groq with a generated synthetic PDF.
