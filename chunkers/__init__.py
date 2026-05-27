from llama_index.core import Document
from .code_chunker import chunk_code
from .structured_chunker import chunk_structured
from .prose_chunker import chunk_prose

CHUNKERS = {
    "github_code": chunk_code,
    "github_pr": chunk_prose,
    "github_issue": chunk_prose,
    "github_commit": chunk_structured,
    "local_doc": chunk_prose,
}

def chunk(document: Document) -> list[Document]:
    source_type = document.metadata["source_type"]
    chunker = CHUNKERS.get(source_type)
    if chunker is None:
        raise ValueError(f"No chunker registered for source_type: {source_type}")
    return chunker(document)