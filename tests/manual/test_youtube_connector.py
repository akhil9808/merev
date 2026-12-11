from core.connectors.youtube_connector import (
    YouTubeConnector
)

print(
    "STARTING YOUTUBE CONNECTOR TEST"
)

connector = YouTubeConnector()

result = connector.fetch_video(
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
)

print()
print("RESULT")

if isinstance(result, dict):

    for key in result.keys():
        print(key)

else:
    print(result)