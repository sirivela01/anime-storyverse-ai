import argparse
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from blender_runner import RENDERS_DIR, render_scene_from_config
from lipsync_service import generate_lipsync
from movie_assembler import assemble_full_movie
from story_director import generate_screenplay
from voice_service import AUDIO_DIR, MissingElevenLabsKeyError, generate_dialogue_audio


def cmd_plan(args):
    sp = generate_screenplay(
        story_text=args.story_text,
        language=args.language,
        target_duration_seconds=args.duration,
        style="3d_anime",
    )
    out_path = Path(args.out_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(sp, f, indent=2, ensure_ascii=False)
    print(f"SCREENPLAY_SAVED:{out_path}")
    print(f"SCENES_COUNT:{len(sp.get('scenes', []))}")


def cmd_render_scene(args):
    with open(args.screenplay_json, "r", encoding="utf-8") as f:
        sp = json.load(f)
    scenes = sp.get("scenes", [])
    idx = args.scene_index
    if idx < 0 or idx >= len(scenes):
        raise IndexError(f"scene_index {idx} out of range (0..{len(scenes)-1})")

    scene = dict(scenes[idx])
    scene["fps"] = args.fps
    scene["width"] = args.width
    scene["height"] = args.height
    scene["anime_style"] = True

    dialogue = (scene.get("dialogue") or "").strip()
    audio_filename = None
    if dialogue and os.environ.get("ELEVENLABS_API_KEY", "").strip():
        try:
            voice_id = os.environ.get("DEFAULT_VOICE_ID", "CwhRBWXzGAHq8TQ4Fs17")
            AUDIO_DIR.mkdir(parents=True, exist_ok=True)
            mp3_path = AUDIO_DIR / f"gh_scene_{idx}.mp3"
            generate_dialogue_audio(dialogue, voice_id, mp3_path)
            audio_filename = mp3_path.name
            ls = generate_lipsync(mp3_path, scene_id=f"gh_scene_{idx}", fps=args.fps)
            scene["lipsync_file"] = ls["lipsync_file"]
        except MissingElevenLabsKeyError:
            pass

    res = render_scene_from_config(
        scene_config=scene,
        on_progress=lambda p, m: print(f"[{p}%] {m}", flush=True),
    )
    meta = {
        "scene_index": idx,
        "video_filename": res["video_filename"],
        "audio_filename": audio_filename,
        "dialogue": dialogue or None,
    }
    meta_path = RENDERS_DIR / f"gh_meta_{idx}.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"SCENE_RENDERED:{res['video_filename']}")


def cmd_assemble(args):
    with open(args.screenplay_json, "r", encoding="utf-8") as f:
        sp = json.load(f)
    meta_files = sorted(RENDERS_DIR.glob("gh_meta_*.json"))
    metas = []
    for mf in meta_files:
        with open(mf, "r", encoding="utf-8") as f:
            metas.append(json.load(f))
    metas.sort(key=lambda m: m["scene_index"])

    res = assemble_full_movie(
        screenplay_id=sp.get("screenplay_id", "github_movie"),
        scene_video_files=[m["video_filename"] for m in metas],
        dialogues=[m.get("dialogue") for m in metas],
        scene_audio_files=[m.get("audio_filename") for m in metas],
        include_subtitles=True,
        on_progress=lambda p, m: print(f"[{p}%] {m}", flush=True),
    )
    print(f"FINAL_MOVIE:{res['movie_path']}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--story-text", required=True)
    p_plan.add_argument("--language", default="English")
    p_plan.add_argument("--duration", type=int, default=24)
    p_plan.add_argument("--out-json", required=True)

    p_ren = sub.add_parser("render-scene")
    p_ren.add_argument("--screenplay-json", required=True)
    p_ren.add_argument("--scene-index", type=int, required=True)
    p_ren.add_argument("--fps", type=int, default=12)
    p_ren.add_argument("--width", type=int, default=960)
    p_ren.add_argument("--height", type=int, default=540)

    p_asm = sub.add_parser("assemble")
    p_asm.add_argument("--screenplay-json", required=True)

    args = parser.parse_args()
    if args.cmd == "plan":
        cmd_plan(args)
    elif args.cmd == "render-scene":
        cmd_render_scene(args)
    elif args.cmd == "assemble":
        cmd_assemble(args)


if __name__ == "__main__":
    main()
