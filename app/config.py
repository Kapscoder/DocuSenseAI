from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)
DATA = Path(os.getenv("DOCUSENSE_DATA", ROOT))
SEARCH_MODE = os.getenv("SEARCH_MODE", "local")
if SEARCH_MODE not in ("local", "semantic"):
    raise ValueError("SEARCH_MODE must be local or semantic")
