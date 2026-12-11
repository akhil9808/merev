"""
Nexora AI OS — Learning / YouTubeConnector
===========================================
Ingests YouTube video transcripts and metadata into the Nexora memory system.

What it ingests
---------------
* Video metadata (title, channel, description, published date, duration)
* Transcript / captions with timestamps
* Intelligent transcript chunking (by sentence/paragraph boundary, not
  arbitrary word count) to preserve semantic coherence

What it does NOT do
-------------------
* Does not download video or audio files (transcript only — local-first)
* Does not use the YouTube Data API v3 (no key required for public videos)
* Does not use any Google OAuth flow
* Does not store media files — text representations only

Transcript sources (in priority order)
----------------------------------------
1. youtube-transcript-api (pip install youtube-transcript-api)
   Fast, robust, returns timestamped segments.  Preferred.

2. yt-dlp subtitle extraction (pip install yt-dlp)
   Fallback when transcript-api fails.  Supports auto-generated captions.

3. No transcript available
   Returns metadata-only record so the video URL is at least tracked.

Output
------
Returns a raw dict matching the ContentNormalizer.from_youtube() schema.
"""

from __future__ import annotations

import os
import re
import time
import urllib.parse
import urllib.request
import json
from typing import Optional


# ---------------------------------------------------------------------------
# CHUNK SETTINGS FOR TRANSCRIPTS
# ---------------------------------------------------------------------------

# Target duration per transcript chunk (seconds)
_CHUNK_DURATION_SECONDS = 120

# Minimum characters for a chunk to be kept
_MIN_CHUNK_CHARS = 50

# Maximum characters per chunk (hard cap to avoid huge embeddings)
_MAX_CHUNK_CHARS = 1500


# ---------------------------------------------------------------------------
# YOUTUBE CONNECTOR
# ---------------------------------------------------------------------------

