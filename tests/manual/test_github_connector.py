from core.connectors.github_connector import (
    GitHubConnector
)

print(
    "STARTING GITHUB CONNECTOR TEST"
)

connector = GitHubConnector()

result = connector.fetch_repo(
    "https://github.com/octocat/Hello-World"
)

print()
print("RESULT")

if isinstance(result, dict):

    for key in result.keys():
        print(key)

else:
    print(result)