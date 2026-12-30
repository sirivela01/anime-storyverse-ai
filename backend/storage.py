import os
from pathlib import Path

from dotenv import load_dotenv

from blender_runner import BASE_DIR


def get_storage_backend() -> str:
    load_dotenv(BASE_DIR / ".env")
    return os.environ.get("STORAGE_BACKEND", "local").strip().lower()


def _get_s3_client():
    import boto3

    endpoint = os.environ.get("S3_ENDPOINT_URL", "").strip() or None
    access_key = os.environ.get("S3_ACCESS_KEY", "").strip()
    secret_key = os.environ.get("S3_SECRET_KEY", "").strip()
    region = os.environ.get("S3_REGION", "auto").strip() or "auto"
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )


def save_artifact(local_path: Path, s3_key: str, local_url: str) -> str:
    """
    Persist an output artifact.
    If STORAGE_BACKEND is 's3' or 'r2', uploads to bucket and returns a presigned URL.
    Otherwise returns local_url.
    """
    backend = get_storage_backend()
    if backend not in ("s3", "r2"):
        return local_url

    bucket = os.environ.get("S3_BUCKET", "").strip()
    if not bucket:
        return local_url

    client = _get_s3_client()
    client.upload_file(str(local_path), bucket, s3_key)
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": s3_key},
        ExpiresIn=86400,
    )
