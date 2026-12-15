"""Pinned dense encoder shared by ingestion and explicit research commands."""
from functools import lru_cache
from hashlib import sha256
import json

MODEL = "BAAI/bge-m3"
DIMENSION = 1024


def configuration_hash(settings):
    return sha256(f"{MODEL}:{settings.revision}:{settings.max_length}:{settings.precision}:normalized-v1".encode()).hexdigest()


@lru_cache(maxsize=2)
def encoder(settings, *, local_only=True):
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
    if vectors.shape != (len(texts), DIMENSION):
        raise ValueError("Unexpected regulatory vector dimensions")
    return [json.dumps(row.tolist(), allow_nan=False) for row in vectors]
