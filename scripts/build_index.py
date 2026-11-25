"""Embed every passage via OpenRouter (resumable; safe to Ctrl-C and re-run). Output: data/index/emb_*.npy (float16)."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk import config  # noqa: F401  (loads .env)
from analyst_desk.retrieval.embed import Embedder, embed_all

passages = [json.loads(l) for l in open(ROOT / "data/passages.jsonl", encoding="utf-8")]
if "--limit" in sys.argv:
    passages = passages[: int(sys.argv[sys.argv.index("--limit") + 1])]
print(f"embedding {len(passages)} passages (resumable)...")
E = embed_all(passages, ROOT / "data/index", Embedder())
print("done:", E.shape)
