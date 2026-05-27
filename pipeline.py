
from llama_index.core import Document

from config import (
    GITHUB_OWNER,
    GITHUB_REPO,
    GITHUB_BRANCH,
    LOCAL_DOCS_FOLDER,
    CHROMA_DB_PATH,
    CHROMA_COLLECTION,
    PROSE_MAX_CHARS,
    CODE_MAX_CHARS)
from extractors.github_extractor import (
    extract_github_prs_and_issues,
    extract_github_code,
    extract_github_commits,
)
from extractors.local_file_extractor import extract_local_documents
from chunkers import chunk
from enrichment.hashing import content_hash
from enrichment.ids import build_chunk_id
from enrichment.normalize import to_iso_date
from storage.chroma_writer import upsert_chunks


def enrich_chunks(chunks: list[Document]) -> list[Document]:
    for c in chunks:
        c.metadata["content_hash"] = content_hash(c.text)
        if "date" in c.metadata:
            try:
                c.metadata["date"] = to_iso_date(c.metadata["date"])
            except (ValueError, TypeError) as e:
                print(f"Skipped date normalization for chunk: {e}")
        c.metadata["id"] = build_chunk_id(c.metadata)
    return chunks

def process_source(name: str, documents: list[Document]) -> None:
    print(f"[{name}] extracted {len(documents)} documents")
    skipped = 0
    all_chunks = []
    for doc in documents:
        try:
            doc_chunks = chunk(doc)
            all_chunks.extend(doc_chunks)
        except Exception as e:
            print(f"  Skipped document {doc.metadata.get('source_id', 'unknown')} due to chunking error: {e}")
            skipped += 1
            
    print(f"[{name}] document chunked into {len(all_chunks)} chunks (Skipped {skipped})")

    if not all_chunks:
        print(f"[{name}] has no chunks to write, skipping enrichment")
        return
    
    enriched_chunks = enrich_chunks(all_chunks)
    print(f"[{name}] enriched {len(enriched_chunks)} chunks.")

    n_written = upsert_chunks(enriched_chunks, collection_name=CHROMA_COLLECTION, db_path=CHROMA_DB_PATH)
    print(f"[{name}] wrote {n_written} chunks")


def main():

    docs = extract_github_code(GITHUB_OWNER, GITHUB_REPO, GITHUB_BRANCH)
    process_source("github_code", docs)

    docs = extract_github_prs_and_issues(GITHUB_OWNER, GITHUB_REPO)
    process_source("github_prs_issues", docs)

    docs = extract_github_commits(GITHUB_OWNER, GITHUB_REPO)
    process_source("github_commits", docs)

    docs = extract_local_documents(LOCAL_DOCS_FOLDER)
    process_source("local_docs", docs)

    print("Pipeline completed.")

if __name__ == "__main__":
    main()