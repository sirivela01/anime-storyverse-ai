import os
from dotenv import load_dotenv
from celery import Celery

from blender_runner import BASE_DIR

load_dotenv(BASE_DIR / ".env")

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0").strip()
USE_LOCAL_THREADS = os.environ.get("USE_LOCAL_THREADS", "true").strip().lower() in (
    "1",
    "true",
    "yes",
)

celery_app = Celery(
    "anime_storyverse",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


def is_redis_available() -> bool:
    try:
        import redis

        r = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=0.4, socket_timeout=0.4)
        return bool(r.ping())
    except Exception:
        return False


def should_use_celery() -> bool:
    if USE_LOCAL_THREADS:
        return False
    return is_redis_available()
