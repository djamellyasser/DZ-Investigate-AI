"""S3-compatible source document storage with a local-development fallback."""
from functools import lru_cache
import os
from pathlib import Path


class ObjectStorageError(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.getenv("DZ_OBJECT_BUCKET"))


@lru_cache(maxsize=1)
def client():
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=os.getenv("DZ_OBJECT_ENDPOINT_URL") or None,
                        region_name=os.getenv("AWS_REGION") or "us-east-1",
                        config=Config(connect_timeout=3, read_timeout=15,
                                      retries={"max_attempts": 2, "mode": "standard"}))


def read_bytes(key: str, *, local_path: Path | None = None) -> bytes:
    if not key or key.startswith("/") or ".." in Path(key).parts:
        raise ObjectStorageError("Invalid object key.")
    bucket = os.getenv("DZ_OBJECT_BUCKET")
    if bucket:
        try:
            response = client().get_object(Bucket=bucket, Key=key)
            body = response["Body"]
            try:
                return body.read()
            finally:
                body.close()
        except Exception as exc:
            raise ObjectStorageError("The configured document object is unavailable.") from exc
    if os.getenv("VERCEL") == "1":
        raise ObjectStorageError("Persistent document storage is not configured.")
    if local_path is None or local_path.is_symlink() or not local_path.is_file():
        raise ObjectStorageError("The document is unavailable.")
    return local_path.read_bytes()


def check_storage(*, required=False) -> str:
    bucket = os.getenv("DZ_OBJECT_BUCKET")
    if not bucket:
        if required or os.getenv("VERCEL") == "1":
            raise ObjectStorageError("Persistent document storage is not configured.")
        return "local"
    try:
        client().head_bucket(Bucket=bucket)
    except Exception as exc:
        raise ObjectStorageError("The configured document storage is unavailable.") from exc
    return "ready"
