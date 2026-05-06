import streamlit as st
import chromadb
import google.generativeai as genai
import os
from dotenv import load_dotenv

# --- 1. Setup ---
load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.5-flash")

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection(name="engineering_docs")

# --- 2. UI App Header ---
st.title("🧠 Engineering Knowledge Agent")
st.markdown("Ask anything about our architecture decisions, codebase, or past incidents.")

# --- 3. Chat Interface ---
# This creates a text box at the bottom of the screen
user_question = st.chat_input("Ask a question about the architecture...")

# If the user typed a question and hit Enter...
if user_question:
    # Show the user's question on the screen
    with st.chat_message("user"):
        st.write(user_question)

    # Show the AI thinking
    with st.chat_message("assistant"):
        st.write("Let me check the engineering docs...")
        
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

        response = model.generate_content(prompt)
        
        st.write(response.text)

