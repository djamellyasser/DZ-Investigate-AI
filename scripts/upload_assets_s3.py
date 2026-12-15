"""Upload existing synthetic and regulatory PDFs without replacing changed objects."""
from hashlib import sha256
from pathlib import Path

from botocore.exceptions import ClientError

from app.storage.objects import client

ROOT = Path(__file__).resolve().parents[1]


def upload_tree(directory: Path, prefix: str, bucket: str):
    if not directory.is_dir():
        raise FileNotFoundError(f"Required asset directory is missing: {directory}")
    uploaded = unchanged = 0
    store = client()
    for path in sorted(directory.glob("*.pdf")):
        digest = sha256(path.read_bytes()).hexdigest()
        key = f"{prefix}/{path.name}"
        try:
            head = store.head_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
                raise
            head = None
        if head:
            if head.get("Metadata", {}).get("sha256") != digest:
                raise RuntimeError(f"Existing object differs from source; refusing to overwrite {key}")
            unchanged += 1
            continue
        store.upload_file(str(path), bucket, key, ExtraArgs={"Metadata": {"sha256": digest},
                                                               "ContentType": "application/pdf"})
        uploaded += 1
    return uploaded, unchanged


def main():
    import os

    bucket = os.getenv("DZ_OBJECT_BUCKET")
    if not bucket:
        raise SystemExit("Set DZ_OBJECT_BUCKET and the S3 credentials before uploading documents.")
    totals = []
    for directory, prefix in ((ROOT / "data/regulatory/raw", "regulatory/raw"),
                              (ROOT / "data/enriched/documents", "enriched/documents")):
        totals.append((prefix, *upload_tree(directory, prefix, bucket)))
    for prefix, uploaded, unchanged in totals:
        print(f"{prefix}: uploaded={uploaded}, unchanged={unchanged}")


if __name__ == "__main__":
    main()
