"""
MEREV AI Operating System — Sovereign Local Voice Service.

Phase 4.8 / Private Beta 0.1 Deliverable:
Strictly local Speech-to-Text (STT) and Text-to-Speech (TTS) engine.
Zero external cloud dependencies.
Uses native Windows SAPI5 via win32com for instant zero-latency speech synthesis,
and faster-whisper (CTranslate2) or WAV stream ingestion for local speech-to-text.
"""

from __future__ import annotations

import atexit
import io
import json
import logging
import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

logger = logging.getLogger("merev.voice")

_VOICE_CACHE_DIR = Path("data/voice_cache")
_VOICE_CONFIG_FILE = Path("data/voice_settings.json")


@dataclass
class VoiceSettings:
    enabled: bool = True
    tts_engine: str = "windows_sapi"  # "windows_sapi" | "browser"
    voice_rate: int = 1  # -10 to 10 for SAPI (0 is normal)
    voice_volume: int = 100  # 0 to 100
    preferred_voice: Optional[str] = None
    stt_engine: str = "faster_whisper"  # "faster_whisper" | "browser"
    stt_model_size: str = "tiny"  # "tiny" | "base" | "small"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocalVoiceService:
    """
    Sovereign local voice manager for speech synthesis and recognition.
    """

    def __init__(self, cache_dir: Path | str = _VOICE_CACHE_DIR):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._whisper_lock = threading.RLock()
        self.settings = self._load_settings()
        self._sapi_available: Optional[bool] = None
        self._whisper_model = None
        self._active_transcriptions: int = 0
        self._last_whisper_used_at: Optional[float] = None
        self._last_whisper_unloaded_at: float = 0.0
        self._whisper_reload_cooldown_seconds: float = 30.0
        self._register_lifecycle_hook()

    def _register_lifecycle_hook(self) -> None:
        try:
            from core.runtime.resource_lifecycle import (
                ComponentLifecycleHook,
                get_lifecycle_registry,
            )

            get_lifecycle_registry().register(
                ComponentLifecycleHook(
                    name="whisper_stt",
                    estimated_ram_mb=180.0,
                    is_loaded_fn=self.is_whisper_loaded,
                    active_ops_fn=lambda: self._active_transcriptions,
                    unload_fn=self.unload_whisper,
                    shutdown_fn=self.shutdown,
                    status_fn=self.get_lifecycle_status,
                )
            )
        except Exception:
            pass

    @property
    def sapi_available(self) -> bool:
        if self._sapi_available is None:
            self._sapi_available = self._test_sapi_availability()
        return self._sapi_available

    def is_whisper_loaded(self) -> bool:
        with self._whisper_lock:
            return self._whisper_model is not None

    def get_lifecycle_status(self) -> dict[str, Any]:
        with self._whisper_lock:
            idle_sec = (
                round(time.monotonic() - self._last_whisper_used_at, 2)
                if self._last_whisper_used_at is not None
                else None
            )
            return {
                "whisper_loaded": self._whisper_model is not None,
                "active_transcriptions": self._active_transcriptions,
                "idle_seconds": idle_sec,
                "model_size": self.settings.stt_model_size,
            }

    @contextmanager
    def _active_transcription_guard(self):
        with self._whisper_lock:
            self._active_transcriptions += 1
            self._last_whisper_used_at = time.monotonic()
        try:
            yield
        finally:
            with self._whisper_lock:
                self._active_transcriptions = max(0, self._active_transcriptions - 1)
                self._last_whisper_used_at = time.monotonic()

    def _get_whisper_model(self):
        with self._whisper_lock:
            if self._whisper_model is None:
                from faster_whisper import WhisperModel

                threads = min(8, os.cpu_count() or 4)
                self._whisper_model = WhisperModel(
                    self.settings.stt_model_size,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=threads,
                )
            self._last_whisper_used_at = time.monotonic()
            return self._whisper_model

    def unload_whisper(self, force: bool = False) -> bool:
        """Safely unload WhisperModel when idle (or force-unload on shutdown)."""
        with self._whisper_lock:
            if self._whisper_model is None:
                return False
            if not force and self._active_transcriptions > 0:
                return False
            self._whisper_model = None
            self._last_whisper_unloaded_at = time.monotonic()
            return True

    def unload_whisper_if_idle(self, idle_seconds: float = 180.0) -> bool:
        with self._whisper_lock:
            if (
                self._whisper_model is None
                or self._active_transcriptions > 0
                or self._last_whisper_used_at is None
            ):
                return False
            if (time.monotonic() - self._last_whisper_used_at) < max(0.0, float(idle_seconds)):
                return False
            return self.unload_whisper(force=False)

    def shutdown(self) -> None:
        self.unload_whisper(force=True)

    def _load_settings(self) -> VoiceSettings:
        if _VOICE_CONFIG_FILE.exists():
            try:
                with open(_VOICE_CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return VoiceSettings(**data)
            except Exception as exc:
                logger.warning(f"Failed to load voice settings: {exc}")
        return VoiceSettings()

    def save_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for k, v in updates.items():
                if hasattr(self.settings, k):
                    setattr(self.settings, k, v)
            try:
                _VOICE_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
                with open(_VOICE_CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.settings.to_dict(), f, indent=2)
            except Exception as exc:
                logger.error(f"Failed to save voice settings: {exc}")
        return self.settings.to_dict()

    def _test_sapi_availability(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            import win32com.client
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            return speaker is not None
        except Exception as exc:
            logger.info(f"Native SAPI not available in this process: {exc}")
            return False

    def list_available_voices(self) -> list[dict[str, str]]:
        voices = []
        if sys.platform == "win32":
            try:
                import win32com.client
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
                tokens = speaker.GetVoices()
                for i in range(tokens.Count):
                    token = tokens.Item(i)
                    desc = token.GetDescription()
                    voices.append({"id": f"sapi_{i}", "name": desc, "engine": "windows_sapi"})
            except Exception:
                pass

        if not voices:
            voices.append({"id": "default", "name": "System Default Voice", "engine": "system"})
        return voices

    def synthesize_to_wav(self, text: str) -> Optional[Path]:
        """
        Synthesizes text into a local WAV file using native Windows SAPI.
        Returns the path to the generated WAV file, or None if failed.
        """
        clean_text = text.strip()
        if not clean_text:
            return None

        # Hash text for filename
        file_id = uuid.uuid4().hex[:12]
        out_path = self.cache_dir / f"tts_{file_id}.wav"

        if sys.platform == "win32":
            try:
                import win32com.client
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
                speaker.Rate = max(-10, min(10, self.settings.voice_rate))
                speaker.Volume = max(0, min(100, self.settings.voice_volume))

                filestream = win32com.client.Dispatch("SAPI.SpFileStream")
                # 3 = SSFMCreateForWrite
                filestream.Open(str(out_path.resolve()), 3, False)
                speaker.AudioOutputStream = filestream
                speaker.Speak(clean_text)
                filestream.Close()

                if out_path.exists() and out_path.stat().st_size > 0:
                    return out_path
            except Exception as exc:
                logger.warning(f"Win32Com SAPI synthesis failed: {exc}")

        return None

    def transcribe_wav(self, wav_path: Path | str) -> dict[str, Any]:
        """
        Transcribes a local WAV file using faster-whisper offline on CPU.
        """
        path = Path(wav_path)
        if not path.exists():
            return {"text": "", "error": "Audio file not found", "success": False}

        # Guard: empty or invalid file must not report success=True
        if path.stat().st_size < 100:
            return {
                "text": "",
                "error": "Audio file is empty or too short to transcribe",
                "success": False,
                "duration_seconds": 0.0,
                "latency_ms": 0.0,
            }

        t0 = time.perf_counter()
        try:
            from core.runtime.resource_lifecycle import get_lifecycle_registry

            est_mb = 180.0 if not self.is_whisper_loaded() else 32.0
            with get_lifecycle_registry().admitted_operation(
                operation="whisper_stt_load",
                estimated_ram_mb=est_mb,
            ) as lease:
                if not lease.admitted:
                    return {
                        "text": "",
                        "error": f"Voice transcription deferred due to memory budget: {lease.reason}",
                        "success": False,
                        "deferred": True,
                    }

                with self._active_transcription_guard():
                    model = self._get_whisper_model()
                    segments, info = model.transcribe(
                        str(path.resolve()),
                        beam_size=1,
                        best_of=1,
                        language="en",
                        condition_on_previous_text=False,
                    )
                    transcribed_text = " ".join([seg.text.strip() for seg in segments]).strip()

                if os.environ.get("MEREV_WHISPER_AUTO_UNLOAD", "0") == "1":
                    self.unload_whisper(force=False)

                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

                return {
                    "text": transcribed_text,
                    "language": info.language,
                    "language_probability": round(info.language_probability, 2),
                    "duration_seconds": round(info.duration, 2),
                    "latency_ms": elapsed_ms,
                    "success": True,
                }
        except Exception as exc:
            logger.error(f"Whisper transcription failed: {exc}")
            return {
                "text": "",
                "error": str(exc),
                "success": False,
                "note": "Browser speech-to-text is also supported if local model is cold.",
            }

    def cleanup_old_audio(self, max_age_hours: int = 24) -> int:
        now = time.time()
        deleted = 0
        for f in self.cache_dir.glob("*.wav"):
            if now - f.stat().st_mtime > max_age_hours * 3600:
                try:
                    f.unlink()
                    deleted += 1
                except Exception:
                    pass
        return deleted


_global_voice_service: Optional[LocalVoiceService] = None
_global_voice_lock = threading.Lock()


def get_local_voice_service() -> LocalVoiceService:
    global _global_voice_service
    with _global_voice_lock:
        if _global_voice_service is None:
            _global_voice_service = LocalVoiceService()
        return _global_voice_service


def shutdown_local_voice_service() -> None:
    global _global_voice_service
    with _global_voice_lock:
        if _global_voice_service is not None:
            _global_voice_service.shutdown()


atexit.register(shutdown_local_voice_service)
