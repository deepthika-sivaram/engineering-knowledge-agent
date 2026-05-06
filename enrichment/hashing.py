import hashlib

def content_hash(text: str) -> str:
    '''Generate a hash for the given text content.
    Returns the first 16 hex characters of SHA-256(text)'''
    text_bytes = text.encode('utf-8')
    hash_object = hashlib.sha256(text_bytes)
    hash_hex = hash_object.hexdigest()
    return hash_hex[:16]   # a 16-character hex string

if __name__ == "__main__":
    text = "Hello, World!"
    text_same = "Hello, World!"
    text_different = "Hello, World?"
    text_space = " Hello, World! "
    assert content_hash(text) == content_hash(text_same)
    assert content_hash(text) != content_hash(text_different)
    assert content_hash(text) != content_hash(text_space)
    assert len(content_hash(text)) == 16
    assert len(content_hash("")) == 16
    print("All tests passed.")
