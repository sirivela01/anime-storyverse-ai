import asyncio
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from blender_runner import (
    BASE_DIR,
    RENDERS_DIR,
    find_blender_executable,
    find_ffmpeg_executable,
    generate_character_asset,
    import_character_asset,
    list_characters,
    render_poc_animation,
    render_scene_from_config,
)
from celery_app import is_redis_available, should_use_celery
from db import (
    cancel_job_record,
    get_job_record,
    init_db,
    list_jobs,
    upsert_character_record,
    upsert_job,
    upsert_movie_record,
)
from storage import get_storage_backend
from tasks import (
    dispatch_ai_shot,
    dispatch_assemble_movie,
    dispatch_render_scene,
    execute_render_scene,
)
from video_providers import get_provider, list_providers
from video_providers.base import MissingProviderKeyError
from lipsync_service import find_rhubarb_executable, generate_lipsync
from movie_assembler import MOVIES_DIR, assemble_full_movie
from blender_scripts.environments.env_builder import ENVIRONMENTS_CATALOG
from blender_scripts.lighting.mood_presets import LIGHTING_MOODS
from story_director import (
    MissingGeminiKeyError,
    SCREENPLAYS_DIR,
    generate_screenplay,
    list_screenplays,
)
from voice_service import (
    AUDIO_DIR,
    MissingElevenLabsKeyError,
    assign_character_voice,
    generate_dialogue_audio,
    list_elevenlabs_voices,
)

BGM_DIR = AUDIO_DIR / "bgm"
init_db()

