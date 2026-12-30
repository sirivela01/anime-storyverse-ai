import json
import threading
import time
from pathlib import Path

from blender_runner import render_scene_from_config
from celery_app import celery_app, should_use_celery
from db import is_job_cancelled, upsert_job, upsert_movie_record
from movie_assembler import assemble_full_movie
from storage import save_artifact
from story_director import SCREENPLAYS_DIR


def _infer_stage(pct: int, msg: str, default_stage: str) -> str:
    m = msg.lower()
    if "ffmpeg" in m or "encoding" in m:
        return "ffmpeg_encode"
    if "mixing" in m or "subtitle" in m or "concatenating" in m:
        return "audio_mix"
    if "rendering frame" in m or "starting blender" in m:
        return "blender_render"
    if pct >= 100:
        return "completed"
    return default_stage


def execute_render_scene(job_id: str, scene_config: dict):
    if is_job_cancelled(job_id):
        return

    job = {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "stage": "blender_render",
        "job_type": "render_scene",
        "message": "Starting Blender render...",
        "result": None,
    }
    upsert_job(job)

    def update_progress(pct: int, msg: str):
        if is_job_cancelled(job_id):
            raise InterruptedError("Job cancelled by user")
        job["progress"] = pct
        job["message"] = msg
        job["stage"] = _infer_stage(pct, msg, "blender_render")
        upsert_job(job)

    result = render_scene_from_config(scene_config=scene_config, on_progress=update_progress)
    local_url = f"/api/videos/{result['video_filename']}"
    result["url"] = save_artifact(
        Path(result["video_path"]),
        f"renders/{result['video_filename']}",
        local_url,
    )
    job["status"] = "completed"
    job["progress"] = 100
    job["stage"] = "completed"
    job["message"] = "Render complete"
    job["result"] = result
    upsert_job(job)
    return result


def execute_assemble_movie(job_id: str, assemble_config: dict):
    if is_job_cancelled(job_id):
        return

    job = {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "stage": "audio_mix",
        "job_type": "assemble_movie",
        "message": "Starting movie assembly...",
        "result": None,
    }
    upsert_job(job)

    def update_progress(pct: int, msg: str):
        if is_job_cancelled(job_id):
            raise InterruptedError("Job cancelled by user")
        job["progress"] = pct
        job["message"] = msg
        job["stage"] = _infer_stage(pct, msg, "audio_mix")
        upsert_job(job)

    dialogues = assemble_config.get("dialogues")
    sp_id = assemble_config.get("screenplay_id", "custom")
    if dialogues is None and sp_id:
        sp_path = SCREENPLAYS_DIR / f"{sp_id}.json"
        if sp_path.is_file():
            with open(sp_path, "r", encoding="utf-8") as f:
                sp = json.load(f)
            dialogues = [s.get("dialogue") for s in sp.get("scenes", [])]

    result = assemble_full_movie(
        screenplay_id=sp_id,
        scene_video_files=assemble_config["scene_video_files"],
        dialogues=dialogues,
        scene_audio_files=assemble_config.get("scene_audio_files"),
        include_subtitles=assemble_config.get("include_subtitles", True),
        bgm_track=assemble_config.get("bgm_path"),
        dialogue_volume=float(assemble_config.get("dialogue_volume", 1.0)),
        bgm_volume=float(assemble_config.get("bgm_volume", 0.20)),
        on_progress=update_progress,
    )
    result["url"] = save_artifact(
        Path(result["movie_path"]),
        f"movies/{result['movie_filename']}",
        result["url"],
    )
    upsert_movie_record(result)
    job["status"] = "completed"
    job["progress"] = 100
    job["stage"] = "completed"
    job["message"] = "Full movie assembly complete"
    job["result"] = result
    upsert_job(job)
    return result


