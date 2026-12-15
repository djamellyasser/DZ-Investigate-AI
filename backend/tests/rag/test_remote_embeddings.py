from app.rag.embeddings import DIMENSION, RemoteEmbeddingClient


def test_remote_embeddings_are_dimension_checked_and_normalized(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": [{"index": 0, "embedding": [3.0] + [0.0] * (DIMENSION - 1)}]}

    def post(url, headers, json, timeout):
        captured.update(url=url, headers=headers, json=json)
        return Response()

    monkeypatch.setattr("app.rag.embeddings.httpx.post", post)
    model = RemoteEmbeddingClient("https://embed.example/v1/embeddings", "BAAI/bge-m3", "revision")
    rows = model.encode(["query"])
    assert captured["json"]["input"] == ["query"]
    assert len(rows[0]) == DIMENSION and rows[0][0] == 1.0


def test_local_file_storage_fallback_and_key_validation(tmp_path):
    from app.storage.objects import ObjectStorageError, read_bytes

    path = tmp_path / "source.pdf"
    path.write_bytes(b"original")
    assert read_bytes("regulatory/raw/source.pdf", local_path=path) == b"original"
    try:
        read_bytes("../secret", local_path=path)
    except ObjectStorageError:
        pass
    else:
        raise AssertionError("Unsafe object key was accepted")
