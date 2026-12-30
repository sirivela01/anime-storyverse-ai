import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

from blender_runner import BASE_DIR
from video_providers.base import MissingProviderKeyError, VideoProvider


class VeoVideoProvider(VideoProvider):
    provider_id = "veo"
    display_name = "Google Veo"
    env_var = "GEMINI_API_KEY"

    def _get_key(self) -> str:
        load_dotenv(BASE_DIR / ".env")
        return os.environ.get("GEMINI_API_KEY", "").strip()

    def is_configured(self) -> bool:
        k = self._get_key()
        return bool(k and k != "your_gemini_api_key_here")

    def submit_job(
        self,
        prompt: str,
        duration_seconds: int = 5,
        image_path: Optional[Path] = None,
    ) -> str:
        if not self.is_configured():
            raise MissingProviderKeyError(
                "GEMINI_API_KEY is not configured for Google Veo. Set it in backend/.env."
            )
        model = os.environ.get("VEO_MODEL", "veo-2.0-generate-001").strip()
        client = genai.Client(api_key=self._get_key())
        op = client.models.generate_videos(
            model=model,
            prompt=prompt,
            config=types.GenerateVideosConfig(
                duration_seconds=max(5, min(8, int(duration_seconds))),
                aspect_ratio="16:9",
            ),
        )
        return op.name

    def get_status(self, provider_job_id: str) -> dict:
        if not self.is_configured():
            raise MissingProviderKeyError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=self._get_key())
        op = client.operations.get(types.GenerateVideosOperation(name=provider_job_id))
        if not op.done:
            return {"status": "running", "done": False}
        if op.error:
            return {"status": "failed", "done": True, "error": str(op.error)}
        return {"status": "completed", "done": True}

    def download_result(self, provider_job_id: str, output_path: Path) -> Path:
        if not self.is_configured():
            raise MissingProviderKeyError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=self._get_key())
        op = client.operations.get(types.GenerateVideosOperation(name=provider_job_id))
        if not op.done or not op.response or not op.response.generated_videos:
            raise RuntimeError("Veo video output not ready or empty.")
        video = op.response.generated_videos[0]
        client.files.download(file=video.video)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        video.video.save(str(output_path))
        return output_path
