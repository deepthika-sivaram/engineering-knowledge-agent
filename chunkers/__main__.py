from llama_index.core import Document
from chunkers import chunk

document = Document(
    text="def login(user, password):\n    return True",
    metadata={"source_type": "github_code", "source_id": "123", "file_path": "src/handler.py", "repo": "owner/repo", "module_name": "src"},
)
chunks = chunk(document)
assert len(chunks) >= 1

document = Document(
    text="This is a test document. It should be chunked into smaller pieces.",
    metadata={"source_type": "github_pr", "source_id": "456", "file_path": "src/document.py", "repo": "owner/repo", "module_name": "src"}
)
chunks = chunk(document)
assert isinstance(chunks, list)
for c in chunks:
    assert isinstance(c, Document)

document = Document(
    text="This is a commit message. It should not be chunked.",
    metadata={"source_type": "github_commit", "source_id": "789", "file_path": "src/commit.py", "repo": "owner/repo", "module_name": "src"}
)
chunks = chunk(document)
assert len(chunks) == 1

document = Document(
    text="This is a local document. It should be chunked like prose.",
    metadata={"source_type": "video", "source_id": "abc", "file_path": "src/video.py", "repo": "owner/repo", "module_name": "src"}
)
try:
    chunks = chunk(document)
    assert False, "Expected ValueError for unknown source_type"
except ValueError as e:
    pass
print("All tests passed.")