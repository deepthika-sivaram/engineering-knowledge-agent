import chromadb
from config import CHROMA_DB_PATH, CHROMA_COLLECTION

client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
collection = client.get_collection(CHROMA_COLLECTION)

print(f"Total chunks: {collection.count()}")
print(f"Expected: 1702 (773 + 21 + 15 + 893)")
print()
print("Sample chunks:")
sample = collection.peek(3)
for i, (chunk_id, text, metadata) in enumerate(zip(sample['ids'], sample['documents'], sample['metadatas'])):
    print(f"--- Chunk {i+1} ---")
    print(f"ID: {chunk_id}")
    print(f"Source type: {metadata.get('source_type')}")
    print(f"File path: {metadata.get('file_path', 'N/A')}")
    print(f"Text preview: {text[:200]}...")
    print()