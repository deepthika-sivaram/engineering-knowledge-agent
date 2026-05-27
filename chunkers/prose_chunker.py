import re
from llama_index.core import Document

def split_by_headers(text) -> list[str]:
    raw = re.split(r"(?=^#{1,6}\s)", text, flags=re.MULTILINE) 
    return [section.strip() for section in raw if section.strip()]

def hard_split(text, max_chars) -> list[str]:
    return [text[i:i+max_chars] for i in range(0, len(text), max_chars)]

def chunk_prose(document: Document, max_chars: int = 2000) -> list[Document]:
    chunks = []
    sections = split_by_headers(document.text)

    for section in sections:
        if len(section) <= max_chars:
            chunks.append(section)
        else:
            for paragraph in section.split("\n\n"):
                if len(paragraph) <= max_chars:
                    chunks.append(paragraph)
                else:
                    chunks.extend(hard_split(paragraph, max_chars))
    
    result = []
    for i, chunk_text in enumerate(chunks):
        new_metadata = document.metadata.copy()
        new_metadata['chunk_index'] = i
        result.append(Document(text=chunk_text, metadata=new_metadata))
    return result


if __name__ == "__main__":

    document1 = Document(text="Hello world.", metadata={"source_type": "test_doc", "source_id": "123"})
    assert len(chunk_prose(document1)) == 1

    document2 = Document(text="## Section X\n"*3, metadata={"source_type": "test_doc", "source_id": "123"})
    assert len(chunk_prose(document2)) == 3

    document3 = Document(text="A"*2500, metadata={"source_type": "test_doc", "source_id": "123"})
    assert len(chunk_prose(document3, max_chars=2000)) > 1

    document4 = Document(text="Section Y\n\n" + "A"*2000 + "\n\nSection Z\n\n" + "B"*2000, metadata={"source_type": "test_doc", "source_id": "123"})
    chunks = chunk_prose(document4, max_chars=2000)
    assert all(len(chunk.text) <= 2000 for chunk in chunks)

    document5 = Document(text="## Section A\n\n" + "A"*2500 + "\n\n## Section B\n\n" + "B"*2500, metadata={"source_type": "test_doc", "source_id": "123"})
    chunks = chunk_prose(document5, max_chars=2000)
    for i, chunk in enumerate(chunks):
        assert chunk.metadata['chunk_index'] == i, f"Chunk index mismatch: expected {i}, got {chunk.metadata['chunk_index']}"
    
    document6 = Document(text="Hello world.", metadata={"source_type": "test_doc", "source_id": "123"})
    chunks = chunk_prose(document6)
    assert len(chunks) == 1
    assert chunks[0].metadata['source_type'] == "test_doc"
    assert chunks[0].metadata['source_id'] == "123"

    document7 = Document(text="Hello world.", metadata={"source_type": "test_doc", "source_id": "123"})
    _ = chunk_prose(document7)
    assert document7.metadata['source_type'] == "test_doc"
    assert document7.metadata['source_id'] == "123"

    with open("data/confluence/architecture_decision_001.md") as f:
        text = f.read()
    doc = Document(text=text, metadata={"source_type": "local_doc", "source_id": "adr_001"})
    result = chunk_prose(doc)
    for c in result:
        print(f"--- chunk {c.metadata['chunk_index']} ({len(c.text)} chars) ---")
        print(c.text[:200])

    print("All tests passed.")

