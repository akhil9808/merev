
# Canonical capability required by this generated provider.
required_capability = "network"

import requests
import re
import base64


def extract_repo_info(url):
    match = re.search(r"github\.com/([^/]+)/([^/]+)", url)
    if not match:
        return None, None
    return match.group(1), match.group(2)


# ======================
# FETCH README (ROBUST)
# ======================
def get_readme(owner, repo):

    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Nexora-AI"
    }

    # 🔥 Method 1: GitHub API (base64)
    try:
        api_url = f"https://api.github.com/repos/{owner}/{repo}/readme"
        response = requests.get(api_url, headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
            return content[:5000]
    except Exception as e:
        print("GitHub API failed:", e)

    # 🔥 Method 2: RAW fallback (main branch)
    try:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/main/README.md"
        response = requests.get(raw_url, headers=headers, timeout=10)

        if response.status_code == 200:
            return response.text[:5000]
    except Exception as e:
        print("Raw main failed:", e)

    # 🔥 Method 3: RAW fallback (master branch)
    try:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/master/README.md"
        response = requests.get(raw_url, headers=headers, timeout=10)

        if response.status_code == 200:
            return response.text[:5000]
    except Exception as e:
        print("Raw master failed:", e)

    return ""


# ======================
# FETCH FILE STRUCTURE
# ======================
def get_repo_structure(owner, repo):

    headers = {
        "User-Agent": "Nexora-AI"
    }

    try:
        api_url = f"https://api.github.com/repos/{owner}/{repo}/contents"
        response = requests.get(api_url, headers=headers, timeout=10)

        if response.status_code != 200:
            return []

        data = response.json()

        files = []
        for item in data:
            files.append(item.get("name", ""))

        return files[:20]

    except Exception as e:
        print("Structure fetch failed:", e)
        return []


# ======================
# MAIN RUN
# ======================
def run(url):

    owner, repo = extract_repo_info(url)

    if not owner:
        return "[ERROR] Invalid GitHub URL"

    readme = get_readme(owner, repo)
    files = get_repo_structure(owner, repo)

    if not readme:
        return "[ERROR] README not accessible"

    return {
        "repo": repo,
        "owner": owner,
        "readme": readme,
        "files": files
    }