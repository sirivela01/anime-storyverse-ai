import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Callable, Optional

import imageio_ffmpeg

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
TOOLS_DIR = PROJECT_ROOT / "tools"
RENDERS_DIR = BASE_DIR / "renders"
SCRIPTS_DIR = BASE_DIR / "blender_scripts"
CHARACTERS_DIR = BASE_DIR / "assets" / "characters"


def find_blender_executable() -> str:
    """Locate the Blender executable in env, tools directory, or PATH."""
    env_path = os.environ.get("BLENDER_PATH")
    if env_path and Path(env_path).is_file():
        return env_path

    if TOOLS_DIR.exists():
        for candidate in TOOLS_DIR.glob("blender-*/blender.exe"):
            if candidate.is_file():
                return str(candidate)

    which_path = shutil.which("blender")
    if which_path:
        return which_path

    raise FileNotFoundError(
        "Blender executable not found. Set BLENDER_PATH or place Blender in anime-storyverse/tools/."
    )


def find_ffmpeg_executable() -> str:
    """Locate FFmpeg executable via imageio-ffmpeg or PATH."""
    which_path = shutil.which("ffmpeg")
    if which_path:
        return which_path
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run_blender_and_ffmpeg(
    script_path: Path,
    script_args: list,
    frames_dir: Path,
    output_mp4: Path,
    total_frames: int,
    fps: int,
    on_progress: Optional[Callable[[int, str], None]] = None,
):
    """Execute Blender headless script, track frame progress, and encode MP4 with FFmpeg."""
    blender_exe = find_blender_executable()
    ffmpeg_exe = find_ffmpeg_executable()

    cmd = [
        blender_exe,
        "--background",
        "--factory-startup",
        "--python",
        str(script_path),
        "--",
        *script_args,
    ]

    if on_progress:
        on_progress(2, f"Starting Blender ({Path(blender_exe).parent.name})...")

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    frame_pattern = re.compile(r"Fra:(\d+)")
    logs = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line_str = line.rstrip()
        logs.append(line_str)
        match = frame_pattern.search(line_str)
        if match and on_progress:
            current_frame = int(match.group(1))
            pct = min(88, 5 + int((current_frame / max(1, total_frames)) * 83))
            on_progress(pct, f"Rendering frame {current_frame}/{total_frames}")

    return_code = proc.wait()
    if return_code != 0:
        tail = "\n".join(logs[-25:])
        raise RuntimeError(f"Blender failed with exit code {return_code}:\n{tail}")

    rendered_frames = sorted(frames_dir.glob("frame_*.png"))
    if len(rendered_frames) < total_frames:
        raise RuntimeError(
            f"Expected {total_frames} frames, found {len(rendered_frames)} in {frames_dir}"
        )

    if on_progress:
        on_progress(90, "Encoding MP4 with FFmpeg...")

    ffmpeg_cmd = [
        ffmpeg_exe,
        "-y",
        "-framerate",
        str(fps),
        "-i",
        str(frames_dir / "frame_%04d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]

    ff_res = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
    if ff_res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{ff_res.stderr}")

    if on_progress:
        on_progress(100, "Render complete")

    return len(rendered_frames)


def render_poc_animation(
    duration_seconds: int = 12,
    fps: int = 24,
    width: int = 960,
    height: int = 540,
    engine: str = "BLENDER_EEVEE_NEXT",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict:
    """Run Blender headless to render skeletal animation frames, then encode MP4 via FFmpeg."""
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:8]
    job_dir = RENDERS_DIR / f"poc_{job_id}"
    frames_dir = job_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    output_mp4 = RENDERS_DIR / f"anime_poc_{job_id}.mp4"
    script_path = SCRIPTS_DIR / "poc_anime_scene.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"Blender script not found: {script_path}")

    total_frames = duration_seconds * fps
    frames_count = _run_blender_and_ffmpeg(
        script_path=script_path,
        script_args=[
            "--output-dir", str(frames_dir),
            "--fps", str(fps),
            "--frames", str(total_frames),
            "--width", str(width),
            "--height", str(height),
            "--engine", engine,
        ],
        frames_dir=frames_dir,
        output_mp4=output_mp4,
        total_frames=total_frames,
        fps=fps,
        on_progress=on_progress,
    )

    return {
        "job_id": job_id,
        "video_filename": output_mp4.name,
        "video_path": str(output_mp4),
        "frames_count": frames_count,
        "fps": fps,
        "duration_seconds": duration_seconds,
        "resolution": f"{width}x{height}",
        "engine": engine,
    }


def list_characters() -> list:
    """Return all saved character profiles from assets/characters/*.json."""
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    profiles = []
    for json_file in sorted(CHARACTERS_DIR.glob("*.json")):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                profiles.append(json.load(f))
        except Exception:
            continue
    return profiles


def generate_character_asset(config: dict) -> dict:
    """Invoke Blender headless to build and save a reusable .blend + .json character asset."""
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    char_id = config["character_id"]
    if not re.match(r"^[a-zA-Z0-9_-]+$", char_id):
        raise ValueError("character_id must be alphanumeric/underscore/hyphen")

    blender_exe = find_blender_executable()
    script_path = SCRIPTS_DIR / "characters" / "character_builder.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"Character builder script not found: {script_path}")

    cfg_path = CHARACTERS_DIR / f"_tmp_{char_id}.json"
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)

    try:
        cmd = [
            blender_exe,
            "--background",
            "--factory-startup",
            "--python",
            str(script_path),
            "--",
            "--config",
            str(cfg_path),
            "--output-dir",
            str(CHARACTERS_DIR),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Character generation failed:\n{res.stdout}\n{res.stderr}")
    finally:
        if cfg_path.exists():
            cfg_path.unlink()

    profile_path = CHARACTERS_DIR / f"{char_id}.json"
    if not profile_path.is_file():
        raise RuntimeError(f"Expected character profile {profile_path} was not created")
    with open(profile_path, "r", encoding="utf-8") as f:
        return json.load(f)


def import_character_asset(
    input_file: Path,
    character_id: str,
    name: str,
    role: str = "hero",
    apply_anime_shader: bool = True,
) -> dict:
    """Invoke Blender headless to import GLB/GLTF/FBX/OBJ and save normalized .blend + .json."""
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    blender_exe = find_blender_executable()
    script_path = SCRIPTS_DIR / "characters" / "asset_importer.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"Asset importer script not found: {script_path}")

    cmd = [
        blender_exe,
        "--background",
        "--factory-startup",
        "--python",
        str(script_path),
        "--",
        "--input-file",
        str(input_file),
        "--character-id",
        character_id,
        "--name",
        name,
        "--role",
        role,
        "--output-dir",
        str(CHARACTERS_DIR),
        "--apply-anime-shader",
        "true" if apply_anime_shader else "false",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Character import failed:\n{res.stdout}\n{res.stderr}")

    profile_path = CHARACTERS_DIR / f"{character_id}.json"
    if not profile_path.is_file():
        raise RuntimeError(f"Expected imported character profile {profile_path} was not created")
    with open(profile_path, "r", encoding="utf-8") as f:
        return json.load(f)


def render_scene_from_config(
    scene_config: dict,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict:
    """Render a JSON-configured scene (single or multi-character) using saved .blend assets."""
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)

    full_cfg = dict(scene_config)
    chars = full_cfg.get("characters")
    if chars:
        resolved_chars = []
        for ch in chars:
            cid = ch.get("character_id", "warrior_v1")
            c_blend = CHARACTERS_DIR / f"{cid}.blend"
            if not c_blend.is_file():
                raise FileNotFoundError(f"Character asset not found: {c_blend}")
            entry = dict(ch)
            entry["character_blend_path"] = str(c_blend)
            resolved_chars.append(entry)
        full_cfg["characters"] = resolved_chars
        char_id = resolved_chars[0].get("character_id", "multi")
    else:
        char_id = scene_config.get("character_id", "warrior_v1")
        char_blend = CHARACTERS_DIR / f"{char_id}.blend"
        if not char_blend.is_file():
            raise FileNotFoundError(f"Character asset not found: {char_blend}")
        full_cfg["character_blend_path"] = str(char_blend)

    job_id = uuid.uuid4().hex[:8]
    job_dir = RENDERS_DIR / f"scene_{job_id}"
    frames_dir = job_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    output_mp4 = RENDERS_DIR / f"anime_scene_{char_id}_{job_id}.mp4"
    script_path = SCRIPTS_DIR / "scene_assembler.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"Scene assembler script not found: {script_path}")

    duration_seconds = int(scene_config.get("duration_seconds", 12))
    fps = int(scene_config.get("fps", 24))
    width = int(scene_config.get("width", 960))
    height = int(scene_config.get("height", 540))
    engine = scene_config.get("engine", "BLENDER_EEVEE_NEXT")
    total_frames = duration_seconds * fps

    cfg_path = job_dir / "scene_config.json"
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(full_cfg, f, indent=2)

    frames_count = _run_blender_and_ffmpeg(
        script_path=script_path,
        script_args=["--config", str(cfg_path), "--output-dir", str(frames_dir)],
        frames_dir=frames_dir,
        output_mp4=output_mp4,
        total_frames=total_frames,
        fps=fps,
        on_progress=on_progress,
    )

    return {
        "job_id": job_id,
        "character_id": char_id,
        "environment_id": scene_config.get("environment_id", "japanese_garden"),
        "expression": scene_config.get("expression", "neutral"),
        "camera_mode": scene_config.get("camera_mode", "follow_dynamic"),
        "video_filename": output_mp4.name,
        "video_path": str(output_mp4),
        "frames_count": frames_count,
        "fps": fps,
        "duration_seconds": duration_seconds,
        "resolution": f"{width}x{height}",
        "engine": engine,
    }