class YouTubeConnector:
    """
    Fetches YouTube video transcripts and metadata for Nexora ingestion.

    Usage
    -----
        connector = YouTubeConnector()

        # From a video URL or ID
        raw = connector.fetch_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        raw = connector.fetch_video("dQw4w9WgXcQ")

        # Pass raw to ContentNormalizer
        content = normalizer.from_youtube(raw)
    """

    def __init__(self):
        # Check which transcript backend is available at init time
        self._has_transcript_api = self._check_transcript_api()
        self._has_ytdlp          = self._check_ytdlp()

        print(
            "[YouTubeConnector] Ready — "
            f"transcript-api: {'yes' if self._has_transcript_api else 'no'}, "
            f"yt-dlp: {'yes' if self._has_ytdlp else 'no'}"
        )

    # ---------------------------------------------------------
    # FETCH VIDEO
    # ---------------------------------------------------------

    def fetch_video(self, url_or_id: str) -> dict:
        """
        Fetch video metadata and transcript.

        Accepts:
            https://www.youtube.com/watch?v=VIDEO_ID
            https://youtu.be/VIDEO_ID
            VIDEO_ID (11-character string)

        Returns a raw dict for ContentNormalizer.from_youtube().
        On error returns a dict with an "error" key.
        """
        video_id = self._extract_video_id(url_or_id)

        if not video_id:
            return {"error": f"Cannot extract video ID from: {url_or_id}"}

        print(f"[YouTubeConnector] Fetching: {video_id}")

        video_url = f"https://www.youtube.com/watch?v={video_id}"

        # ── Step 1: Metadata ──────────────────────────────────────────
        metadata = self._fetch_metadata(video_id)

        # ── Step 2: Transcript ────────────────────────────────────────
        transcript_segments = self._fetch_transcript(video_id)

        # ── Step 3: Assemble full transcript text ─────────────────────
        transcript_text = self._segments_to_text(transcript_segments)

        # ── Step 4: Chunk transcript ──────────────────────────────────
        transcript_chunks = self._chunk_transcript(transcript_segments)

        raw = {
            "video_id":          video_id,
            "video_url":         video_url,
            "title":             metadata.get("title", ""),
            "channel_name":      metadata.get("channel_name", ""),
            "description":       metadata.get("description", ""),
            "published_at":      metadata.get("published_at", ""),
            "duration_seconds":  metadata.get("duration_seconds", 0),
            "thumbnail_url":     metadata.get("thumbnail_url", ""),
            "tags":              metadata.get("tags", []),
            "transcript_text":   transcript_text,
            "transcript_chunks": transcript_chunks,
            "has_transcript":    bool(transcript_text),
            "segment_count":     len(transcript_segments),
        }

        print(
            f"[YouTubeConnector] Fetched {video_id} — "
            f"transcript: {len(transcript_text)} chars, "
            f"{len(transcript_chunks)} chunks"
        )

        return raw

    # ---------------------------------------------------------
    # METADATA FETCH
    # ---------------------------------------------------------

    def _fetch_metadata(self, video_id: str) -> dict:
        """
        Fetch video metadata via YouTube oEmbed endpoint (no API key needed).

        oEmbed returns: title, author_name (channel), thumbnail_url.
        Description and published_at are not available via oEmbed — they
        are set to empty strings unless scraped (out of scope here).
        """
        oembed_url = (
            "https://www.youtube.com/oembed"
            f"?url=https://www.youtube.com/watch?v={video_id}"
            f"&format=json"
        )

        try:
            req  = urllib.request.Request(
                oembed_url,
                headers={"User-Agent": "Nexora-AI-OS/1.0"},
            )
            resp = urllib.request.urlopen(req, timeout=10)
            data = json.loads(resp.read().decode("utf-8", errors="replace"))

            return {
                "title":            data.get("title", ""),
                "channel_name":     data.get("author_name", ""),
                "thumbnail_url":    data.get("thumbnail_url", ""),
                "description":      "",
                "published_at":     "",
                "duration_seconds": 0,
                "tags":             [],
            }

        except Exception as e:
            print(f"[YouTubeConnector] Metadata fetch failed: {e}")
            return {
                "title":            "",
                "channel_name":     "",
                "thumbnail_url":    "",
                "description":      "",
                "published_at":     "",
                "duration_seconds": 0,
                "tags":             [],
            }

    # ---------------------------------------------------------
    # TRANSCRIPT FETCH
    # ---------------------------------------------------------

    def _fetch_transcript(self, video_id: str) -> list:
        """
        Fetch transcript segments with timestamps.

        Returns list of {"text": str, "start": float, "duration": float}.
        Returns [] if no transcript is available.

        Priority:
          1. youtube-transcript-api
          2. yt-dlp subtitles
          3. Empty list (metadata-only record)
        """
        if self._has_transcript_api:
            segments = self._fetch_via_transcript_api(video_id)
            if segments:
                return segments

        if self._has_ytdlp:
            segments = self._fetch_via_ytdlp(video_id)
            if segments:
                return segments

        print(f"[YouTubeConnector] No transcript available for {video_id}")
        return []

    def _fetch_via_transcript_api(self, video_id: str) -> list:
        """Fetch transcript using youtube-transcript-api."""
        try:
            from youtube_transcript_api import YouTubeTranscriptApi

            # youtube-transcript-api 1.x exposes fetch/list on instances.
            api = YouTubeTranscriptApi()
            transcript = api.fetch(
                video_id,
                languages=("en", "en-US", "en-GB"),
            )

            segments = []

            for seg in transcript:
                if isinstance(seg, dict):
                    text = str(seg.get("text", "")).strip()
                    start = seg.get("start", 0.0)
                    duration = seg.get("duration", 0.0)
                else:
                    text = str(getattr(seg, "text", "")).strip()
                    start = getattr(seg, "start", 0.0)
                    duration = getattr(seg, "duration", 0.0)

                if text:
                    segments.append(
                        {
                            "text": text,
                            "start": float(start or 0.0),
                            "duration": float(duration or 0.0),
                        }
                    )

            return segments

        except Exception as e:
            print(f"[YouTubeConnector] transcript-api failed: {e}")
            return []

    def _fetch_via_ytdlp(self, video_id: str) -> list:
        """
        Fetch transcript via yt-dlp subtitle extraction.

        yt-dlp writes subtitle files to a temp location; we parse them
        and clean up immediately to stay local-first and storage-light.
        """
        import tempfile
        import glob

        try:
            import yt_dlp

            video_url = f"https://www.youtube.com/watch?v={video_id}"

            with tempfile.TemporaryDirectory() as tmpdir:

                opts = {
                    "writesubtitles":    True,
                    "writeautomaticsub": True,
                    "subtitleslangs":    ["en"],
                    "subtitlesformat":   "vtt",
                    "skip_download":     True,
                    "outtmpl":           os.path.join(tmpdir, "%(id)s.%(ext)s"),
                    "quiet":             True,
                }

                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([video_url])

                # Find the downloaded .vtt file
                vtt_files = glob.glob(os.path.join(tmpdir, "*.vtt"))
                if not vtt_files:
                    return []

                return self._parse_vtt(vtt_files[0])

        except Exception as e:
            print(f"[YouTubeConnector] yt-dlp failed: {e}")
            return []

    # ---------------------------------------------------------
    # VTT PARSER
    # ---------------------------------------------------------

    def _parse_vtt(self, vtt_path: str) -> list:
        """
        Parse a WebVTT subtitle file into transcript segments.

        VTT format:
            HH:MM:SS.mmm --> HH:MM:SS.mmm
            Text line(s)
        """
        segments = []

        try:
            with open(vtt_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

            # Split on blank lines to get cue blocks
            blocks = re.split(r"\n\n+", content)

            for block in blocks:
                lines = block.strip().splitlines()
                if len(lines) < 2:
                    continue

                # Find the timestamp line
                ts_line = None
                text_lines = []
                for line in lines:
                    if "-->" in line:
                        ts_line = line
                    elif ts_line and line.strip() and not line.startswith("NOTE"):
                        # Strip VTT tags like <c>, <00:00:00.000>
                        clean = re.sub(r"<[^>]+>", "", line).strip()
                        if clean:
                            text_lines.append(clean)

                if not ts_line or not text_lines:
                    continue

                # Parse start time from "HH:MM:SS.mmm --> HH:MM:SS.mmm"
                match = re.match(
                    r"(\d+):(\d+):(\d+)[\.,](\d+)\s*-->", ts_line
                )
                if match:
                    h, m, s, ms = (int(x) for x in match.groups())
                    start = h * 3600 + m * 60 + s + ms / 1000
                else:
                    start = 0.0

                segments.append({
                    "text":     " ".join(text_lines),
                    "start":    start,
                    "duration": 0.0,
                })

        except Exception as e:
            print(f"[YouTubeConnector] VTT parse error: {e}")

        return segments

    # ---------------------------------------------------------
    # TRANSCRIPT CHUNKING
    # ---------------------------------------------------------

    def _chunk_transcript(self, segments: list) -> list:
        """
        Group transcript segments into meaningful chunks.

        Strategy: accumulate segments until the chunk exceeds
        _CHUNK_DURATION_SECONDS, then start a new chunk.  If a single
        segment produces a chunk longer than _MAX_CHUNK_CHARS it is
        split at sentence boundaries.

        Each chunk dict:
            text       : str   — combined text
            start      : float — start time in seconds
            end        : float — end time in seconds
        """
        if not segments:
            return []

        chunks   = []
        buf_text = []
        buf_start = segments[0]["start"]
        buf_dur   = 0.0

        for seg in segments:
            text = seg.get("text", "").strip()
            dur  = seg.get("duration", 2.0)

            if not text:
                continue

            buf_text.append(text)
            buf_dur += dur

            if buf_dur >= _CHUNK_DURATION_SECONDS:
                chunk_text = " ".join(buf_text).strip()
                if len(chunk_text) >= _MIN_CHUNK_CHARS:
                    # If chunk is too long, split at sentence boundary
                    sub_chunks = self._split_at_sentences(
                        chunk_text, _MAX_CHUNK_CHARS
                    )
                    for sc in sub_chunks:
                        chunks.append({
                            "text":  sc,
                            "start": buf_start,
                            "end":   buf_start + buf_dur,
                        })

                # Reset buffer
                buf_text  = []
                buf_start = seg.get("start", 0.0) + dur
                buf_dur   = 0.0

        # Flush remaining buffer
        if buf_text:
            chunk_text = " ".join(buf_text).strip()
            if len(chunk_text) >= _MIN_CHUNK_CHARS:
                chunks.append({
                    "text":  chunk_text,
                    "start": buf_start,
                    "end":   buf_start + buf_dur,
                })

        # Return plain text strings (ContentNormalizer expects str list)
        return [c["text"] for c in chunks]

    def _split_at_sentences(self, text: str, max_chars: int) -> list:
        """
        Split a long text into sub-chunks at sentence boundaries.
        Falls back to hard split at max_chars if no boundary found.
        """
        if len(text) <= max_chars:
            return [text]

        # Sentence boundary pattern
        sentences = re.split(r"(?<=[.!?])\s+", text)
        parts     = []
        current   = ""

        for sent in sentences:
            if len(current) + len(sent) + 1 > max_chars:
                if current:
                    parts.append(current.strip())
                current = sent
            else:
                current = (current + " " + sent).strip() if current else sent

        if current:
            parts.append(current.strip())

        return parts if parts else [text[:max_chars]]

    # ---------------------------------------------------------
    # SEGMENTS TO TEXT
    # ---------------------------------------------------------

    def _segments_to_text(self, segments: list) -> str:
        """Join all segment texts into a single transcript string."""
        parts = [s.get("text", "").strip() for s in segments if s.get("text")]
        return " ".join(parts)

    # ---------------------------------------------------------
    # VIDEO ID EXTRACTION
    # ---------------------------------------------------------

    def _extract_video_id(self, url_or_id: str) -> str:
        """
        Extract the 11-character YouTube video ID from various URL formats.

        Accepts:
            https://www.youtube.com/watch?v=VIDEO_ID
            https://youtu.be/VIDEO_ID
            https://www.youtube.com/embed/VIDEO_ID
            VIDEO_ID (direct ID)
        """
        url_or_id = url_or_id.strip()

        # Direct 11-char ID
        if re.match(r"^[A-Za-z0-9_\-]{11}$", url_or_id):
            return url_or_id

        # Parse URL
        parsed = urllib.parse.urlparse(url_or_id)

        # youtu.be/VIDEO_ID
        if parsed.netloc in ("youtu.be",):
            path = parsed.path.lstrip("/")
            if re.match(r"^[A-Za-z0-9_\-]{11}$", path):
                return path

        # youtube.com/watch?v=VIDEO_ID
        params = urllib.parse.parse_qs(parsed.query)
        if "v" in params:
            vid = params["v"][0]
            if re.match(r"^[A-Za-z0-9_\-]{11}$", vid):
                return vid

        # youtube.com/embed/VIDEO_ID or youtube.com/shorts/VIDEO_ID
        match = re.search(r"/(?:embed|shorts|v)/([A-Za-z0-9_\-]{11})", url_or_id)
        if match:
            return match.group(1)

        return ""

    # ---------------------------------------------------------
    # AVAILABILITY CHECKS
    # ---------------------------------------------------------

    def _check_transcript_api(self) -> bool:
        try:
            import youtube_transcript_api  # noqa: F401
            return True
        except ImportError:
            return False

    def _check_ytdlp(self) -> bool:
        try:
            import yt_dlp  # noqa: F401
            return True
        except ImportError:
            return False

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "transcript_api_available": self._has_transcript_api,
            "ytdlp_available":          self._has_ytdlp,
            "chunk_duration_seconds":   _CHUNK_DURATION_SECONDS,
            "max_chunk_chars":          _MAX_CHUNK_CHARS,
        }
