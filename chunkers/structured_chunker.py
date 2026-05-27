from llama_index.core import Document


def chunk_structured(document: Document, max_chars: int = 1500) -> list[Document]:
    new_metadata = document.metadata.copy()
    new_metadata['chunk_index'] = 0
    return [Document(text=document.text, metadata=new_metadata)]

if __name__ == "__main__":
    document = Document(text="Hello world.", metadata={"source_type": "test_doc", "source_id": "123"})
    result = chunk_structured(document)
    assert len(result) == 1
    assert result[0].text == "Hello world."
    assert result[0].metadata["chunk_index"] == 0
    result[0].metadata["new_field"] = "test_value"
    assert "new_field" not in document.metadata
    print("All tests passed.")