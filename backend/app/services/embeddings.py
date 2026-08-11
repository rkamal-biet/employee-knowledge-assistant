"""OpenAI embedding helpers + text chunking."""
from openai import OpenAI

from backend.app.config import get_settings

settings = get_settings()
_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    resp = get_client().embeddings.create(model=settings.embedding_model, input=texts)
    return [d.embedding for d in resp.data]


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    """Simple word-based chunking with overlap."""
    words = text.split()
    if not words:
        return []
    chunks = []
    step = max(chunk_size - overlap, 1)
    for start in range(0, len(words), step):
        piece = " ".join(words[start : start + chunk_size])
        if piece.strip():
            chunks.append(piece)
        if start + chunk_size >= len(words):
            break
    return chunks
