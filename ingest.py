import chromadb

# Initialize Chroma database
client = chromadb.PersistentClient(path="./chroma_db")

# Create a collection
collection = client.get_or_create_collection(name="engineering_docs")

file = open("./data/sample_docs/architecture_decision_001.md", "r")
content = file.read()
contents = content.split("\n\n")

# Prepare chunks
documents = []
ids = [] # unique id for each document/chunk

for i, chunk in enumerate(contents):
    if chunk.strip() == "":
        continue
    documents.append(chunk.strip())
    ids.append(f"adr_001_chunk_{i}")

# Add to chroma
collection.add(documents=documents, ids=ids)

print(f"Successfully added {len(documents)} chunks to the ChromaDB!")
        
