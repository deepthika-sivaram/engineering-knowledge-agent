import chromadb
from llama_index.core import Document

def upsert_chunks(
    chunks: list[Document],
    collection_name: str = "engineering_docs",
    db_path: str = "./chroma_db",
) -> int:
    client = chromadb.PersistentClient(path=db_path)
    collection = client.get_or_create_collection(name=collection_name)

    texts = [chunk.text for chunk in chunks]
    metadatas = [chunk.metadata for chunk in chunks]
    ids = [chunk.metadata["id"] for chunk in chunks]

    collection.upsert(
        documents=texts,
        metadatas=metadatas,
        ids=ids
    )

    return len(chunks)