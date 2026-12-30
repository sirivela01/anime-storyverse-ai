from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class MissingProviderKeyError(RuntimeError):
    """Raised when a video provider API key is not configured."""


class VideoProvider(ABC):
    provider_id: str = ""
    display_name: str = ""
    env_var: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        pass

    @abstractmethod
    def submit_job(
        self,
        prompt: str,
        duration_seconds: int = 5,
        image_path: Optional[Path] = None,
    ) -> str:
        pass

    @abstractmethod
    def get_status(self, provider_job_id: str) -> dict:
        pass

    @abstractmethod
    def download_result(self, provider_job_id: str, output_path: Path) -> Path:
        pass
