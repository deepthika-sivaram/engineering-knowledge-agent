import json
import chromadb

# --- 1. The Adapters ---

def load_github_pr(filepath):
    """
    Reads a JSON file representing a GitHub PR.
    Returns the chunk's text and its metadata.
    """
    with open(filepath, "r") as file:
        data = json.load(file) # Converts the JSON file into a Python dictionary!
        
    # We want the LLM to read a nicely formatted string, not raw JSON
    text_content = f"PR #{data['pr_number']}: {data['title']}\n\n{data['body']}"
    
    # We create a dictionary of tags that ChromaDB uses for filtering
    metadata = {
        "source_type": "github",
        "author": data["author"],
        "date": data["date"],
        "repo": data["repo"]
    }
    
    return [text_content], [metadata]


def load_slack_thread(filepath):
    """
    Reads a JSON file representing a Slack thread.
    Returns the chunk's text and its metadata.
    """
    # TODO: Open the JSON file and load the data like I did above
    with open(filepath, "r") as file:
        data = json.load(file)
    
    # TODO: Build a text_content string. 
    # (Hint: You might need to loop over data["thread"] to combine the messages together!)
    text_content = f"Slack Channel #{data['channel']}:"
    for message in data["thread"]:
        text_content += f"\n{message['user']}: {message['text']}"
    
    # TODO: Create a metadata dictionary with "source_type", "date", and "channel"
    metadata = {
        "source_type": "slack",
        "participants": ", ".join(data["participants"]),
        "date": data["date"],
        "channel": data["channel"]
    }
    
    # return [text_content], [metadata]
    return [text_content], [metadata]

def load_confluence_doc(filepath):
    """
    Reads a JSON file representing a Confluence doc.
    Returns the chunk's text and its metadata.
    """
    file = open(filepath, "r")
    content = file.read()
    content_chunks = content.split("\n\n")
    
    # TODO: Build a text_content string. 
    # (Hint: You might need to loop over data["thread"] to combine the messages together!)
    chunks = []
    metadata = []
    chunk_id = []
    
    for i, chunk in enumerate(content_chunks):
        if chunk.strip() == "":
            continue
            
        chunks.append(chunk)
        chunk_id.append(f"adr_001_chunk_{i}")
        
        # Every chunk gets its own metadata dictionary attached to it!
        metadata.append({
            "source_type": "confluence",
            "title": "Architecture Decision 001" 
        })
    
    # return [text_content], [metadata]
    return chunks, metadata, chunk_id


# --- 2. Testing the output ---
if __name__ == "__main__":
    # Test the GitHub adapter
    gh_chunks, gh_metadata = load_github_pr("./data/github/pr_1847.json")
    print("--- GitHub Chunk ---")
    print(gh_chunks[0])
    print(gh_metadata[0])
    
    # TODO: Test the Slack adapter once you write it!
    slack_chunks, slack_metadata = load_slack_thread("./data/slack/thread_002.json")
    print("\n--- Slack Chunk ---")
    print(slack_chunks[0])
    print(slack_metadata[0])

    confluence_chunks, confluence_metadata = load_confluence_doc("./data/confluence/architecture_decision_001.md")
    print("\n--- Confluence Chunk ---")
    print(confluence_chunks[0])
    print(confluence_metadata[0])
