import subprocess
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional

from blender_runner import BASE_DIR, RENDERS_DIR, find_ffmpeg_executable
from voice_service import AUDIO_DIR, get_media_duration_seconds

MOVIES_DIR = BASE_DIR / "data" / "movies"
AI_SHOTS_DIR = BASE_DIR / "data" / "ai_shots"


def _resolve_clip_path(fname: str) -> Path:
    """Resolve a scene clip filename from renders/, data/ai_shots/, or data/movies/."""
    for folder in (RENDERS_DIR, AI_SHOTS_DIR, MOVIES_DIR):
        cand = folder / fname
        if cand.is_file():
            return cand
    p = Path(fname)
    if p.is_file():
        return p
    raise FileNotFoundError(f"Scene video not found in renders/ or ai_shots/: {fname}")


def _format_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h = ms // 3600000
    ms %= 3600000
    m = ms // 60000
    ms %= 60000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_srt_file(
    dialogues: List[Optional[str]],
    clip_durations: List[float],
    srt_path: Path,
) -> bool:
    """Write an .srt subtitle file from scene dialogues and clip durations. Returns True if any cue was written."""
    lines = []
    cue_idx = 1
    t_cursor = 0.0
    for text, dur in zip(dialogues, clip_durations):
        clean = (text or "").strip()
        if clean:
            start_s = t_cursor + 0.15
            end_s = max(start_s + 0.5, t_cursor + dur - 0.15)
            lines.append(f"{cue_idx}")
            lines.append(f"{_format_srt_time(start_s)} --> {_format_srt_time(end_s)}")
            lines.append(clean)
            lines.append("")
            cue_idx += 1
        t_cursor += dur

    if not lines:
        return False

    srt_path.parent.mkdir(parents=True, exist_ok=True)
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return True


