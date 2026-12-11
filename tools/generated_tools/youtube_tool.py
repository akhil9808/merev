
# Canonical capability required by this generated provider.
required_capability = "network"


from youtube_transcript_api import YouTubeTranscriptApi
import re


def extract_video_id(url):
    patterns = [
        r"v=([a-zA-Z0-9_-]+)",
        r"youtu\.be/([a-zA-Z0-9_-]+)"
    ]

    for p in patterns:
        match = re.search(p, url)
        if match:
            return match.group(1)

    return None


def run(url):
    try:
        video_id = extract_video_id(url)

        if not video_id:
            return "[ERROR] Invalid URL"

        # 🔥 CORRECT FOR YOUR VERSION
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id)

        text_parts = []

        for item in transcript:
            try:
                text_parts.append(item.text)
            except:
                text_parts.append(str(item))

        text = " ".join(text_parts)

        return text[:3000]

    except Exception as e:
        return "[ERROR] " + str(e)
