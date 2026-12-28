"""Calls to a language model through GitHub Models (free inside GitHub Actions).

Any OpenAI-compatible endpoint works: set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.
By default it uses GitHub Models with the workflow's GITHUB_TOKEN.
"""
from __future__ import annotations

import json
import os
import re
import time

DEFAULT_BASE = "https://models.github.ai/inference"
DEFAULT_MODEL = "openai/gpt-4.1-mini"


class BudgetExceeded(RuntimeError):
    pass


class LLM:
    def __init__(self, max_calls: int = 40):
        from openai import OpenAI

        self.model = os.environ.get("LLM_MODEL") or DEFAULT_MODEL
        self.client = OpenAI(
            base_url=os.environ.get("LLM_BASE_URL") or DEFAULT_BASE,
            api_key=os.environ.get("LLM_API_KEY") or os.environ["GITHUB_TOKEN"],
        )
        self.max_calls = max_calls
        self.calls = 0

    def json(self, system: str, user: str, max_tokens: int = 2500) -> dict:
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"stopped after {self.calls} model calls (daily cap)")
        self.calls += 1
        delay = 20
        for attempt in range(4):
            try:
                r = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": user}],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                    max_tokens=max_tokens,
                )
                return parse_json(r.choices[0].message.content or "{}")
            except Exception as e:  # rate limits and short outages
                msg = str(e)
                if attempt < 3 and ("429" in msg or "rate" in msg.lower() or "timeout" in msg.lower()):
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise
        return {}


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {}


class FakeLLM:
    """Returns canned answers, for tests. `handler(system, user)` -> dict."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = 0
        self.max_calls = 999
        self.model = "fake"

    def json(self, system: str, user: str, max_tokens: int = 2500) -> dict:
        self.calls += 1
        return self.handler(system, user)
