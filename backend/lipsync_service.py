import json
import os
import shutil
import subprocess
import uuid
import wave
from pathlib import Path
from typing import Optional

import numpy as np

from blender_runner import BASE_DIR, TOOLS_DIR, find_ffmpeg_executable

LIPSYNC_DIR = BASE_DIR / "data" / "lipsync"

RHUBARB_OPENNESS = {
    "X": 0.0,
    "A": 0.12,
    "B": 0.35,
    "C": 0.55,
    "D": 0.92,
    "E": 0.72,
    "F": 0.48,
    "G": 0.28,
    "H": 0.62,
}


def find_rhubarb_executable() -> Optional[str]:
    """Locate Rhubarb Lip Sync CLI if installed."""
    env_path = os.environ.get("RHUBARB_PATH")
    if env_path and Path(env_path).is_file():
        return env_path
    if TOOLS_DIR.exists():
        for cand in TOOLS_DIR.glob("rhubarb*/rhubarb.exe"):
            if cand.is_file():
                return str(cand)
    return shutil.which("rhubarb")


def _convert_to_wav_16k(audio_path: Path, wav_path: Path):
    ffmpeg_exe = find_ffmpeg_executable()
    res = subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-sample_fmt",
            "s16",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg WAV conversion failed:\n{res.stderr}")


def _extract_amplitude_envelope(wav_path: Path, fps: int) -> tuple:
    """Compute normalized per-frame mouth openness (0.0..1.0) from 16kHz mono WAV."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    duration = len(samples) / max(1, sr)
    total_video_frames = max(1, int(round(duration * fps)))
    hop = max(1, int(sr / fps))

    rms_vals = []
    for i in range(total_video_frames):
        s_idx = i * hop
        e_idx = min(len(samples), s_idx + hop)
        if s_idx >= len(samples):
            rms_vals.append(0.0)
        else:
            seg = samples[s_idx:e_idx]
            rms_vals.append(float(np.sqrt(np.mean(seg * seg))))

    arr = np.array(rms_vals, dtype=np.float32)
    peak = float(np.percentile(arr, 95)) if len(arr) > 0 else 1.0
    if peak < 1e-4:
        peak = 1.0
    norm = np.clip(arr / peak, 0.0, 1.0)
    # Noise gate & light 3-tap smoothing
    norm[norm < 0.06] = 0.0
    smoothed = norm.copy()
    for i in range(1, len(norm) - 1):
        smoothed[i] = 0.25 * norm[i - 1] + 0.5 * norm[i] + 0.25 * norm[i + 1]

    frames = [
        {"frame": i, "time": round(i / fps, 4), "openness": round(float(smoothed[i]), 3)}
        for i in range(len(smoothed))
    ]
    return frames, round(duration, 3)


def generate_lipsync(
    audio_path: Path,
    scene_id: Optional[str] = None,
    fps: int = 24,
) -> dict:
    """
    Generate lip-sync JSON from dialogue audio.
    Uses Rhubarb Lip Sync if available, otherwise falls back to Python amplitude envelope.
    """
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    LIPSYNC_DIR.mkdir(parents=True, exist_ok=True)
    sid = scene_id or f"scene_{uuid.uuid4().hex[:8]}"
    wav_path = LIPSYNC_DIR / f"_tmp_{sid}.wav"
    out_json = LIPSYNC_DIR / f"{sid}.json"

    try:
        _convert_to_wav_16k(audio_path, wav_path)
        rhubarb_exe = find_rhubarb_executable()

        if rhubarb_exe:
            res = subprocess.run(
                [rhubarb_exe, "-f", "json", str(wav_path)],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0 and res.stdout.strip():
                rb_data = json.loads(res.stdout)
                cues = rb_data.get("mouthCues", [])
                dur = float(rb_data.get("metadata", {}).get("duration", 0.0))
                total_f = max(1, int(round(dur * fps)))
                frames = []
                for f_idx in range(total_f):
                    t = f_idx / fps
                    openness = 0.0
                    viseme = "X"
                    for c in cues:
                        if c["start"] <= t <= c["end"]:
                            viseme = c["value"]
                            openness = RHUBARB_OPENNESS.get(viseme, 0.3)
                            break
                    frames.append(
                        {"frame": f_idx, "time": round(t, 4), "openness": openness, "viseme": viseme}
                    )
                payload = {
                    "scene_id": sid,
                    "mode": "rhubarb",
                    "fps": fps,
                    "duration_seconds": dur,
                    "mouth_cues": cues,
                    "frames": frames,
                    "lipsync_file": str(out_json),
                }
                with open(out_json, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2)
                return payload

        # Fallback: Python audio-energy / amplitude envelope
        frames, dur = _extract_amplitude_envelope(wav_path, fps)
        payload = {
            "scene_id": sid,
            "mode": "amplitude_envelope",
            "fps": fps,
            "duration_seconds": dur,
            "mouth_cues": [],
            "frames": frames,
            "lipsync_file": str(out_json),
        }
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        return payload
    finally:
        if wav_path.exists():
            wav_path.unlink()
