import chromadb
from v2.ingest_v2 import load_github_pr, load_slack_thread, load_confluence_doc

# 1. Initialize a FRESH database
client = chromadb.PersistentClient(path="./chroma_db_v2")
collection = client.get_or_create_collection(name="engineering_docs")

# 2. Add your GitHub PR
gh_chunks, gh_metadata = load_github_pr("./data/github/pr_1847.json")

# We only have 1 chunk for GitHub, so we just give it ID #1
collection.add(
    documents=gh_chunks,
    metadatas=gh_metadata, # THIS IS NEW! We are passing metadata!
    ids=["github_pr_1847_chunk_1"]
)

# TODO: Add your Slack Thread using load_slack_thread()
# (Hint: It also only returns 1 chunk, so you can give it an ID like "slack_thread_002_chunk_1")
slack_chunks, slack_metadata = load_slack_thread("./data/slack/thread_002.json")
collection.add(
    documents=slack_chunks,
    metadatas=slack_metadata,
    ids=["slack_thread_002_chunk_1"]
)

# TODO: Add your Confluence Doc using load_confluence_doc()
# (Hint: Confluence returns MULTIPLE chunks! You will need a loop or list comprehension 
# to create unique IDs for them, exactly like what you did in Phase 1!)
confluence_chunks, confluence_metadata, confluence_ids = load_confluence_doc("./data/confluence/architecture_decision_001.md")  
collection.add(
    documents=confluence_chunks,
    metadatas=confluence_metadata,
    ids=confluence_ids
)