def mix_scene_audio(
    video_path: Path,
    output_path: Path,
    dialogue_mp3: Optional[Path] = None,
    bgm_path: Optional[Path] = None,
    dialogue_volume: float = 1.0,
    bgm_volume: float = 0.20,
    target_width: int = 960,
    target_height: int = 540,
    target_fps: int = 24,
) -> Path:
    """
    Normalize a scene MP4 and mix optional dialogue MP3 (100%) + optional BGM (20%)
    into a synchronized AAC audio stream.
    """
    ffmpeg_exe = find_ffmpeg_executable()
    duration = get_media_duration_seconds(video_path)
    if duration <= 0:
        duration = 6.0

    vf = (
        f"scale={target_width}:{target_height}:force_original_aspect_ratio=decrease,"
        f"pad={target_width}:{target_height}:(ow-iw)/2:(oh-ih)/2,fps={target_fps},format=yuv420p"
    )

    cmd = [ffmpeg_exe, "-y", "-i", str(video_path)]
    has_dialogue = dialogue_mp3 is not None and dialogue_mp3.is_file()
    has_bgm = bgm_path is not None and bgm_path.is_file()

    if has_dialogue and has_bgm:
        cmd.extend(["-i", str(dialogue_mp3), "-stream_loop", "-1", "-i", str(bgm_path)])
        af = (
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={dialogue_volume:.2f},apad[dlg];"
            f"[2:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_volume:.2f}[bgm];"
            "[dlg][bgm]amix=inputs=2:duration=shortest[aout]"
        )
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    elif has_dialogue:
        cmd.extend(["-i", str(dialogue_mp3)])
        af = f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={dialogue_volume:.2f},apad[aout]"
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    elif has_bgm:
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        af = f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_volume:.2f}[aout]"
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    else:
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
        cmd.extend(["-map", "0:v", "-map", "1:a"])

    cmd.extend(
        [
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg scene audio mix failed:\n{res.stderr}")
    return output_path


def _escape_ffmpeg_subtitles_path(path: Path) -> str:
    # FFmpeg subtitles filter requires escaping colons and backslashes on Windows
    s = str(path.resolve()).replace("\\", "/")
    return s.replace(":", "\\:")


def assemble_full_movie(
    screenplay_id: str,
    scene_video_files: List[str],
    dialogues: Optional[List[Optional[str]]] = None,
    scene_audio_files: Optional[List[Optional[str]]] = None,
    include_subtitles: bool = True,
    bgm_track: Optional[str] = None,
    dialogue_volume: float = 1.0,
    bgm_volume: float = 0.20,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Dict:
    """Normalize, mix audio, concatenate all scene MP4s, and optionally burn subtitles."""
    if not scene_video_files:
        raise ValueError("scene_video_files cannot be empty.")

    MOVIES_DIR.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:8]
    work_dir = MOVIES_DIR / f"_work_{job_id}"
    work_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_exe = find_ffmpeg_executable()
    bgm_path = Path(bgm_track) if bgm_track else None

    normalized_clips: List[Path] = []
    clip_durations: List[float] = []
    total = len(scene_video_files)

    for idx, fname in enumerate(scene_video_files):
        src_mp4 = _resolve_clip_path(fname)

        if on_progress:
            pct = 5 + int((idx / max(1, total)) * 60)
            on_progress(pct, f"Mixing & normalizing scene {idx + 1}/{total}...")

        dlg_mp3 = None
        if scene_audio_files and idx < len(scene_audio_files) and scene_audio_files[idx]:
            cand = AUDIO_DIR / scene_audio_files[idx]
            if cand.is_file():
                dlg_mp3 = cand

        norm_out = work_dir / f"norm_{idx:03d}.mp4"
        mix_scene_audio(
            video_path=src_mp4,
            output_path=norm_out,
            dialogue_mp3=dlg_mp3,
            bgm_path=bgm_path,
            dialogue_volume=dialogue_volume,
            bgm_volume=bgm_volume,
        )
        normalized_clips.append(norm_out)
        clip_durations.append(get_media_duration_seconds(norm_out))

    if on_progress:
        on_progress(72, "Concatenating scenes into final movie...")

    concat_list = work_dir / "concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for clip in normalized_clips:
            escaped = str(clip.resolve()).replace("\\", "/")
            f.write(f"file '{escaped}'\n")

    stitched_mp4 = work_dir / "stitched.mp4"
    concat_cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-c",
        "copy",
        str(stitched_mp4),
    ]
    c_res = subprocess.run(concat_cmd, capture_output=True, text=True)
    if c_res.returncode != 0:
        raise RuntimeError(f"FFmpeg concat failed:\n{c_res.stderr}")

    final_filename = f"movie_{screenplay_id}_{job_id}.mp4"
    final_mp4 = MOVIES_DIR / final_filename

    has_srt = False
    srt_path = MOVIES_DIR / f"movie_{screenplay_id}_{job_id}.srt"
    if include_subtitles and dialogues:
        has_srt = generate_srt_file(dialogues, clip_durations, srt_path)

    if has_srt:
        if on_progress:
            on_progress(86, "Burning subtitles into final MP4...")
        esc_srt = _escape_ffmpeg_subtitles_path(srt_path)
        sub_cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(stitched_mp4),
            "-vf",
            f"subtitles='{esc_srt}':force_style='FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ]
        s_res = subprocess.run(sub_cmd, capture_output=True, text=True)
        if s_res.returncode != 0:
            raise RuntimeError(f"FFmpeg subtitle burn failed:\n{s_res.stderr}")
    else:
        stitched_mp4.replace(final_mp4)

    if on_progress:
        on_progress(100, "Full movie assembly complete")

    return {
        "movie_filename": final_filename,
        "movie_path": str(final_mp4),
        "srt_filename": srt_path.name if has_srt else None,
        "duration_seconds": get_media_duration_seconds(final_mp4),
        "scenes_count": len(normalized_clips),
        "url": f"/api/movies/{final_filename}",
    }
