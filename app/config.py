from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)
DATA = Path(os.getenv("DOCUSENSE_DATA", ROOT))
SEARCH_MODE = os.getenv("SEARCH_MODE", "local")
ON_VERCEL = os.getenv("VERCEL") == "1"
DB_BACKEND = os.getenv("DB_BACKEND", "postgres" if ON_VERCEL else "sqlite")
DOCUMENT_STORAGE = os.getenv("DOCUMENT_STORAGE", "database" if DB_BACKEND == "postgres" else "filesystem")
if SEARCH_MODE not in ("local", "semantic", "rag"):
    raise ValueError("SEARCH_MODE must be local, semantic or rag")
if DOCUMENT_STORAGE not in ("database", "filesystem"):
    raise ValueError("DOCUMENT_STORAGE must be database or filesystem")
if DOCUMENT_STORAGE == "database" and SEARCH_MODE == "semantic":
    raise ValueError("Use SEARCH_MODE=rag with database storage; semantic requires local FAISS indexes")
if ON_VERCEL and (DB_BACKEND != "postgres" or DOCUMENT_STORAGE != "database"):
    raise ValueError("Vercel requires PostgreSQL and database document storage")
