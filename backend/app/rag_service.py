from collections import Counter
import math
import os
import re
from typing import Optional

from google import genai
from openai import OpenAI

EMBEDDING_MODEL = "gemini-embedding-001"
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"
_PLACEHOLDER_KEY = "your_gemini_api_key_here"
_OPENAI_PLACEHOLDER = "your_openai_api_key_here"
_PAGE_HEADER_RE = re.compile(r"(?:---\s*)?\[עמוד\s+(\d+)\](?:\s*---)?")
_TOKEN_RE = re.compile(r"[\w\u0590-\u05FF]+")


def _get_openai_embedding_client() -> Optional[OpenAI]:
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key == _OPENAI_PLACEHOLDER:
        return None
    return OpenAI(api_key=api_key)


def _get_embedding_client() -> Optional[genai.Client]:
    """Return a Gemini client when GEMINI_API_KEY is configured, else None."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == _PLACEHOLDER_KEY:
        return None
    return genai.Client(api_key=api_key)


def split_by_pages(raw_text: str) -> list[tuple[int, str]]:
    """Split policy text into (page_num, page_text) tuples using [עמוד X] markers."""
    matches = list(_PAGE_HEADER_RE.finditer(raw_text))
    if not matches:
        cleaned = raw_text.strip()
        return [(1, cleaned)] if cleaned else []

    pages: list[tuple[int, str]] = []
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
        page_body = raw_text[start:end].strip()
        if page_body:
            pages.append((page_num, page_body))
    return pages


def chunk_policy_pages(
    raw_text: str, chunk_size: int = 800, overlap: int = 150
) -> list[dict]:
    """Split policy pages into overlapping chunks preserving original page_num."""
    pages = split_by_pages(raw_text)
    chunks: list[dict] = []
    step = max(1, chunk_size - max(0, overlap))

    for page_num, page_text in pages:
        if len(page_text) <= chunk_size:
            chunks.append({"page_num": page_num, "text": page_text})
            continue

        pos = 0
        while pos < len(page_text):
            snippet = page_text[pos : pos + chunk_size].strip()
            if snippet:
                chunks.append({"page_num": page_num, "text": snippet})
            if pos + chunk_size >= len(page_text):
                break
            pos += step

    return chunks


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in _TOKEN_RE.findall(text) if len(tok) > 1]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts via OpenAI text-embedding-3-small, Gemini, or offline TF vectors."""
    if not texts:
        return []

    openai_client = _get_openai_embedding_client()
    if openai_client is not None:
        resp = openai_client.embeddings.create(
            model=OPENAI_EMBEDDING_MODEL,
            input=texts,
        )
        return [list(item.embedding) for item in resp.data]

    client = _get_embedding_client()
    if client is not None:
        result = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=texts,
        )
        return [list(emb.values) for emb in result.embeddings]

    tokenized = [_tokenize(t) for t in texts]
    vocab: dict[str, int] = {}
    for tokens in tokenized:
        for tok in tokens:
            if tok not in vocab:
                vocab[tok] = len(vocab)

    if not vocab:
        return [[0.0] for _ in texts]

    vectors: list[list[float]] = []
    dim = len(vocab)
    for tokens in tokenized:
        vec = [0.0] * dim
        counts = Counter(tokens)
        for tok, count in counts.items():
            vec[vocab[tok]] = float(count)
        vectors.append(vec)
    return vectors


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_relevant_chunks(
    raw_text: str, query: str, top_k: int = 5
) -> list[dict]:
    """Return top_k policy chunks most relevant to query with [עמוד X] tags."""
    chunks = chunk_policy_pages(raw_text)
    if not chunks:
        return []

    vectors = embed_texts([query] + [c["text"] for c in chunks])
    query_vec = vectors[0]
    chunk_vecs = vectors[1:]

    scored: list[dict] = []
    for chunk, vec in zip(chunks, chunk_vecs):
        score = _cosine_similarity(query_vec, vec)
        scored.append(
            {
                "page_num": chunk["page_num"],
                "page_tag": f"[עמוד {chunk['page_num']}]",
                "text": chunk["text"],
                "score": score,
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]

