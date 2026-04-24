from __future__ import annotations

import json
from pathlib import Path

from ..storage import PaperStore
from .schemas import AnnotationCandidate


def export_annotation_batch(store: PaperStore, output_path: Path, limit: int = 50) -> Path:
    """Export ranked papers as JSONL for expert triage annotation."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for paper, score in store.list_ranked(limit):
        rows.append(
            AnnotationCandidate(
                paper_id=paper.paper_id,
                title=paper.title,
                abstract=paper.abstract,
                source=paper.source,
                source_url=paper.source_url,
                pdf_url=paper.pdf_url,
                authors=paper.authors,
                model_score=score.final_score if score else None,
                model_priority=score.priority if score else None,
                model_reasons=score.reasons if score else [],
            ).to_dict()
        )
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return output_path
