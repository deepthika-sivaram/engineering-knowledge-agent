def build_chunk_id(metadata: dict) -> str:
    '''Build a unique chunk ID based on the source type and relevant metadata fields.'''
    source_type = metadata['source_type']
    match source_type:
        case 'github_pr' | 'github_issue':
            return f"{source_type}_{metadata['source_id']}_chunk_{metadata['chunk_index']}"
        case 'github_code':
            chunk_id = f"{source_type}_{metadata['file_path']}"
            if not metadata.get('symbol_name'):
                chunk_id += f"_{metadata['chunk_kind']}"
            else:
                if metadata.get('class_name'):
                    chunk_id += f"_{metadata['class_name']}.{metadata['symbol_name']}"
                else:
                    chunk_id += f"_{metadata['symbol_name']}"
            if metadata.get('chunk_index'):
                chunk_id += f"_part{metadata['chunk_index']}"
            return chunk_id
        case 'github_commit':
            return f"{source_type}_{metadata['sha']}"
        case 'local_doc':
            return f"{source_type}_{metadata['source_id']}_chunk_{metadata['chunk_index']}"
        case _:
            raise ValueError(f"Unsupported source_type: {source_type}")


if __name__ == "__main__":
    pr_metadata = {"source_type": "github_pr", "source_id": "1847", "chunk_index": 3}
    assert build_chunk_id(pr_metadata) == "github_pr_1847_chunk_3"

    commit_metadata = {"source_type": "github_commit", "sha": "a1b2c3d"}
    assert build_chunk_id(commit_metadata) == "github_commit_a1b2c3d"

    code_no_symbolname_metadata = {"source_type": "github_code", "file_path": "src/retry/handler.py", "chunk_kind": "__module_header__"}
    assert build_chunk_id(code_no_symbolname_metadata) == "github_code_src/retry/handler.py___module_header__"

    code_no_symbolname_metadata_with_part = {"source_type": "github_code", "file_path": "src/retry/handler.py", "chunk_kind": "__module_header__", "chunk_index": 1}
    assert build_chunk_id(code_no_symbolname_metadata_with_part) == "github_code_src/retry/handler.py___module_header___part1"

    code_metadata = {"source_type": "github_code", "file_path": "src/retry/handler.py", "symbol_name": "retry_webhook"}
    assert build_chunk_id(code_metadata) == "github_code_src/retry/handler.py_retry_webhook"

    code_class_metadata = {"source_type": "github_code", "file_path": "src/retry/handler.py", "symbol_name": "retry_webhook", "class_name": "RetryHandler"}
    assert build_chunk_id(code_class_metadata) == "github_code_src/retry/handler.py_RetryHandler.retry_webhook"

    code_part_metadata = {"source_type": "github_code", "file_path": "src/retry/handler.py", "symbol_name": "retry_webhook", "chunk_index": 2}
    assert build_chunk_id(code_part_metadata) == "github_code_src/retry/handler.py_retry_webhook_part2"

    try:
        invalid_metadata = {"source_type": "slack_message", "source_id": "12345", "chunk_index": 1}
        build_chunk_id(invalid_metadata)
        assert False, "Expected ValueError for unsupported source_type"
    except ValueError as e:
        assert str(e) == "Unsupported source_type: slack_message"
    
    print("All tests passed.")