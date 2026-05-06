import os
from pathlib import Path
from llama_index.core import SimpleDirectoryReader, Document

def extract_local_documents(folder_path: str = "./data/local_docs") -> list[Document]:
    """
    Crawls a local folder and extracts text from PDFs, Word Docs, and Text files.
    """
    print(f"Scanning for local documents in {folder_path}...")
    
    # If the folder doesn't exist or is empty, just return an empty list
    if not os.path.exists(folder_path) or not os.listdir(folder_path):
        print("No local documents found to parse.")
        return []

    # Tell LlamaIndex to ignore images for now! (We will handle those next with Gemini Vision)
    reader = SimpleDirectoryReader(
        input_dir=folder_path,
        required_exts=[".pdf", ".docx", ".txt", ".md"], 
        recursive=True
    )
    
    documents = reader.load_data()
    base = Path(folder_path).resolve()
    
    # Enrich the metadata just like we did for GitHub
    for doc in documents:
        doc.metadata["source_type"] = "local_doc"
        file_path = Path(doc.metadata.get("file_path"))
        relative = file_path.relative_to(base)
        no_ext = relative.with_suffix("")
        parts = no_ext.parts
        doc.metadata["source_id"] = "_".join(parts)
        doc.metadata["title"] = Path(doc.metadata.get("file_name")).stem
        doc.metadata["url"] = f"file://{doc.metadata.get('file_path')}"
        doc.metadata["date"] = doc.metadata.get("last_modified_date")
        
    return documents

# --- Testing ---
if __name__ == "__main__":
    docs = extract_local_documents()
    print(docs[0].metadata)
    print(f"\nSUCCESS! Local Extractor generated {len(docs)} documents.")
