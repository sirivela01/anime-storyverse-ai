import os
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

from blender_runner import BASE_DIR
from video_providers.base import MissingProviderKeyError, VideoProvider


class KlingVideoProvider(VideoProvider):
    provider_id = "kling"
    display_name = "Kling AI"
    env_var = "KLING_API_KEY"

    def _get_key(self) -> str:
        load_dotenv(BASE_DIR / ".env")
        return os.environ.get("KLING_API_KEY", "").strip()

    def _base_url(self) -> str:
        return os.environ.get("KLING_API_BASE", "https://api.klingai.com").rstrip("/")

    def is_configured(self) -> bool:
        k = self._get_key()
        return bool(k and k != "your_kling_api_key_here")

    def submit_job(
        self,
        prompt: str,
        duration_seconds: int = 5,
        image_path: Optional[Path] = None,
    ) -> str:
        if not self.is_configured():
            raise MissingProviderKeyError(
                "KLING_API_KEY is not configured. Add KLING_API_KEY=... to backend/.env."
            )
        headers = {"Authorization": f"Bearer {self._get_key()}", "Content-Type": "application/json"}
        payload = {
            "prompt": prompt,
            "duration": "5" if duration_seconds <= 5 else "10",
            "aspect_ratio": "16:9",
        }
        resp = requests.post(
            f"{self._base_url()}/v1/videos/text2video",
            headers=headers,
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        task_id = data.get("data", {}).get("task_id")
        if not task_id:
            raise RuntimeError(f"Unexpected Kling response: {data}")
        return str(task_id)

    def get_status(self, provider_job_id: str) -> dict:
        if not self.is_configured():
            raise MissingProviderKeyError("KLING_API_KEY is not configured.")
        headers = {"Authorization": f"Bearer {self._get_key()}"}
        resp = requests.get(
            f"{self._base_url()}/v1/videos/text2video/{provider_job_id}",
            headers=headers,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})
        st = (data.get("task_status") or "").lower()
        if st == "succeed":
            return {"status": "completed", "done": True, "result": data}
        if st == "failed":
            return {"status": "failed", "done": True, "error": data.get("task_status_msg")}
        return {"status": "running", "done": False}

    def download_result(self, provider_job_id: str, output_path: Path) -> Path:
        st = self.get_status(provider_job_id)
        if st.get("status") != "completed":
            raise RuntimeError("Kling video not ready.")
        videos = st.get("result", {}).get("task_result", {}).get("videos", [])
        if not videos or not videos[0].get("url"):
            raise RuntimeError("Kling response missing video URL.")
        r = requests.get(videos[0]["url"], stream=True, timeout=60)
        r.raise_for_status()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(1024 * 256):
                f.write(chunk)
        return output_path
