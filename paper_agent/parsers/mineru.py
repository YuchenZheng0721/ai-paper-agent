from __future__ import annotations

import json
import os
import time
import zipfile
from pathlib import Path
from typing import Any

import requests

from ..models import ParsedPaper


class MinerUPrecisionParser:
    """MinerU precision API client using /api/v4 signed upload flow."""

    base_url = "https://mineru.net/api/v4"

    def __init__(
        self,
        token: str,
        output_dir: Path,
        model_version: str = "vlm",
        enable_formula: bool = True,
        enable_table: bool = True,
        language: str = "en",
        poll_seconds: int = 5,
        timeout_seconds: int = 600,
    ):
        if not token:
            raise ValueError("MinerU token is required for precision parsing")
        self.token = token
        self.output_dir = output_dir
        self.model_version = model_version
        self.enable_formula = enable_formula
        self.enable_table = enable_table
        self.language = language
        self.poll_seconds = poll_seconds
        self.timeout_seconds = timeout_seconds

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }

    def parse_file(self, paper_id: str, pdf_path: Path) -> ParsedPaper:
        paper_dir = self.output_dir / _safe_id(paper_id)
        paper_dir.mkdir(parents=True, exist_ok=True)
        batch_id, upload_url = self._request_upload_url(pdf_path.name)
        self._upload_file(upload_url, pdf_path)
        result = self._wait_for_batch(batch_id)
        zip_url = result.get("full_zip_url")
        if not zip_url:
            raise RuntimeError(f"MinerU result missing full_zip_url for {paper_id}: {result}")
        zip_path = self._download_zip(zip_url, paper_dir)
        self._extract_zip(zip_path, paper_dir)
        md_path = _find_first(paper_dir, "*.md")
        if not md_path:
            raise RuntimeError(f"MinerU did not produce markdown for {paper_id}")
        images_dir = _find_dir(paper_dir, "images")
        manifest = paper_dir / "mineru_result.json"
        manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return ParsedPaper(
            paper_id=paper_id,
            markdown_path=str(md_path),
            images_dir=str(images_dir) if images_dir else "",
            json_path=str(manifest),
            parser="mineru_precision",
        )

    def _request_upload_url(self, filename: str) -> tuple[str, str]:
        payload = {
            "files": [{"name": filename, "data_id": filename}],
            "model_version": self.model_version,
            "enable_formula": self.enable_formula,
            "enable_table": self.enable_table,
            "language": self.language,
        }
        response = requests.post(
            f"{self.base_url}/file-urls/batch",
            headers=self.headers,
            json=payload,
            timeout=45,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            raise RuntimeError(f"MinerU upload URL request failed: {body}")
        data = body["data"]
        return data["batch_id"], data["file_urls"][0]

    @staticmethod
    def _upload_file(upload_url: str, pdf_path: Path) -> None:
        with pdf_path.open("rb") as handle:
            response = requests.put(upload_url, data=handle, timeout=300)
        if response.status_code not in {200, 201}:
            raise RuntimeError(f"MinerU signed upload failed: HTTP {response.status_code} {response.text[:300]}")

    def _wait_for_batch(self, batch_id: str) -> dict[str, Any]:
        started = time.time()
        url = f"{self.base_url}/extract-results/batch/{batch_id}"
        while time.time() - started < self.timeout_seconds:
            response = requests.get(url, headers=self.headers, timeout=45)
            response.raise_for_status()
            body = response.json()
            if body.get("code") != 0:
                raise RuntimeError(f"MinerU batch query failed: {body}")
            items = body.get("data", {}).get("extract_result", [])
            if items:
                item = items[0]
                state = item.get("state")
                if state == "done":
                    return item
                if state == "failed":
                    raise RuntimeError(f"MinerU parse failed: {item.get('err_msg')}")
            time.sleep(self.poll_seconds)
        raise TimeoutError(f"MinerU parse timed out for batch {batch_id}")

    @staticmethod
    def _download_zip(zip_url: str, output_dir: Path) -> Path:
        response = requests.get(zip_url, timeout=180)
        response.raise_for_status()
        zip_path = output_dir / "mineru_result.zip"
        zip_path.write_bytes(response.content)
        return zip_path

    @staticmethod
    def _extract_zip(zip_path: Path, output_dir: Path) -> None:
        with zipfile.ZipFile(zip_path, "r") as archive:
            archive.extractall(output_dir)
        zip_path.unlink(missing_ok=True)


def _safe_id(value: str) -> str:
    return value.replace(":", "_").replace("/", "_").replace("\\", "_")


def _find_first(root: Path, pattern: str) -> Path | None:
    matches = sorted(root.rglob(pattern), key=lambda p: len(str(p)))
    return matches[0] if matches else None


def _find_dir(root: Path, name: str) -> Path | None:
    for path in root.rglob(name):
        if path.is_dir():
            return path
    return None
