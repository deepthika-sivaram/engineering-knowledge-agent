import re
from pathlib import Path
from llama_index.core import Document
from llama_index.core.node_parser import CodeSplitter

LANGUAGE_BY_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".html": "html",
    ".css": "css",
    ".json": "json",
}

PYTHON_PATTERNS = [
    (re.compile(r"^def\s+(\w+)", re.MULTILINE), "function"),
    (re.compile(r"^class\s+(\w+)", re.MULTILINE), "class"),
]

JS_PATTERNS = [
    (re.compile(r"^function\s+(\w+)", re.MULTILINE), "function"),
    (re.compile(r"^class\s+(\w+)", re.MULTILINE), "class"),
    (re.compile(r"^const\s+(\w+)\s*=\s*\(", re.MULTILINE), "function"),
    (re.compile(r"^export\s+(?:default\s+)?function\s+(\w+)", re.MULTILINE), "function"),
]

PATTERNS_BY_LANG = {
    "python": PYTHON_PATTERNS,
    "javascript": JS_PATTERNS,
    "typescript": JS_PATTERNS,
    "tsx": JS_PATTERNS,
}

def extract_symbol(chunk_text:str, language:str) -> tuple[str, str]:
    for pattern, kind in PATTERNS_BY_LANG.get(language, []):
        match = pattern.search(chunk_text)
        if match:
            return match.group(1), kind
    return "", "__module_chunk__"

def build_header(file_path:str, repo: str, module: str, symbol_name: str, kind: str)-> str:
    if symbol_name:
        symbol_line = f"# Symbol: {symbol_name} ({kind})\n"
    else:
        symbol_line = f"# Kind: {kind}\n"
    return (
        f"# File: {file_path}\n"
        f"# Repo: {repo}\n"
        f"# Module: {module}\n"
        f"{symbol_line}\n"
    )

def chunk_code(document: Document, max_chars: int = 1500) -> list[Document]:
    file_path = document.metadata["file_path"]
    repo = document.metadata["repo"]

    file_ext = Path(file_path).suffix

    if file_ext not in LANGUAGE_BY_EXT:
        raise ValueError(f"Unsupported file type: {file_ext}")

    language = LANGUAGE_BY_EXT[file_ext]
    
    module_name = Path(file_path).parent.name
    
    splitter = CodeSplitter(
        language=language,
        chunk_lines=40,
        chunk_lines_overlap=15,
        max_chars=max_chars,
    )
    chunks = splitter.get_nodes_from_documents([document])

    result = []
    for i, chunk in enumerate(chunks):
        symbol_name, kind = extract_symbol(chunk.text, language)
        header = build_header(file_path, repo, module_name, symbol_name, kind)
        chunk.text = header + chunk.text

        new_metadata = chunk.metadata.copy()
        new_metadata["chunk_index"] = i
        new_metadata["symbol_name"] = symbol_name
        new_metadata["chunk_kind"] = kind

        result.append(Document(text=chunk.text, metadata=new_metadata))
    
    return result
    
if __name__ == "__main__":
    assert extract_symbol("def login(user, password):\n    return True", "python") == ("login", "function")
    assert extract_symbol("class UserSession:\n    pass", "python") == ("UserSession", "class")
    assert extract_symbol("import os\nimport json", "python") == ("", "__module_chunk__")
    assert extract_symbol("function myFunc() { return 1; }", "javascript") == ("myFunc", "function")
    assert extract_symbol("<div>hello</div>", "html") == ("", "__module_chunk__")

    header1 = build_header(
        file_path="src/handler.py",
        repo="owner/repo",
        module="src",
        symbol_name="login",
        kind="function",
    )
    assert header1 == (
        "# File: src/handler.py\n"
        "# Repo: owner/repo\n"
        "# Module: src\n"
        "# Symbol: login (function)\n\n"
    )

    header2 = build_header(
        file_path="public/index.html",
        repo="owner/repo",
        module="public",
        symbol_name="",
        kind="__module_chunk__",
    )
    assert header2 == (
        "# File: public/index.html\n"
        "# Repo: owner/repo\n"
        "# Module: public\n"
        "# Kind: __module_chunk__\n\n"
    )

    with open("enrichment/ids.py") as f:
        text = f.read()
    
    doc = Document(
        text=text,
        metadata={
            "source_type": "github_code",
            "source_id": "enrichment/ids.py",
            "file_path": "enrichment/ids.py",
            "repo": "myname/engineering-knowledge-agent",
        },
    )
    
    result = chunk_code(doc)
    assert len(result) > 0

    for i, chunk in enumerate(result):
        assert chunk.text.startswith("# File:")
        assert chunk.metadata["chunk_index"] == i


    text1= f"def my_func():\n    pass"
    doc1 = Document(
        text=text1,
        metadata={
            "source_type": "github_code",
            "source_id": "test.py",
            "file_path": "test.py",
            "repo": "owner/repo",
        },
    )
    result = chunk_code(doc1, max_chars=50)
    assert result[0].metadata["symbol_name"] == "my_func"
    assert result[0].metadata["chunk_kind"] == "function"
    assert result[0].metadata["source_type"] == "github_code"
    result[0].metadata["new_field"] = "test_value"
    assert "new_field" not in doc1.metadata

    try:
        text2 = "int main() { return 0; }"
        doc2 = Document(
            text=text2,
            metadata={
                "source_type": "github_code",
                "source_id": "data.cpp",
                "file_path": "data.cpp",
                "repo": "owner/repo",
            },
        )
        result = chunk_code(doc2, max_chars=50)
        assert False, "Expected ValueError for unsupported file type"
    except ValueError as e:
        pass
    
    text3="<div>hi</div>"
    doc3 = Document(
        text=text3,
        metadata={
            "source_type": "github_code",
            "source_id": "index.html",
            "file_path": "index.html",
            "repo": "owner/repo",
        },
    )
    result = chunk_code(doc3, max_chars=50)
    assert result[0].metadata["chunk_kind"] == "__module_chunk__"

    print("All tests passed!")
    