app = FastAPI(title="ANIME STORYVERSE AI - Backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _save_job(job: dict):
    upsert_job(job)


@app.get("/api/health")
def health():
    load_dotenv(BASE_DIR / ".env")
    blender_ok = False
    ffmpeg_ok = False
    ffprobe_path = shutil.which("ffprobe")
    rhubarb_path = find_rhubarb_executable()
    blender_path = None
    ffmpeg_path = None
    try:
        blender_path = find_blender_executable()
        blender_ok = True
    except Exception:
        pass
    try:
        ffmpeg_path = find_ffmpeg_executable()
        ffmpeg_ok = True
    except Exception:
        pass

    gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
    el_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()

    return {
        "status": "ok",
        "blender_available": blender_ok,
        "blender_path": blender_path,
        "ffmpeg_available": ffmpeg_ok,
        "ffmpeg_path": ffmpeg_path,
        "ffprobe_available": bool(ffprobe_path),
        "ffprobe_path": ffprobe_path,
        "rhubarb_lipsync_available": bool(rhubarb_path),
        "rhubarb_path": rhubarb_path,
        "gemini_api_key_configured": bool(gem_key and gem_key != "your_gemini_api_key_here"),
        "elevenlabs_api_key_configured": bool(el_key and el_key != "your_elevenlabs_api_key_here"),
        "redis_available": is_redis_available(),
        "queue_backend": "celery_redis" if should_use_celery() else "local_threads",
        "storage_backend": get_storage_backend(),
    }


@app.get("/api/videos")
def list_videos():
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    videos = []
    for mp4 in sorted(RENDERS_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        videos.append(
            {
                "filename": mp4.name,
                "size_bytes": mp4.stat().st_size,
                "url": f"/api/videos/{mp4.name}",
            }
        )
    return {"videos": videos}


@app.get("/api/videos/{filename}")
def get_video(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    video_path = RENDERS_DIR / filename
    if not video_path.is_file():
        raise HTTPException(status_code=404, detail="Video not found")
    return FileResponse(path=str(video_path), media_type="video/mp4", filename=filename)


class RenderPOCRequest(BaseModel):
    duration_seconds: int = Field(default=12, ge=10, le=30)
    fps: int = Field(default=24, ge=12, le=60)
    width: int = Field(default=960, ge=320, le=1920)
    height: int = Field(default=540, ge=240, le=1080)
    engine: str = Field(default="BLENDER_EEVEE_NEXT")


def _run_render_job(job_id: str, req: RenderPOCRequest):
    job = {"job_id": job_id, "status": "running", "progress": 0, "message": "Starting...", "result": None}
    _save_job(job)

    def update_progress(pct: int, msg: str):
        job["progress"] = pct
        job["message"] = msg
        _save_job(job)

    try:
        result = render_poc_animation(
            duration_seconds=req.duration_seconds,
            fps=req.fps,
            width=req.width,
            height=req.height,
            engine=req.engine,
            on_progress=update_progress,
        )
        job["status"] = "completed"
        job["progress"] = 100
        job["message"] = "Render complete"
        job["result"] = result
        _save_job(job)
    except Exception as exc:
        job["status"] = "failed"
        job["message"] = str(exc)
        _save_job(job)


@app.post("/api/render-poc")
def start_render_poc(req: RenderPOCRequest):
    job_id = uuid.uuid4().hex[:10]
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "message": "Queued",
        "result": None,
    }
    _save_job(job)
    thread = threading.Thread(target=_run_render_job, args=(job_id, req), daemon=True)
    thread.start()
    return job


@app.get("/api/jobs")
def get_all_jobs(limit: int = 40):
    return {"jobs": list_jobs(limit=limit)}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = get_job_record(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = cancel_job_record(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    old_job = get_job_record(job_id)
    if old_job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    payload = old_job.get("payload")
    if not payload:
        raise HTTPException(status_code=400, detail="Job has no stored payload to retry")

    new_job_id = uuid.uuid4().hex[:10]
    jtype = old_job.get("job_type", "render_scene")
    new_job = {
        "job_id": new_job_id,
        "status": "queued",
        "progress": 0,
        "stage": "queued",
        "job_type": jtype,
        "message": f"Retried from {job_id}",
        "payload": payload,
        "result": None,
    }
    _save_job(new_job)
    if jtype == "assemble_movie":
        dispatch_assemble_movie(new_job_id, payload)
    else:
        dispatch_render_scene(new_job_id, payload)
    return new_job


@app.get("/api/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    if get_job_record(job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        last_sig = None
        while True:
            rec = get_job_record(job_id)
            if rec is None:
                break
            elapsed = round(max(0.0, time.time() - (rec.get("created_at") or time.time())), 1)
            payload = {
                "job_id": rec["job_id"],
                "status": rec["status"],
                "progress": rec["progress"],
                "stage": rec.get("stage", rec["status"]),
                "message": rec["message"],
                "elapsed_seconds": elapsed,
                "result": rec.get("result"),
            }
            sig = (payload["status"], payload["progress"], payload["stage"], payload["message"])
            if sig != last_sig:
                last_sig = sig
                yield f"data: {json.dumps(payload)}\n\n"
            if rec["status"] in ("completed", "failed", "cancelled"):
                break
            await asyncio.sleep(0.75)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


class GenerateCharacterRequest(BaseModel):
    character_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=60)
    hair_color: str = Field(default="#242e6b")
    eye_color: str = Field(default="#26bff2")
    jacket_color: str = Field(default="#1a1f2e")
    accent_color: str = Field(default="#d12438")
    height_scale: float = Field(default=1.0, ge=0.7, le=1.4)


class ActionStep(BaseModel):
    type: str
    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    angle_deg: Optional[float] = 90.0


class SceneCharacterInput(BaseModel):
    character_id: str = Field(default="warrior_v1")
    role: str = Field(default="hero")
    position: List[float] = Field(default_factory=lambda: [0.0, -5.0, 0.0])
    rotation_z: float = 0.0
    actions: List[ActionStep] = Field(default_factory=list)
    expression: str = Field(default="neutral")
    lipsync_file: Optional[str] = None
    dialogue_start_frame: int = 1


class CameraCutInput(BaseModel):
    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    mode: str = Field(default="wide_battle")
    target_role: str = Field(default="all")


class RenderSceneRequest(BaseModel):
    character_id: str = Field(default="warrior_v1")
    environment_id: str = Field(default="japanese_garden")
    duration_seconds: int = Field(default=12, ge=4, le=30)
    fps: int = Field(default=24, ge=12, le=60)
    width: int = Field(default=960, ge=320, le=1920)
    height: int = Field(default=540, ge=240, le=1080)
    actions: List[ActionStep] = Field(default_factory=list)
    camera_mode: str = Field(default="follow_dynamic")
    expression: str = Field(default="neutral")
    engine: str = Field(default="BLENDER_EEVEE_NEXT")
    lipsync_file: Optional[str] = None
    dialogue_start_frame: int = 1
    characters: Optional[List[SceneCharacterInput]] = None
    camera_cuts: Optional[List[CameraCutInput]] = None
    lighting_mood: str = Field(default="sunset_golden")
    anime_style: bool = True


@app.get("/api/environments")
def get_environments():
    return {"environments": ENVIRONMENTS_CATALOG}


@app.get("/api/lighting-moods")
def get_lighting_moods():
    return {"lighting_moods": LIGHTING_MOODS}


@app.get("/api/characters")
def get_characters():
    return {"characters": list_characters()}


@app.post("/api/characters/generate")
def create_character(req: GenerateCharacterRequest):
    char_id = req.character_id
    if not char_id:
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", req.name.lower()).strip("_") or "hero"
        char_id = f"{slug}_{uuid.uuid4().hex[:4]}"
    try:
        profile = generate_character_asset(
            {
                "character_id": char_id,
                "name": req.name,
                "hair_color": req.hair_color,
                "eye_color": req.eye_color,
                "jacket_color": req.jacket_color,
                "accent_color": req.accent_color,
                "height_scale": req.height_scale,
            }
        )
        return {"character": profile}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


def _run_scene_job(job_id: str, req: RenderSceneRequest):
    job = {"job_id": job_id, "status": "running", "progress": 0, "message": "Starting...", "result": None}
    _save_job(job)

    def update_progress(pct: int, msg: str):
        job["progress"] = pct
        job["message"] = msg
        _save_job(job)

    try:
        result = render_scene_from_config(
            scene_config=req.model_dump(),
            on_progress=update_progress,
        )
        job["status"] = "completed"
        job["progress"] = 100
        job["message"] = "Render complete"
        job["result"] = result
        _save_job(job)
    except Exception as exc:
        job["status"] = "failed"
        job["message"] = str(exc)
        _save_job(job)


@app.post("/api/render-scene")
def start_render_scene(req: RenderSceneRequest):
    job_id = uuid.uuid4().hex[:10]
    payload = req.model_dump()
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "stage": "queued",
        "job_type": "render_scene",
        "message": "Queued",
        "payload": payload,
        "result": None,
    }
    _save_job(job)
    dispatch_render_scene(job_id, payload)
    return job


# --- STEP 3: AI Story Director Endpoints ---


class AnalyzeStoryRequest(BaseModel):
    story_text: str = Field(..., min_length=5, max_length=8000)
    language: str = Field(default="English")
    target_duration_seconds: int = Field(default=24, ge=8, le=60)
    style: str = Field(default="3d_anime")


class StorySceneRenderRequest(BaseModel):
    scene_number: int = 1
    scene_title: Optional[str] = None
    character_id: str = Field(default="warrior_v1")
    environment_id: str = Field(default="japanese_garden")
    duration_seconds: int = Field(default=12, ge=4, le=30)
    fps: int = Field(default=24, ge=12, le=60)
    width: int = Field(default=960, ge=320, le=1920)
    height: int = Field(default=540, ge=240, le=1080)
    actions: List[ActionStep] = Field(default_factory=list)
    camera_mode: str = Field(default="follow_dynamic")
    expression: str = Field(default="neutral")
    engine: str = Field(default="BLENDER_EEVEE_NEXT")
    lipsync_file: Optional[str] = None
    dialogue_start_frame: int = 1
    characters: Optional[List[SceneCharacterInput]] = None
    camera_cuts: Optional[List[CameraCutInput]] = None
    lighting_mood: str = Field(default="sunset_golden")
    anime_style: bool = True


class RenderAllScenesRequest(BaseModel):
    scenes: List[StorySceneRenderRequest]


@app.post("/api/story/analyze")
def analyze_story(req: AnalyzeStoryRequest):
    try:
        screenplay = generate_screenplay(
            story_text=req.story_text,
            language=req.language,
            target_duration_seconds=req.target_duration_seconds,
            style=req.style,
        )
        return {"screenplay": screenplay}
    except MissingGeminiKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/screenplays")
def get_screenplays():
    return {"screenplays": list_screenplays()}


@app.post("/api/story/render-scene")
def render_story_scene(req: StorySceneRenderRequest):
    scene_req = RenderSceneRequest(
        character_id=req.character_id,
        environment_id=req.environment_id,
        duration_seconds=req.duration_seconds,
        fps=req.fps,
        width=req.width,
        height=req.height,
        actions=req.actions,
        camera_mode=req.camera_mode,
        expression=req.expression,
        engine=req.engine,
        lipsync_file=req.lipsync_file,
        dialogue_start_frame=req.dialogue_start_frame,
        characters=req.characters,
        camera_cuts=req.camera_cuts,
        lighting_mood=req.lighting_mood,
        anime_style=req.anime_style,
    )
    return start_render_scene(scene_req)


def _run_sequential_scenes(job_pairs: List[tuple]):
    for job_id, scene_payload in job_pairs:
        try:
            execute_render_scene(job_id, scene_payload)
        except Exception as exc:
            _save_job(
                {
                    "job_id": job_id,
                    "status": "failed",
                    "progress": 0,
                    "stage": "failed",
                    "job_type": "render_scene",
                    "message": str(exc),
                    "result": None,
                }
            )


@app.post("/api/story/render-all")
def render_all_story_scenes(req: RenderAllScenesRequest):
    if not req.scenes:
        raise HTTPException(status_code=400, detail="scenes list cannot be empty")
    batch_id = uuid.uuid4().hex[:8]
    job_pairs = []
    scene_jobs = []
    for s in req.scenes:
        job_id = uuid.uuid4().hex[:10]
        scene_req = RenderSceneRequest(
            character_id=s.character_id,
            environment_id=s.environment_id,
            duration_seconds=s.duration_seconds,
            fps=s.fps,
            width=s.width,
            height=s.height,
            actions=s.actions,
            camera_mode=s.camera_mode,
            expression=s.expression,
            engine=s.engine,
            lipsync_file=s.lipsync_file,
            dialogue_start_frame=s.dialogue_start_frame,
            characters=s.characters,
            camera_cuts=s.camera_cuts,
            lighting_mood=s.lighting_mood,
            anime_style=s.anime_style,
        )
        payload = scene_req.model_dump()
        _save_job(
            {
                "job_id": job_id,
                "status": "queued",
                "progress": 0,
                "stage": "queued",
                "job_type": "render_scene",
                "message": f"Queued (Scene {s.scene_number})",
                "payload": payload,
                "result": None,
            }
        )
        if should_use_celery():
            dispatch_render_scene(job_id, payload)
        else:
            job_pairs.append((job_id, payload))
        scene_jobs.append({"scene_number": s.scene_number, "job_id": job_id})

    if job_pairs:
        thread = threading.Thread(target=_run_sequential_scenes, args=(job_pairs,), daemon=True)
        thread.start()
    return {"batch_id": batch_id, "scene_jobs": scene_jobs}


# --- STEP 4: Voice Studio & Movie Assembly Endpoints ---


class AssignVoiceRequest(BaseModel):
    voice_id: str = Field(..., min_length=1)


class GenerateVoiceRequest(BaseModel):
    text: str = Field(..., min_length=1)
    voice_id: Optional[str] = None
    character_id: Optional[str] = None
    scene_number: Optional[int] = 1


class AssembleMovieRequest(BaseModel):
    screenplay_id: str = Field(default="custom")
    scene_video_files: List[str]
    scene_audio_files: Optional[List[Optional[str]]] = None
    dialogues: Optional[List[Optional[str]]] = None
    include_subtitles: bool = True
    bgm_track: Optional[str] = None
    dialogue_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    bgm_volume: float = Field(default=0.20, ge=0.0, le=1.0)


class GenerateLipsyncRequest(BaseModel):
    audio_filename: str
    scene_id: Optional[str] = None
    fps: int = Field(default=24, ge=12, le=60)


@app.post("/api/lipsync/generate")
def create_lipsync(req: GenerateLipsyncRequest):
    if "/" in req.audio_filename or "\\" in req.audio_filename or ".." in req.audio_filename:
        raise HTTPException(status_code=400, detail="Invalid audio_filename")
    audio_path = AUDIO_DIR / req.audio_filename
    if not audio_path.is_file():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {req.audio_filename}")
    try:
        return generate_lipsync(audio_path, scene_id=req.scene_id, fps=req.fps)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/bgm")
def list_bgm():
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        {"filename": p.name, "size_bytes": p.stat().st_size}
        for p in sorted(BGM_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in (".mp3", ".wav")
    ]
    return {"bgm_tracks": files}


@app.post("/api/bgm/upload")
async def upload_bgm(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".mp3", ".wav"):
        raise HTTPException(status_code=400, detail="Only .mp3 and .wav files are supported.")
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", Path(file.filename or "bgm.mp3").name)
    dest = BGM_DIR / safe_name
    with open(dest, "wb") as f:
        f.write(await file.read())
    return {"filename": dest.name, "size_bytes": dest.stat().st_size}


@app.get("/api/voices")
def get_voices():
    try:
        return {"voices": list_elevenlabs_voices()}
    except MissingElevenLabsKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/characters/{character_id}/voice")
def set_character_voice(character_id: str, req: AssignVoiceRequest):
    try:
        profile = assign_character_voice(character_id, req.voice_id)
        return {"character": profile}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/voice/generate")
def generate_voice(req: GenerateVoiceRequest):
    voice_id = req.voice_id
    if not voice_id and req.character_id:
        for ch in list_characters():
            if ch.get("character_id") == req.character_id:
                voice_id = ch.get("voice_id")
                break
    if not voice_id:
        raise HTTPException(
            status_code=400,
            detail="voice_id is required (or assign a voice_id to the character first).",
        )
    try:
        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"scene_{req.scene_number or 1}_{uuid.uuid4().hex[:6]}.mp3"
        out = generate_dialogue_audio(req.text, voice_id, AUDIO_DIR / fname)
        out["url"] = f"/api/audio/{out['audio_filename']}"
        return out
    except MissingElevenLabsKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/audio/{filename}")
def get_audio(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    p = AUDIO_DIR / filename
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(path=str(p), media_type="audio/mpeg", filename=filename)


def _run_assemble_job(job_id: str, req: AssembleMovieRequest):
    job = {"job_id": job_id, "status": "running", "progress": 0, "message": "Assembling...", "result": None}
    _save_job(job)

    def update_progress(pct: int, msg: str):
        job["progress"] = pct
        job["message"] = msg
        _save_job(job)

    try:
        dialogues = req.dialogues
        if dialogues is None and req.screenplay_id:
            sp_path = SCREENPLAYS_DIR / f"{req.screenplay_id}.json"
            if sp_path.is_file():
                import json
                with open(sp_path, "r", encoding="utf-8") as f:
                    sp = json.load(f)
                dialogues = [s.get("dialogue") for s in sp.get("scenes", [])]

        bgm_path = None
        if req.bgm_track:
            cand = BGM_DIR / Path(req.bgm_track).name
            if cand.is_file():
                bgm_path = str(cand)
            elif Path(req.bgm_track).is_file():
                bgm_path = req.bgm_track

        result = assemble_full_movie(
            screenplay_id=req.screenplay_id,
            scene_video_files=req.scene_video_files,
            dialogues=dialogues,
            scene_audio_files=req.scene_audio_files,
            include_subtitles=req.include_subtitles,
            bgm_track=bgm_path,
            dialogue_volume=req.dialogue_volume,
            bgm_volume=req.bgm_volume,
            on_progress=update_progress,
        )
        upsert_movie_record(result)
        job["status"] = "completed"
        job["progress"] = 100
        job["message"] = "Full movie assembly complete"
        job["result"] = result
        _save_job(job)
    except Exception as exc:
        job["status"] = "failed"
        job["message"] = str(exc)
        _save_job(job)


@app.post("/api/movies/assemble")
def start_movie_assembly(req: AssembleMovieRequest):
    job_id = uuid.uuid4().hex[:10]
    bgm_path = None
    if req.bgm_track:
        cand = BGM_DIR / Path(req.bgm_track).name
        if cand.is_file():
            bgm_path = str(cand)
        elif Path(req.bgm_track).is_file():
            bgm_path = req.bgm_track

    payload = req.model_dump()
    payload["bgm_path"] = bgm_path
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "stage": "queued",
        "job_type": "assemble_movie",
        "message": "Queued for movie assembly",
        "payload": payload,
        "result": None,
    }
    _save_job(job)
    dispatch_assemble_movie(job_id, payload)
    return job


@app.get("/api/movies")
def list_movies():
    MOVIES_DIR.mkdir(parents=True, exist_ok=True)
    movies = []
    for mp4 in sorted(MOVIES_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        movies.append(
            {
                "filename": mp4.name,
                "size_bytes": mp4.stat().st_size,
                "url": f"/api/movies/{mp4.name}",
            }
        )
    return {"movies": movies}


@app.get("/api/movies/{filename}")
def get_movie(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    p = MOVIES_DIR / filename
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Movie not found")
    return FileResponse(path=str(p), media_type="video/mp4", filename=filename)


# --- STEP 9: Custom 3D Asset Import & Hybrid AI Video Shot Injection ---

IMPORT_UPLOAD_DIR = BASE_DIR / "data" / "imports"
AI_SHOTS_DIR = BASE_DIR / "data" / "ai_shots"
ALLOWED_3D_EXTS = {".glb", ".gltf", ".fbx", ".obj"}
MAX_3D_UPLOAD_BYTES = 50 * 1024 * 1024


@app.post("/api/characters/import")
async def import_character(
    file: UploadFile = File(...),
    name: str = Form(...),
    role: str = Form("hero"),
    apply_anime_shader: bool = Form(True),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_3D_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported format '{ext}'. Allowed: {sorted(ALLOWED_3D_EXTS)}",
        )
    content = await file.read()
    if len(content) > MAX_3D_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="3D model exceeds 50 MB limit.")

    IMPORT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name.lower()).strip("_") or "imported_char"
    char_id = f"{slug}_{uuid.uuid4().hex[:4]}"
    tmp_path = IMPORT_UPLOAD_DIR / f"{char_id}{ext}"
    with open(tmp_path, "wb") as f:
        f.write(content)

    try:
        profile = import_character_asset(
            input_file=tmp_path,
            character_id=char_id,
            name=name,
            role=role,
            apply_anime_shader=apply_anime_shader,
        )
        upsert_character_record(profile)
        return {"character": profile}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/video-providers")
def get_video_providers():
    return {"providers": list_providers()}


class GenerateAIShotRequest(BaseModel):
    provider_id: str = Field(default="veo")
    prompt: str = Field(..., min_length=4, max_length=2000)
    duration_seconds: int = Field(default=5, ge=4, le=10)


@app.post("/api/scenes/{scene_id}/generate-ai-shot")
def generate_ai_shot(scene_id: str, req: GenerateAIShotRequest):
    try:
        provider = get_provider(req.provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not provider.is_configured():
        raise HTTPException(
            status_code=503,
            detail=f"{provider.display_name} API key ({provider.env_var}) is not configured in backend/.env.",
        )

    job_id = uuid.uuid4().hex[:10]
    payload = {
        "scene_id": scene_id,
        "provider_id": req.provider_id,
        "prompt": req.prompt,
        "duration_seconds": req.duration_seconds,
    }
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "stage": "queued",
        "job_type": "ai_shot",
        "message": f"Queued AI shot ({provider.display_name})",
        "payload": payload,
        "result": None,
    }
    _save_job(job)
    dispatch_ai_shot(job_id, payload)
    return job


@app.get("/api/ai-shots/{filename}")
def get_ai_shot(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    p = AI_SHOTS_DIR / filename
    if not p.is_file():
        raise HTTPException(status_code=404, detail="AI shot not found")
    return FileResponse(path=str(p), media_type="video/mp4", filename=filename)