@celery_app.task(bind=True, max_retries=2, default_retry_delay=5)
def task_render_scene(self, job_id: str, scene_config: dict):
    try:
        return execute_render_scene(job_id, scene_config)
    except InterruptedError:
        return None
    except Exception as exc:
        if self.request.retries < self.max_retries:
            countdown = 2 ** (self.request.retries + 1)
            upsert_job(
                {
                    "job_id": job_id,
                    "status": "queued",
                    "progress": 0,
                    "stage": "queued",
                    "job_type": "render_scene",
                    "message": f"Retrying after error: {exc}",
                    "result": None,
                }
            )
            raise self.retry(exc=exc, countdown=countdown)
        upsert_job(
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
        raise


@celery_app.task(bind=True, max_retries=2, default_retry_delay=5)
def task_assemble_movie(self, job_id: str, assemble_config: dict):
    try:
        return execute_assemble_movie(job_id, assemble_config)
    except InterruptedError:
        return None
    except Exception as exc:
        if self.request.retries < self.max_retries:
            countdown = 2 ** (self.request.retries + 1)
            raise self.retry(exc=exc, countdown=countdown)
        upsert_job(
            {
                "job_id": job_id,
                "status": "failed",
                "progress": 0,
                "stage": "failed",
                "job_type": "assemble_movie",
                "message": str(exc),
                "result": None,
            }
        )
        raise


def _run_local_with_retries(fn, job_id: str, payload: dict, job_type: str):
    for attempt in range(3):
        if is_job_cancelled(job_id):
            return
        try:
            fn(job_id, payload)
            return
        except InterruptedError:
            return
        except Exception as exc:
            if attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            upsert_job(
                {
                    "job_id": job_id,
                    "status": "failed",
                    "progress": 0,
                    "stage": "failed",
                    "job_type": job_type,
                    "message": str(exc),
                    "result": None,
                }
            )


def dispatch_render_scene(job_id: str, scene_config: dict):
    if should_use_celery():
        task_render_scene.delay(job_id, scene_config)
    else:
        t = threading.Thread(
            target=_run_local_with_retries,
            args=(execute_render_scene, job_id, scene_config, "render_scene"),
            daemon=True,
        )
        t.start()


def dispatch_assemble_movie(job_id: str, assemble_config: dict):
    if should_use_celery():
        task_assemble_movie.delay(job_id, assemble_config)
    else:
        t = threading.Thread(
            target=_run_local_with_retries,
            args=(execute_assemble_movie, job_id, assemble_config, "assemble_movie"),
            daemon=True,
        )
        t.start()


def execute_ai_shot(job_id: str, shot_config: dict):
    from blender_runner import BASE_DIR
    from video_providers import get_provider

    ai_shots_dir = BASE_DIR / "data" / "ai_shots"
    ai_shots_dir.mkdir(parents=True, exist_ok=True)

    provider = get_provider(shot_config["provider_id"])
    job = {
        "job_id": job_id,
        "status": "running",
        "progress": 10,
        "stage": "ai_video_submit",
        "job_type": "ai_shot",
        "message": f"Submitting shot to {provider.display_name}...",
        "result": None,
    }
    upsert_job(job)

    provider_job_id = provider.submit_job(
        prompt=shot_config["prompt"],
        duration_seconds=int(shot_config.get("duration_seconds", 5)),
    )

    for _ in range(120):
        if is_job_cancelled(job_id):
            return None
        st = provider.get_status(provider_job_id)
        if st.get("status") == "completed":
            break
        if st.get("status") == "failed":
            raise RuntimeError(st.get("error") or "AI video generation failed")
        job["progress"] = min(80, job["progress"] + 5)
        job["stage"] = "ai_video_generating"
        job["message"] = f"Generating AI shot ({provider.display_name})..."
        upsert_job(job)
        time.sleep(3)

    out_name = f"ai_{shot_config['scene_id']}_{job_id[:6]}.mp4"
    out_path = ai_shots_dir / out_name
    provider.download_result(provider_job_id, out_path)

    url = save_artifact(out_path, f"ai_shots/{out_name}", f"/api/ai-shots/{out_name}")
    result = {
        "scene_id": shot_config["scene_id"],
        "source": "ai_video",
        "provider_id": provider.provider_id,
        "video_filename": out_name,
        "video_path": str(out_path),
        "url": url,
    }
    job["status"] = "completed"
    job["progress"] = 100
    job["stage"] = "completed"
    job["message"] = "AI shot generation complete"
    job["result"] = result
    upsert_job(job)
    return result


def dispatch_ai_shot(job_id: str, shot_config: dict):
    t = threading.Thread(
        target=_run_local_with_retries,
        args=(execute_ai_shot, job_id, shot_config, "ai_shot"),
        daemon=True,
    )
    t.start()
