import json
import os
import re
import uuid
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from blender_runner import BASE_DIR, list_characters

SCREENPLAYS_DIR = BASE_DIR / "data" / "screenplays"

SUPPORTED_ENVIRONMENTS = [
    "japanese_garden",
    "palace_gate",
    "mountain_temple",
    "night_battlefield",
]
SUPPORTED_LIGHTING_MOODS = [
    "day_bright",
    "sunset_golden",
    "night_dramatic",
    "battle_storm",
]
SUPPORTED_ACTIONS = [
    "idle",
    "walk",
    "run",
    "jump",
    "turn",
    "draw_sword",
    "sword_slash",
    "defend",
    "hit_react",
]
SUPPORTED_CAMERA_MODES = [
    "follow_dynamic",
    "hero_front",
    "side_tracking",
    "dramatic_low",
    "wide_battle",
    "over_shoulder_hero",
    "closeup_clash",
]
SUPPORTED_EXPRESSIONS = ["neutral", "happy", "angry", "determined", "surprised"]


class MissingGeminiKeyError(RuntimeError):
    """Raised when GEMINI_API_KEY is not configured."""


class SceneAction(BaseModel):
    type: str = Field(description="One of: idle, walk, run, jump, turn, draw_sword, sword_slash")
    start: float = Field(description="Start time in seconds within the scene (>= 0.0)")
    end: float = Field(description="End time in seconds within the scene (must be > start)")


class ScreenplayScene(BaseModel):
    scene_number: int
    scene_title: str
    scene_description: str
    character_id: str
    environment_id: str
    duration_seconds: int = Field(description="Duration of this scene in seconds (between 4 and 16)")
    actions: List[SceneAction]
    camera_mode: str
    expression: str
    lighting_mood: str = Field(
        default="sunset_golden",
        description="One of: day_bright, sunset_golden, night_dramatic, battle_storm",
    )
    dialogue: Optional[str] = None
    emotion: str


class Screenplay(BaseModel):
    movie_title: str
    summary: str
    total_duration_seconds: int
    scenes: List[ScreenplayScene]


def validate_screenplay(screenplay: Screenplay, valid_character_ids: List[str]) -> Screenplay:
    """Validate every character_id, environment_id, action, expression, camera_mode, and timing."""
    if not screenplay.scenes:
        raise ValueError("Screenplay must contain at least one scene.")

    for scene in screenplay.scenes:
        if scene.character_id not in valid_character_ids:
            raise ValueError(
                f"Scene {scene.scene_number}: invalid character_id '{scene.character_id}'. "
                f"Valid options: {valid_character_ids}"
            )
        if scene.environment_id not in SUPPORTED_ENVIRONMENTS:
            raise ValueError(
                f"Scene {scene.scene_number}: invalid environment_id '{scene.environment_id}'. "
                f"Valid options: {SUPPORTED_ENVIRONMENTS}"
            )
        if scene.lighting_mood not in SUPPORTED_LIGHTING_MOODS:
            scene.lighting_mood = "sunset_golden"
        if scene.camera_mode not in SUPPORTED_CAMERA_MODES:
            raise ValueError(
                f"Scene {scene.scene_number}: invalid camera_mode '{scene.camera_mode}'. "
                f"Valid options: {SUPPORTED_CAMERA_MODES}"
            )
        if scene.expression not in SUPPORTED_EXPRESSIONS:
            raise ValueError(
                f"Scene {scene.scene_number}: invalid expression '{scene.expression}'. "
                f"Valid options: {SUPPORTED_EXPRESSIONS}"
            )
        if not scene.actions:
            raise ValueError(f"Scene {scene.scene_number}: actions list cannot be empty.")

        for idx, act in enumerate(scene.actions):
            if act.type not in SUPPORTED_ACTIONS:
                raise ValueError(
                    f"Scene {scene.scene_number} action {idx}: invalid type '{act.type}'. "
                    f"Valid options: {SUPPORTED_ACTIONS}"
                )
            if act.start >= act.end:
                raise ValueError(
                    f"Scene {scene.scene_number} action {idx}: start ({act.start}) must be < end ({act.end})."
                )
            if act.end > scene.duration_seconds + 0.05:
                raise ValueError(
                    f"Scene {scene.scene_number} action {idx}: end ({act.end}) exceeds duration ({scene.duration_seconds})."
                )

    return screenplay


def generate_screenplay(
    story_text: str,
    language: str = "English",
    target_duration_seconds: int = 24,
    style: str = "3d_anime",
) -> dict:
    """Use Google Gemini Structured Outputs to convert a story into a renderable screenplay JSON."""
    load_dotenv(BASE_DIR / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise MissingGeminiKeyError(
            "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY=... to "
            f"{BASE_DIR / '.env'} (see .env.example) and restart the backend."
        )

    characters = list_characters()
    if not characters:
        raise RuntimeError("No saved characters found in assets/characters/. Generate at least one character first.")

    char_summary = "\n".join(
        f"- {c['character_id']}: {c.get('name', c['character_id'])}" for c in characters
    )
    valid_char_ids = [c["character_id"] for c in characters]

    prompt = f"""You are an AI Anime Story Director for a 3D Blender animation engine.
Convert the following story into a structured, renderable {style} screenplay.

STORY:
{story_text}

CONSTRAINTS:
- Target total duration: ~{target_duration_seconds} seconds (split into 1 to 4 scenes, each 4-16 seconds).
- Dialogue language: {language} (keep dialogue concise, 1 short spoken line per scene).
- You MUST ONLY use these saved character_id values:
{char_summary}
- You MUST ONLY use these environment_id values: {SUPPORTED_ENVIRONMENTS}
- You MUST ONLY use these lighting_mood values: {SUPPORTED_LIGHTING_MOODS}
- You MUST ONLY use these action types: {SUPPORTED_ACTIONS}
- You MUST ONLY use these camera_mode values: {SUPPORTED_CAMERA_MODES}
- You MUST ONLY use these expression values: {SUPPORTED_EXPRESSIONS}
- For each scene, actions MUST be ordered, contiguous from 0.0 to duration_seconds without gaps, and every action must have start < end.
"""

    client = genai.Client(api_key=api_key)
    model_name = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Screenplay,
            temperature=0.4,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty response.")

    screenplay = Screenplay.model_validate_json(response.text)
    validate_screenplay(screenplay, valid_char_ids)

    SCREENPLAYS_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", screenplay.movie_title.lower()).strip("_")[:32] or "story"
    screenplay_id = f"{slug}_{uuid.uuid4().hex[:6]}"
    out_data = screenplay.model_dump()
    out_data["screenplay_id"] = screenplay_id
    out_data["language"] = language
    out_data["style"] = style

    out_path = SCREENPLAYS_DIR / f"{screenplay_id}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2, ensure_ascii=False)

    return out_data


def list_screenplays() -> list:
    """List all saved screenplay JSON files under data/screenplays/."""
    SCREENPLAYS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(SCREENPLAYS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            with open(p, "r", encoding="utf-8") as f:
                items.append(json.load(f))
        except Exception:
            continue
    return items
