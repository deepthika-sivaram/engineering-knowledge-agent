import chromadb
import google.generativeai as genai
import os
from dotenv import load_dotenv
from config import CHROMA_DB_PATH, CHROMA_COLLECTION

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
collection = client.get_collection(CHROMA_COLLECTION)

model = genai.GenerativeModel("gemini-3.5-flash")


def format_chunks(retrieved: dict) -> str:
    chunks = []
    documents = retrieved['documents'][0]
    metadatas = retrieved['metadatas'][0]
    for index, (document, metadata) in enumerate(zip(documents, metadatas), start=1):
        source_type = metadata.get('source_type')
        identifier = metadata.get("title") or metadata.get("file_path") or "no-identifier"
        date = metadata.get("date", "no-date")
        chunks.append(f"[{index}] ({source_type} | {identifier} | {date})\n{document}")
    return "\n\n".join(chunks)


def build_prompt(context: str, question: str) -> str:
    return f"""You are an engineering knowledge assistant. Answer the user's question using
ONLY the context provided below.

Each context chunk is numbered [1], [2], etc. Cite the chunk number(s) you
used for every claim, e.g. "according to [2]" or "this is handled in [3][5]".
Cite every claim.

If the context does not contain enough information to answer the question,
respond exactly with: "I don't know based on the available context."

Context:
{context}

Question: {question}

Answer:
"""

def call_gemini(prompt: str) -> str:
    return model.generate_content(prompt).text

def query(question: str, k: int = 5) -> dict:
    retrieved = collection.query(query_texts=[question], n_results=k, where={"source_type": {"$ne": "local_doc"}})
    context = format_chunks(retrieved)
    prompt = build_prompt(context, question)
    answer = call_gemini(prompt)
    sources = [
        {
            "rank": i + 1,
            "source_type": meta.get("source_type"),
            "title": meta.get("title") or meta.get("file_path"),
            "url": meta.get("url"),
            "date": meta.get("date"),
        }
        for i, meta in enumerate(retrieved["metadatas"][0])
    ]
    return { "answer": answer, "question": question, "sources": sources, "retrieved_chunks": retrieved }


if __name__ == "__main__":
    fake_retrieved = {
        "documents": [["def login():\n    pass", "PR text here"]],
        "metadatas": [[
            {"source_type": "github_code", "file_path": "src/auth.py", "date": "2024-01-01"},
            {"source_type": "github_pr", "title": "Add login flow", "date": "2024-02-15"},
        ]],
    }
    print(format_chunks(fake_retrieved))
    p = build_prompt("[1] (test · some_file.py · 2024-01-01)\nsome code here", "what does this do?")
    print(p)
    r = collection.query(query_texts=["How does the matching logic work?"], n_results=5, where={"source_type": {"$ne": "local_doc"}})
    for i, doc in enumerate(r['documents'][0][:2], start=1):
         print(f"\n========== CHUNK {i} (length: {len(doc)} chars) ==========")
         print(doc)
         print("====================================")
    context = format_chunks(r)
    prompt = build_prompt(context, "How does the matching logic work?")
    # answer = call_gemini(prompt)
    # print(answer)
    result = query("how does the matching logic work?")
    print(result["answer"])
    print("---")
    for s in result["sources"]:
        print(f"[{s['rank']}] {s['source_type']} — {s['title']} ({s['date']})")