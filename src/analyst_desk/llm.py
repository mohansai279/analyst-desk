"""OpenRouter chat client: retries, token accounting, hard budget stop, JSON helper. `post` is injectable for tests."""
from __future__ import annotations

import json
import os
import sys
import re
import time

import httpx

from analyst_desk import config


class BudgetExceeded(Exception):
    pass


class LLM:
    def __init__(self, post=None, budget_tokens: int | None = None, verbose: bool = False):
        self.verbose = verbose
        cfg = config.load()
        self.models = cfg["models"]
        self.url = cfg["openrouter_base_url"].rstrip("/") + "/chat/completions"
        self.budget = budget_tokens if budget_tokens is not None else cfg["budget"]["tokens_per_note"]
        self.tokens = 0
        self.calls = 0
        self._post = post or self._http_post

    def _http_post(self, payload: dict) -> dict:
        key = os.environ["OPENROUTER_API_KEY"]
        for attempt in range(5):
            try:
                r = httpx.post(self.url, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=httpx.Timeout(120, connect=15))
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(str(r.status_code), request=r.request, response=r)
                r.raise_for_status()
                return r.json()
            except (httpx.HTTPError, httpx.TransportError):
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError("unreachable")

    def chat(self, role: str, system: str, user: str, as_json: bool = False) -> str:
        """role is a key in config models: supervisor | specialist | judge | guard."""
        if self.tokens >= self.budget:
            raise BudgetExceeded(f"token budget exhausted ({self.tokens}/{self.budget})")
        payload = {"model": self.models[role],
                   "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]}   # empty system allowed (Llama Guard)
        if as_json:
            payload["response_format"] = {"type": "json_object"}
        if "gpt-5" in payload["model"]:
            payload["reasoning"] = {"effort": "low"}          # reasoning models are slow; low effort is enough here
        t0 = time.time()
        data = self._post(payload)
        self.calls += 1
        used = int(data.get("usage", {}).get("total_tokens", 0))
        self.tokens += used
        if self.verbose:
            print(f"  [llm] {role:10s} {payload['model']:32s} {time.time() - t0:5.1f}s  {used} tokens", file=sys.stderr, flush=True)
        return data["choices"][0]["message"]["content"] or ""

    def json(self, role: str, system: str, user: str) -> dict:
        raw = self.chat(role, system + "\nReply with a single JSON object only.", user, as_json=True)
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            return {}
