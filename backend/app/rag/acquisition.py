"""Explicit PDF acquisition with bounded redirects and immutable source bytes."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urljoin

import httpx

from app.rag.config import official_url

MAX_BYTES = 40 * 1024 * 1024


def validate_pdf(payload, expected=None):
    if len(payload) > MAX_BYTES or not payload.startswith(b"%PDF-") or b"%%EOF" not in payload[-4096:]:
        raise ValueError("Invalid or oversized PDF")
    digest = sha256(payload).hexdigest()
    if expected and digest != expected:
        raise ValueError("Official PDF hash differs from the pinned source")
    return digest


def acquire(source, raw: Path, manifests: Path, client=None):
    path = raw / source.local_file_path
    manifest = manifests / f"{source.source_id}.json"
    if path.is_symlink() or manifest.is_symlink():
        raise ValueError("Symlinked source storage is prohibited")
    previous = json.loads(manifest.read_text()) if manifest.exists() else None
    if path.exists():
        if not source.sha256 and not previous:
            raise ValueError("Manual placement requires an independently verified pinned SHA-256")
        digest = validate_pdf(path.read_bytes(), source.sha256 or (previous or {}).get("sha256"))
        if previous and previous.get("source_url") == source.source_url:
            official_url(previous["final_url"])
            return previous
        final_url, method = source.source_url, "manual"
    else:
        final_url, method = source.source_url, "download"
        with httpx.Client(timeout=20, transport=httpx.HTTPTransport(retries=2)) as owned:
            for _ in range(5):
                with (client or owned).stream("GET", official_url(final_url), follow_redirects=False) as response:
                    if response.is_redirect:
                        final_url = urljoin(final_url, response.headers["location"])
                        continue
                    response.raise_for_status()
                    if response.headers.get("content-type", "").split(";")[0] not in ("application/pdf", "application/octet-stream"):
                        raise ValueError("Unexpected regulatory download content type")
                    payload = bytearray()
                    for piece in response.iter_bytes():
                        payload.extend(piece)
                        if len(payload) > MAX_BYTES:
                            raise ValueError("Regulatory download exceeds the byte limit")
                    break
            else:
                raise ValueError("Too many regulatory source redirects")
        digest = validate_pdf(payload, source.sha256)
        # A newly downloaded edition must never overwrite a previously recorded edition.
        if previous and previous["sha256"] != digest:
            raise ValueError("Register the changed official edition under a new source identifier")
        raw.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as target:
            target.write(payload)
    data = {"source_id": source.source_id, "source_url": source.source_url, "final_url": final_url,
            "sha256": digest, "method": method, "acquired_at": datetime.now(timezone.utc).isoformat()}
    manifests.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(data, indent=2) + "\n")
    return data
