# 🧠 Engineering Knowledge Agent (Phase 1)

A Retrieval-Augmented Generation (RAG) system designed to act as the institutional memory for an engineering organization. It ingests architectural decisions, documentation, and past incidents so new engineers can ask: *"Why was this built this way?"* and get grounded, cited answers.

This repository tracks the incremental build of the agent from a basic RAG pipeline to a multi-source_type, agentic knowledge graph.

---

## 🏗️ Phase 1 Architecture: Basic RAG

We have implemented the core engine of the system using purely local vector search and the free Gemini API.

### The Pipeline
1. **Ingestion Layer (`ingest.py`)**
   - Reads unstructured Markdown files (representing architectural docs).
   - Splits the raw text into semantic **chunks** (paragraph-level).
   - Converts chunks into numerical mathematical representations (**embeddings**) using local models.
   - Stores the embeddings and the raw text in a **ChromaDB** local vector database.

2. **Retrieval Layer (`retrieve.py`)** 
   - Takes a user's question and converts it into an embedding.
   - Performs a mathematical similarity search inside ChromaDB to find the 4 most relevant chunks of text.

3. **Generation & Orchestration (`app.py`, `generate.py`)**
   - Injects the retrieved chunks directly into a prompt as `Context`.
   - Forces the LLM (Gemini 2.5 Flash) to generate a response using *only* the retrieved context, preventing hallucination.
   - Wraps the entire flow inside a **Streamlit** interactive chat application.

---

## 🛠️ Tech Stack (Phase 1)
- **Language**: Python 3.11+
- **Database**: ChromaDB (Embedded local vector store)
- **Embeddings**: Sentence-Transformers (under the hood by Chroma)
- **LLM**: Google Gemini (`google-generativeai`)
- **Frontend**: Streamlit
- **Env Management**: `python-dotenv`

---

## 🚀 How to Run

### 1. Setup Environment
```bash
# Create a virtual environment
python -m venv .venv
source_type .venv/bin/activate  # On Windows use: .venv\Scripts\activate

# Install dependencies
pip install chromadb google-generativeai streamlit python-dotenv
```

### 2. Configure API Keys
Create a `.env` file in the root directory and add your Google AI Studio API Key:
```env
GEMINI_API_KEY=your_key_here
```

### 3. Ingest Data
Before you can chat, you must load the initial data into the vector database. Put your sample markdown files inside `data/sample_docs/` and run:
```bash
python ingest.py
```
*(You will see a new `chroma_db/` directory created in your project root.)*

### 4. Start the Application
Run the Streamlit frontend to interact with the LLM. 
```bash
python -m streamlit run app.py
```
This will open a browser window at `http://localhost:8501`.

---

## 📚 What's Next (Phase 2)
Phase 1 proved the core engine works. Phase 2 will focus on:
- **Metadata Tagging**: Tagging chunks with `author`, `date`, and `source_type` (Slack, Confluence, Jira, GitHub).
- **source_type Citations**: Modifying the UI to explicitly cite *where* the agent found the answer (e.g., `[source_type: ADR-001]`).
- **Staleness Warnings**: Flagging architectural decisions that are more than 2 years old as potentially outdated.
