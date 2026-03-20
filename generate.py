import chromadb
import google.generativeai as genai
import os
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.5-flash")

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection(name="engineering_docs")

user_question = "Why did the team decide to migrate to Kafka? What was wrong with the old system?"

results = collection.query(
    query_texts=[user_question],
    n_results=4)

retrieved_context = "\n\n".join(results['documents'][0])

prompt = f"""
You are a senior engineer helping a new teammate understand the architecture.
Use ONLY the following context to answer the question. If you don't know the answer based on the context, say "I don't know."

Contect:
{retrieved_context}

Question:
{user_question}
"""

print("Thinking...")
response = model.generate_content(prompt)
print("\nFinal answer")
print(response.text)
