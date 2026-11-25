"""OpenRouter embeddings (OpenAI-compatible /embeddings). Batched, retried, resumable on disk."""
from __future__ import annotations

import os
import time
from pathlib import Path

import httpx
import numpy as np

from analyst_desk import config

MAX_CHARS = 6000   # ~1500 tokens; passages are mostly < 2000 chars, tables can be longer


class Embedder:
    def __init__(self, model: str | None = None, post=None):
        cfg = config.load()
        self.model = model or cfg["models"]["embeddings"]
        self.url = cfg["openrouter_base_url"].rstrip("/") + "/embeddings"
        self._post = post or self._http_post

    def _http_post(self, payload: dict) -> dict:
        key = os.environ["OPENROUTER_API_KEY"]
        for attempt in range(6):
            try:
                r = httpx.post(self.url, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=120)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(f"{r.status_code}", request=r.request, response=r)
                r.raise_for_status()
                return r.json()
            except (httpx.HTTPError, httpx.TransportError):
                if attempt == 5:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError("unreachable")

    def embed(self, texts: list[str]) -> np.ndarray:
        data = self._post({"model": self.model, "input": [t[:MAX_CHARS] for t in texts]})["data"]
        data = sorted(data, key=lambda d: d["index"])
        v = np.asarray([d["embedding"] for d in data], dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True).clip(1e-9)   # unit vectors: dot product = cosine


def embed_all(passages: list[dict], out_dir: Path, embedder: Embedder, batch: int = 64, log=print) -> np.ndarray:
    """Embed every passage; progress is saved in shards so an interrupted run resumes where it stopped."""
    out_dir.mkdir(parents=True, exist_ok=True)
    shard_size = 2048
    shards = []
    t0 = time.time()
    for s in range(0, len(passages), shard_size):
        f = out_dir / f"emb_{s // shard_size:05d}.npy"
        if f.exists():
            shards.append(f); continue
        chunk = passages[s:s + shard_size]
        vecs = np.concatenate([embedder.embed([p["text"] for p in chunk[i:i + batch]]) for i in range(0, len(chunk), batch)])
        np.save(f, vecs.astype(np.float16))
        shards.append(f)
        done = min(s + shard_size, len(passages))
        log(f"  embedded {done}/{len(passages)}  ({time.time() - t0:.0f}s)")
    return np.concatenate([np.load(f) for f in shards])
