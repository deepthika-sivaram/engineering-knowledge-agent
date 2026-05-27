import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from llama_index.readers.github import GithubRepositoryReader, GithubClient
from llama_index.core import Document

load_dotenv()

# --- 1. The Sub-Functions ---

def extract_github_code(owner: str, repo: str, branch: str = "main") -> list[Document]:
    # print(f"Downloading codebase files from {owner}/{repo}...")
    github_client = GithubClient(github_token=os.getenv("GITHUB_TOKEN"))
    reader = GithubRepositoryReader(github_client=github_client, owner=owner, repo=repo, use_parser=False, verbose=False)
    
    all_documents = reader.load_data(branch=branch)
    
    # Filter for text files only
    allowed_extensions = [".py", ".md", ".js", ".ts", ".html", ".css", ".json", ".jsx", ".tsx"]
    filtered_docs = []
    
    for doc in all_documents:
        filepath = doc.metadata.get("file_path", "")

        if not any(filepath.endswith(ext) for ext in allowed_extensions):
            continue

        # Add a custom metadata tag so the DB knows it's a static file
        doc.metadata["source_type"] = "github_code" 
        doc.metadata["source_id"] = filepath
        doc.metadata["url"] = f"https://github.com/{owner}/{repo}/blob/{branch}/{filepath}"
        doc.metadata["repo"] = f"{owner}/{repo}"
        doc.metadata["title"] = Path(doc.metadata.get("file_name")).stem 

        filtered_docs.append(doc)
            
    return filtered_docs

def extract_github_prs_and_issues(owner: str, repo: str) -> list[Document]:
    # print(f"Fetching PRs and Issues from {owner}/{repo}...")
    token = os.getenv("GITHUB_TOKEN")
    headers = {"Authorization": f"token {token}"} if token else {}
    
    url = f"https://api.github.com/repos/{owner}/{repo}/issues?state=all&per_page=15"
    response = requests.get(url, headers=headers)
    # print(f"  HTTP {response.status_code} — {len(response.json()) if response.status_code == 200 else response.text[:200]}")
    documents = []
    if response.status_code == 200:
        for item in response.json():
            body = item.get('body') or "No description provided."
            is_pr = "pull_request" in item
            
            text_content = f"{'PR' if is_pr else 'Issue'}: {item['title']}\nStatus: {item['state']}\nDescription:\n{body}"
            
            metadata = {
                "source_type": "github_pr" if is_pr else "github_issue",
                "repo": f"{owner}/{repo}",
                "number": item["number"],
                "author": item["user"]["login"],
                "url": item["html_url"],
                "date": item["created_at"],
                "updated_at": item["updated_at"],
                "title" : item["title"],
                "source_id" : str(item["number"]),
                "state" : item["state"]
            }
            documents.append(Document(text=text_content, metadata=metadata))
            
    return documents

def extract_github_commits(owner: str, repo: str) -> list[Document]:
    # print(f"Fetching Commits from {owner}/{repo}...")
    token = os.getenv("GITHUB_TOKEN")
    headers = {"Authorization": f"token {token}"} if token else {}
    
    url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=15"
    response = requests.get(url, headers=headers)
    # print(f"  HTTP {response.status_code} — {len(response.json()) if response.status_code == 200 else response.text[:200]}")
    documents = []
    if response.status_code == 200:
        for commit_obj in response.json():
            message = commit_obj["commit"]["message"]
            metadata = {
                "source_type": "github_commit",
                "repo": f"{owner}/{repo}",
                "source_id": commit_obj["sha"][:7],
                "sha": commit_obj["sha"][:7],
                "author": commit_obj["commit"]["author"]["name"],
                "url": commit_obj["html_url"],
                "date": commit_obj["commit"]["author"]["date"],
                "title": message.split("\n")[0]  # First line of commit message as title
            }
            documents.append(Document(text=message, metadata=metadata))
            
    return documents


# --- 2. The Master Extractor Function ---

def extract_all_github_data(owner: str, repo: str) -> list[Document]:
    """
    Grabs the static code, the PRs, the Issues, and the Commit history,
    unifying them all into one massive array of LlamaIndex Documents.
    """
    code_docs = extract_github_code(owner, repo)
    pr_issue_docs = extract_github_prs_and_issues(owner, repo)
    commit_docs = extract_github_commits(owner, repo)
    
    master_list = code_docs + pr_issue_docs + commit_docs
    return master_list


# --- Testing ---
if __name__ == "__main__":
    owner = "kambleakash0"
    repo = "event-matcher"
    
    all_knowledge = extract_all_github_data(owner, repo)
    seen_types = set()
    for doc in all_knowledge:
        st = doc.metadata.get("source_type")
        if st not in seen_types:
            print(f"\n--- {st} ---")
            print(doc.metadata)
            seen_types.add(st)
    print(f"\nSUCCESS! Unified GitHub Extractor generated {len(all_knowledge)} rich, searchable documents.")
