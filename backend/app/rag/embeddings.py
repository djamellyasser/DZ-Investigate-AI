"""Pinned dense encoder shared by ingestion and explicit research commands."""
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from urllib.parse import urlsplit

import httpx

MODEL = "BAAI/bge-m3"
DIMENSION = 1024


class RemoteEmbeddingClient:
    """OpenAI-compatible remote encoder pinned to the corpus' BGE-M3 revision."""
    def __init__(self, endpoint, model, revision):
        self.endpoint, self.model, self.revision = endpoint, model, revision
        self.api_key = os.getenv("DZ_EMBEDDING_API_KEY", "")

    def encode(self, texts, **_):
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            response = httpx.post(self.endpoint, headers=headers,
                json={"model": self.model, "input": list(texts), "encoding_format": "float"}, timeout=45)
            response.raise_for_status()
            data = response.json()["data"]
            rows = [item["embedding"] for item in sorted(data, key=lambda item: item.get("index", 0))]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("The configured remote BGE-M3 embedding service failed.") from exc
        if len(rows) != len(texts):
            raise ValueError("The remote embedding service returned an unexpected row count.")
        normalized = []
        for row in rows:
            if len(row) != DIMENSION:
                raise ValueError("The remote embedding dimension does not match the indexed corpus.")
            values = [float(value) for value in row]
            magnitude = math.sqrt(sum(value * value for value in values))
            if magnitude <= 0 or not all(math.isfinite(value) for value in values):
                raise ValueError("The remote embedding vector is invalid.")
            normalized.append([value / magnitude for value in values])
        return normalized


def configuration_hash(settings):
    return sha256(f"{MODEL}:{settings.revision}:{settings.max_length}:{settings.precision}:normalized-v1".encode()).hexdigest()


@lru_cache(maxsize=2)
def encoder(settings, *, local_only=True):
    endpoint = os.getenv("DZ_EMBEDDING_API_URL")
    if endpoint:
        parsed_endpoint = urlsplit(endpoint)
        if parsed_endpoint.scheme not in ({"https"} if os.getenv("VERCEL") == "1" else {"http", "https"}) or not parsed_endpoint.netloc:
            raise ValueError("The remote embedding endpoint must be a valid HTTPS URL in production.")
        model = os.getenv("DZ_EMBEDDING_MODEL_ID", MODEL)
        revision = os.getenv("DZ_EMBEDDING_REVISION", "")
        if model != MODEL or revision != settings.revision:
            raise ValueError("Remote embedding model and revision must match the indexed BGE-M3 corpus.")
        return RemoteEmbeddingClient(endpoint, model, revision)
    if os.getenv("VERCEL") == "1" and not local_only:
        raise RuntimeError("Configure DZ_EMBEDDING_API_URL and the indexed BGE-M3 revision, or disable dense retrieval.")
    from huggingface_hub import snapshot_download
    from sentence_transformers import SentenceTransformer

    snapshot = snapshot_download(MODEL, revision=settings.revision, local_files_only=local_only,
                                 allow_patterns=["*.json", "1_Pooling/*", "sentencepiece.bpe.model", "pytorch_model.bin"],
                                 ignore_patterns=["onnx/*"])
    device = settings.device
    if device.startswith("cuda"):
        import torch
        if not torch.cuda.is_available():
            device = "cpu"
    model = SentenceTransformer(snapshot, device=device,
                                local_files_only=True, trust_remote_code=False,
                                model_kwargs={"dtype": settings.precision, "use_safetensors": False})
    model.max_seq_length = settings.max_length
    if model.get_sentence_embedding_dimension() != DIMENSION:
        raise ValueError("Unexpected BGE-M3 dimension")
    return model


def encode(model, texts, settings):
    vectors = model.encode(texts, batch_size=settings.batch_size, normalize_embeddings=True,
                           show_progress_bar=False)
    rows = vectors.tolist() if hasattr(vectors, "tolist") else vectors
    if len(rows) != len(texts) or any(len(row) != DIMENSION for row in rows):
        raise ValueError("Unexpected regulatory vector dimensions")
    return [json.dumps(row, allow_nan=False) for row in rows]
