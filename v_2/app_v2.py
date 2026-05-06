import streamlit as st
import chromadb
import google.generativeai as genai
import os
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.5-flash")

client = chromadb.PersistentClient(path="./chroma_db_v2")
collection = client.get_or_create_collection(name="engineering_docs")

st.title("🧠 Engineering Knowledge Agent v2")

# --- NEW: Sidebar Filters ---
st.sidebar.header("Search Filters")
search_slack = st.sidebar.checkbox("Include Slack", value=True)
search_github = st.sidebar.checkbox("Include GitHub", value=True)
search_confluence = st.sidebar.checkbox("Include Confluence", value=True)

# Build the metadata filter based on checkboxes
# ChromaDB lets us use an "$in" operator to search multiple sources at once!
allowed_sources = []
if search_slack: allowed_sources.append("slack")
if search_github: allowed_sources.append("github")
if search_confluence: allowed_sources.append("confluence")


# --- Chat Interface ---
user_question = st.chat_input("Ask a question...")

if user_question:
    with st.chat_message("user"):
        st.write(user_question)

    with st.chat_message("assistant"):
        st.write("Searching documents...")
        
        # 1. Retrieve with Metadata Filtering
        if len(allowed_sources) > 0:
            results = collection.query(
                query_texts=[user_question],
                n_results=3,
                where={"source_type": {"$in": allowed_sources}}
            )
        else:
            st.error("Please select at least one source_type to search!")
            st.stop()

        # 2. Build Context AND Citations
        retrieved_context = ""
        citations = []
        
        for doc, meta in zip(results['documents'][0], results['metadatas'][0]):
            retrieved_context += f"\n\n{doc}"
            
            # Create a nice looking citation based on the source_type type
            if meta["source_type"] == "slack":
                citations.append(f"💬 Slack ({meta['channel']}) on {meta['date']}")
            elif meta["source_type"] == "github":
                citations.append(f"🐙 GitHub (PR by {meta['author']}) on {meta['date']}")
            elif meta["source_type"] == "confluence":
                citations.append(f"📄 Confluence ({meta['title']})")

        # 3. Prompt the LLM
        prompt = f"""
        You are a senior engineer answering questions based ONLY on the provided context.
        Context:
        {retrieved_context}

        Question:
        {user_question}
        """

        response = model.generate_content(prompt)
        
        # 4. Display the Answer AND the Citations!
        st.write(response.text)
        
        st.markdown("---") # Draw a line
        st.markdown("**Sources Used:**")
        for citation in set(citations): # 'set' removes duplicates
            st.caption(f"- {citation}")

