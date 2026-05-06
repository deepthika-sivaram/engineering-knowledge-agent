import chromadb

client = chromadb.PersistentClient(path="./chroma_db_v2") # Make sure to point to our new v2 DB!
collection = client.get_or_create_collection(name="engineering_docs")

user_question = "Why did we decide to migrate to Kafka?"

# 1. First, let's pretend we only want to search SLACK to see what people were saying
print("\n--- Searching SLACK Only ---")
slack_results = collection.query(
    query_texts=[user_question],
    n_results=1,
    where={"source_type": "slack"} # This is the magic!
)
for doc, meta in zip(slack_results["documents"][0], slack_results["metadatas"][0]):
    print(f"[{meta['date']}] {meta['channel']}:\n{doc}\n")


# 2. Now let's pretend we only want to search GITHUB PRs
print("\n--- Searching GITHUB Only ---")
github_results = collection.query(
    query_texts=[user_question],
    n_results=1,
    where={"source_type": "github"}
)
for doc, meta in zip(github_results["documents"][0], github_results["metadatas"][0]):
    print(f"[Author: {meta['author']}]\n{doc}\n")

