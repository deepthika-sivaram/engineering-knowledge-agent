import chromadb

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection(name="engineering_docs")

user_question = "Why did the team decide to migrate to Kafka? What was wrong with the old system?"

results = collection.query(
    query_texts=[user_question],
    n_results=2
    )

print("\n Retrieved Documents:")
for i, chunk in enumerate(results['documents'][0]):
    print(f"\nChunk {i+1}: \n{chunk}")

