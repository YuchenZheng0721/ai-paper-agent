from __future__ import annotations

from pathlib import Path

from ..models import ParsedPaper


class LocalTextParser:
    """Fallback parser for experiments when MinerU is unavailable."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir

    def parse_metadata_only(self, paper_id: str, title: str, abstract: str) -> ParsedPaper:
        paper_dir = self.output_dir / paper_id.replace(":", "_")
        paper_dir.mkdir(parents=True, exist_ok=True)
        md_path = paper_dir / "metadata_only.md"
        md_path.write_text(
            f"# {title}\n\n## Abstract\n\n{abstract}\n",
            encoding="utf-8",
        )
        return ParsedPaper(
            paper_id=paper_id,
            markdown_path=str(md_path),
            parser="metadata_only",
        )
