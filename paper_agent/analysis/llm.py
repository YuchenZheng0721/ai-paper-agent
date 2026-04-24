from __future__ import annotations

import json
from dataclasses import dataclass

import requests


@dataclass(slots=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str
    temperature: float = 0.2
    max_output_tokens: int = 6000


class LLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config

    def complete(self, prompt: str) -> str:
        if not self.config.api_key:
            return self._offline_stub(prompt)
        if self.config.provider == "openai":
            return self._openai(prompt)
        if self.config.provider == "anthropic":
            return self._anthropic(prompt)
        if self.config.provider == "gemini":
            return self._gemini(prompt)
        raise ValueError(f"Unsupported LLM provider: {self.config.provider}")

    def _openai(self, prompt: str) -> str:
        url = self.config.base_url.rstrip("/") + "/responses"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "input": prompt,
            "temperature": self.config.temperature,
            "max_output_tokens": self.config.max_output_tokens,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=300)
        response.raise_for_status()
        body = response.json()
        if "output_text" in body:
            return body["output_text"]
        chunks = []
        for item in body.get("output", []):
            for content in item.get("content", []):
                if content.get("type") in {"output_text", "text"}:
                    chunks.append(content.get("text", ""))
        return "\n".join(chunks).strip()

    def _anthropic(self, prompt: str) -> str:
        url = self.config.base_url.rstrip("/") + "/messages"
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": self.config.max_output_tokens,
            "temperature": self.config.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        response = requests.post(url, headers=headers, json=payload, timeout=300)
        response.raise_for_status()
        body = response.json()
        return "\n".join(
            part.get("text", "")
            for part in body.get("content", [])
            if part.get("type") == "text"
        ).strip()

    def _gemini(self, prompt: str) -> str:
        model = self.config.model
        if model.startswith("models/"):
            model = model.split("/", 1)[1]
        base_url = self.config.base_url.rstrip("/") or "https://generativelanguage.googleapis.com/v1beta"
        url = f"{base_url}/models/{model}:generateContent"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": self.config.temperature,
                "maxOutputTokens": self.config.max_output_tokens,
            },
        }
        response = requests.post(
            url,
            params={"key": self.config.api_key},
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=300,
        )
        response.raise_for_status()
        body = response.json()
        chunks: list[str] = []
        for candidate in body.get("candidates", []):
            content = candidate.get("content", {})
            for part in content.get("parts", []):
                if "text" in part:
                    chunks.append(part["text"])
        return "\n".join(chunks).strip()

    @staticmethod
    def _offline_stub(prompt: str) -> str:
        title = "Offline analysis"
        for line in prompt.splitlines():
            if line.startswith("Title:"):
                title = line.replace("Title:", "").strip()
                break
        return (
            f"## Verdict\nOffline stub for `{title}`. Set an LLM API key to run full analysis.\n\n"
            "## Evidence from paper\nNot evaluated in offline mode.\n\n"
            "## What is missing\nFull model analysis is required.\n\n"
            "## Score signals\nUse heuristic ranking only.\n\n"
            "## Confidence\n0.1\n"
        )
