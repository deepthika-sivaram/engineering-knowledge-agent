# config.py — declares what the pipeline ingests and where it writes.

# --- Sources ---

GITHUB_OWNER = "kambleakash0"
GITHUB_REPO = "event-matcher"
GITHUB_BRANCH = "main"

LOCAL_DOCS_FOLDER = "./data/local_docs"

# --- Storage ---

CHROMA_DB_PATH = "./chroma_db"
CHROMA_COLLECTION = "engineering_docs"

# --- Chunking ---

PROSE_MAX_CHARS = 2000
CODE_MAX_CHARS = 1500