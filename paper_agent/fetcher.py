from __future__ import annotations

import re
from pathlib import Path

import requests

from .models import Paper


def safe_stem(text: str, max_len: int = 90) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._")
    return text[:max_len] or "paper"


def download_pdf(paper: Paper, output_dir: Path, timeout: int = 90) -> Path | None:
    if not paper.pdf_url:
        return None
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{safe_stem(paper.paper_id)}_{safe_stem(paper.title, 60)}.pdf"
    if path.exists() and path.stat().st_size > 0:
        return path
    headers = {"User-Agent": "ai-paper-agent/0.1"}
    response = requests.get(paper.pdf_url, headers=headers, timeout=timeout)
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    if "pdf" not in content_type and not response.content.startswith(b"%PDF"):
        return None
    path.write_bytes(response.content)
    return path
