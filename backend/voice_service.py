import json
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs

from blender_runner import BASE_DIR, CHARACTERS_DIR, find_ffmpeg_executable

AUDIO_DIR = BASE_DIR / "data" / "audio"


class MissingElevenLabsKeyError(RuntimeError):
    """Raised when ELEVENLABS_API_KEY is not configured."""


def _get_api_key() -> str:
    load_dotenv(BASE_DIR / ".env")
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key or key == "your_elevenlabs_api_key_here":
        raise MissingElevenLabsKeyError(
            "ELEVENLABS_API_KEY is not configured. Add ELEVENLABS_API_KEY=... to "
            f"{BASE_DIR / '.env'} (see .env.example) and restart the backend."
        )
    return key


def get_media_duration_seconds(media_path: Path) -> float:
    """Measure exact audio/video duration in seconds using FFmpeg."""
    ffmpeg_exe = find_ffmpeg_executable()
    res = subprocess.run(
        [ffmpeg_exe, "-i", str(media_path)],
        capture_output=True,
        text=True,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if not match:
        return 0.0
    h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return round(h * 3600 + m * 60 + s, 3)


def list_elevenlabs_voices() -> list:
    """Fetch available voices from ElevenLabs API."""
    api_key = _get_api_key()
    client = ElevenLabs(api_key=api_key)
    resp = client.voices.get_all()
    voices = []
    for v in getattr(resp, "voices", []) or []:
        voices.append(
            {
                "voice_id": v.voice_id,
                "name": v.name,
                "category": getattr(v, "category", None),
                "labels": getattr(v, "labels", {}) or {},
            }
        )
    return voices


def assign_character_voice(character_id: str, voice_id: str) -> dict:
    """Persist voice_id inside assets/characters/{character_id}.json."""
    profile_path = CHARACTERS_DIR / f"{character_id}.json"
    if not profile_path.is_file():
        raise FileNotFoundError(f"Character profile not found: {profile_path}")

    with open(profile_path, "r", encoding="utf-8") as f:
        profile = json.load(f)

    profile["voice_id"] = voice_id
    with open(profile_path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2)

    return profile


def generate_dialogue_audio(
    text: str,
    voice_id: str,
    output_path: Optional[Path] = None,
) -> dict:
    """Generate expressive multilingual dialogue MP3 using ElevenLabs eleven_v4."""
    api_key = _get_api_key()
    if not text.strip():
        raise ValueError("Dialogue text cannot be empty.")
    if not voice_id.strip():
        raise ValueError("voice_id cannot be empty.")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    if output_path is None:
        safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", voice_id)[:16]
        output_path = AUDIO_DIR / f"voice_{safe_id}_{abs(hash(text)) % 1000000}.mp3"

    client = ElevenLabs(api_key=api_key)
    audio_stream = client.text_to_speech.convert(
        voice_id=voice_id,
        text=text,
        model_id="eleven_v4",
        output_format="mp3_44100_128",
    )

    with open(output_path, "wb") as f:
        for chunk in audio_stream:
            if chunk:
                f.write(chunk)

    duration = get_media_duration_seconds(output_path)
    return {
        "audio_filename": output_path.name,
        "audio_path": str(output_path),
        "duration_seconds": duration,
        "voice_id": voice_id,
        "model_id": "eleven_v4",
    }
