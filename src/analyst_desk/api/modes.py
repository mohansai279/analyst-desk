"""Which model the web app uses, and how to find out what is available.

Four ways to run (the page lets you pick):
  offline - no model. Growth charts and SEC facts only; research notes come back as empty skeletons.
  paid    - your own OpenRouter key with credit, using the models in config.yaml (the tested setup).
  free    - OpenRouter models that cost nothing (still needs a key, but no credit).
  local   - a model on this computer through Ollama. No internet, no key.
Nothing here writes a key to disk: a key pasted in the page lives only in this server process.
"""
import re

import httpx

from analyst_desk import config

OLLAMA = "http://localhost:11434"
FREE_PREF = [r"llama-3\.3-70b", r"gpt-oss-120b", r"qwen.*(72|32|30)b", r"deepseek", r"gemma-?3", r"mistral", r"llama"]
LOCAL_PREF = [r"qwen2\.5.*(14|32|72)b", r"qwen3", r"llama3\.[123]", r"mistral", r"gemma", r"phi"]


def _base() -> str:
    return config.load()["openrouter_base_url"].rstrip("/")


def _get(url: str, key: str | None = None, timeout: float = 8.0) -> httpx.Response:
    return httpx.get(url, headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=timeout)


def key_status(key: str | None) -> dict:
    """Does this OpenRouter key work, and does it have credit? Never raises."""
    if not key:
        return {"connected": False, "has_credit": None, "remaining": None, "error": "no key"}
    try:
        r = _get(_base() + "/key", key)
        if r.status_code in (401, 403):
            return {"connected": False, "has_credit": None, "remaining": None, "error": "OpenRouter rejected this key"}
        r.raise_for_status()
        d = r.json().get("data", {})
        remaining = d.get("limit_remaining")                      # per-key spending limit, when one is set
        try:                                                      # account-wide credit
            c = _get(_base() + "/credits", key)
            if c.status_code == 200:
                cd = c.json().get("data", {})
                acct = float(cd.get("total_credits", 0)) - float(cd.get("total_usage", 0))
                remaining = acct if remaining is None else min(float(remaining), acct)
        except Exception:
            pass
        return {"connected": True, "has_credit": None if remaining is None else remaining > 0.005,
                "remaining": None if remaining is None else round(float(remaining), 4), "error": None}
    except Exception as e:
        return {"connected": False, "has_credit": None, "remaining": None, "error": f"could not reach OpenRouter ({type(e).__name__})"}


def _rank(ids: list[str], prefs: list[str]) -> list[str]:
    def score(i: str) -> int:
        for n, p in enumerate(prefs):
            if re.search(p, i, re.I):
                return n
        return len(prefs)
    return sorted(ids, key=score)                                 # stable: ties keep the order the source gave


def free_models() -> list[str]:
    """OpenRouter models whose prompt and completion price are both zero (text in, text out). Looked up live, never hard-coded."""
    try:
        r = _get(_base() + "/models")
        r.raise_for_status()
        ids = []
        for m in r.json().get("data", []):
            p = m.get("pricing", {})
            mod = (m.get("architecture") or {}).get("modality", "text->text")
            if str(p.get("prompt")) in ("0", "0.0") and str(p.get("completion")) in ("0", "0.0") and mod.endswith("->text") and mod.startswith("text") \
                    and (m.get("context_length") or 0) >= 16000:
                ids.append(m["id"])
        return _rank(ids, FREE_PREF)[:15]
    except Exception:
        return []


def local_models() -> dict:
    try:
        r = _get(OLLAMA + "/api/tags", timeout=2.5)
        r.raise_for_status()
        names = [m["name"] for m in r.json().get("models", []) if "embed" not in m["name"].lower()]
        return {"reachable": True, "models": _rank(names, LOCAL_PREF)}
    except Exception:
        return {"reachable": False, "models": []}
