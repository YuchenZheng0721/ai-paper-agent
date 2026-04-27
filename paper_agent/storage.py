from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import Paper, PaperScore, ParsedPaper, ReproAssessment, RoleAnalysis, TriageDecision, utc_now_iso


class PaperStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    def close(self) -> None:
        self.conn.close()

    def init_schema(self) -> None:
        self.conn.executescript(
            """
            create table if not exists papers (
              paper_id text primary key,
              title text not null,
              abstract text,
              authors_json text,
              source text,
              source_url text,
              pdf_url text,
              venue text,
              published text,
              updated text,
              doi text,
              code_url text,
              project_url text,
              categories_json text,
              raw_json text,
              discovered_at text,
              last_seen_at text
            );

            create table if not exists scores (
              paper_id text primary key,
              novelty real,
              evidence real,
              reproducibility real,
              engineering_value real,
              trend_relevance real,
              risk real,
              audience_fit real,
              final_score real,
              priority text,
              reasons_json text,
              scored_at text
            );

            create table if not exists parsed (
              paper_id text primary key,
              markdown_path text,
              images_dir text,
              json_path text,
              parser text,
              page_count integer,
              created_at text
            );

            create table if not exists role_analysis (
              id integer primary key autoincrement,
              paper_id text,
              role text,
              verdict text,
              confidence real,
              evidence_refs_json text,
              created_at text
            );

            create table if not exists artifacts (
              id integer primary key autoincrement,
              paper_id text,
              artifact_type text,
              path text,
              created_at text
            );

            create table if not exists feedback (
              id integer primary key autoincrement,
              paper_id text,
              signal text,
              note text,
              created_at text
            );

            create table if not exists triage (
              paper_id text primary key,
              decision text not null,
              score real,
              reasons_json text,
              judge_provider text,
              judge_model text,
              judge_verdict text,
              created_at text
            );

            create table if not exists repro (
              paper_id text primary key,
              code_risk real,
              data_risk real,
              compute_risk real,
              deps_risk real,
              overall_risk real,
              risk_score real,
              ease_score real,
              reasons_json text,
              evidence_json text,
              created_at text
            );

            create table if not exists recommendations (
              id integer primary key autoincrement,
              run_date text,
              paper_id text,
              rank integer,
              rank_score real,
              value_score real,
              ease_score real,
              risk_score real,
              reasons_json text,
              created_at text
            );
            """
        )
        self.conn.commit()

    def upsert_papers(self, papers: Iterable[Paper]) -> int:
        count = 0
        for paper in papers:
            self.conn.execute(
                """
                insert into papers (
                  paper_id, title, abstract, authors_json, source, source_url, pdf_url,
                  venue, published, updated, doi, code_url, project_url,
                  categories_json, raw_json, discovered_at, last_seen_at
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(paper_id) do update set
                  title=excluded.title,
                  abstract=excluded.abstract,
                  authors_json=excluded.authors_json,
                  source_url=excluded.source_url,
                  pdf_url=excluded.pdf_url,
                  venue=excluded.venue,
                  updated=excluded.updated,
                  doi=excluded.doi,
                  code_url=excluded.code_url,
                  project_url=excluded.project_url,
                  categories_json=excluded.categories_json,
                  raw_json=excluded.raw_json,
                  last_seen_at=excluded.last_seen_at
                """,
                (
                    paper.paper_id,
                    paper.title,
                    paper.abstract,
                    json.dumps(paper.authors, ensure_ascii=False),
                    paper.source,
                    paper.source_url,
                    paper.pdf_url,
                    paper.venue,
                    paper.published,
                    paper.updated,
                    paper.doi,
                    paper.code_url,
                    paper.project_url,
                    json.dumps(paper.categories, ensure_ascii=False),
                    json.dumps(paper.raw, ensure_ascii=False),
                    paper.discovered_at,
                    utc_now_iso(),
                ),
            )
            count += 1
        self.conn.commit()
        return count

    def list_papers(self, limit: int = 100, only_with_pdf: bool = False) -> list[Paper]:
        where = "where pdf_url != ''" if only_with_pdf else ""
        rows = self.conn.execute(
            f"select * from papers {where} order by published desc, discovered_at desc limit ?",
            (limit,),
        ).fetchall()
        return [self._row_to_paper(row) for row in rows]

    def stats(self) -> dict[str, int]:
        def count(sql: str) -> int:
            row = self.conn.execute(sql).fetchone()
            return int(row[0] or 0)

        return {
            "papers": count("select count(*) from papers"),
            "scored": count("select count(*) from scores"),
            "parsed": count("select count(*) from parsed"),
            "role_analyses": count("select count(*) from role_analysis"),
            "artifacts": count("select count(*) from artifacts"),
            "feedback": count("select count(*) from feedback"),
            "triage": count("select count(*) from triage"),
            "triage_deep_dive": count("select count(*) from triage where decision = 'deep_dive'"),
            "triage_skip": count("select count(*) from triage where decision = 'skip'"),
            "triage_sample": count("select count(*) from triage where decision = 'sample'"),
            "repro": count("select count(*) from repro"),
            "recommendations": count("select count(*) from recommendations"),
            "with_pdf": count("select count(*) from papers where pdf_url != ''"),
            "must_read": count("select count(*) from scores where priority = 'Must Read'"),
            "worth_skimming": count("select count(*) from scores where priority = 'Worth Skimming'"),
        }

    def upsert_recommendations(self, run_date: str, items: list[dict[str, object]]) -> None:
        # Simplest idempotency: delete then insert.
        self.conn.execute("delete from recommendations where run_date = ?", (run_date,))
        for item in items:
            self.conn.execute(
                """
                insert into recommendations (
                  run_date, paper_id, rank, rank_score, value_score, ease_score, risk_score,
                  reasons_json, created_at
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_date,
                    str(item.get("paper_id") or ""),
                    int(item.get("rank") or 0),
                    float(item.get("rank_score") or 0.0),
                    float(item.get("value_score") or 0.0),
                    float(item.get("ease_score") or 0.0),
                    float(item.get("risk_score") or 0.0),
                    json.dumps(item.get("reasons") or [], ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
        self.conn.commit()

    def list_recommendations(self, run_date: str, limit: int = 10) -> list[dict[str, object]]:
        rows = self.conn.execute(
            """
            select run_date, paper_id, rank, rank_score, value_score, ease_score, risk_score, reasons_json, created_at
            from recommendations
            where run_date = ?
            order by rank asc
            limit ?
            """,
            (run_date, limit),
        ).fetchall()
        out: list[dict[str, object]] = []
        for row in rows:
            out.append(
                {
                    "run_date": row["run_date"],
                    "paper_id": row["paper_id"],
                    "rank": row["rank"],
                    "rank_score": row["rank_score"] or 0.0,
                    "value_score": row["value_score"] or 0.0,
                    "ease_score": row["ease_score"] or 0.0,
                    "risk_score": row["risk_score"] or 0.0,
                    "reasons": json.loads(row["reasons_json"] or "[]"),
                    "created_at": row["created_at"] or "",
                }
            )
        return out

    def upsert_triage(self, item: TriageDecision) -> None:
        self.conn.execute(
            """
            insert into triage (
              paper_id, decision, score, reasons_json,
              judge_provider, judge_model, judge_verdict, created_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(paper_id) do update set
              decision=excluded.decision,
              score=excluded.score,
              reasons_json=excluded.reasons_json,
              judge_provider=excluded.judge_provider,
              judge_model=excluded.judge_model,
              judge_verdict=excluded.judge_verdict,
              created_at=excluded.created_at
            """,
            (
                item.paper_id,
                item.decision,
                item.score,
                json.dumps(item.reasons, ensure_ascii=False),
                item.judge_provider,
                item.judge_model,
                item.judge_verdict,
                item.created_at,
            ),
        )
        self.conn.commit()

    def get_triage(self, paper_id: str) -> TriageDecision | None:
        row = self.conn.execute("select * from triage where paper_id = ?", (paper_id,)).fetchone()
        if not row:
            return None
        return TriageDecision(
            paper_id=row["paper_id"],
            decision=row["decision"],
            score=float(row["score"] or 0.0),
            reasons=json.loads(row["reasons_json"] or "[]"),
            judge_provider=row["judge_provider"] or "",
            judge_model=row["judge_model"] or "",
            judge_verdict=row["judge_verdict"] or "",
            created_at=row["created_at"] or utc_now_iso(),
        )

    def upsert_repro(self, item: ReproAssessment) -> None:
        self.conn.execute(
            """
            insert into repro (
              paper_id, code_risk, data_risk, compute_risk, deps_risk, overall_risk,
              risk_score, ease_score, reasons_json, evidence_json, created_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(paper_id) do update set
              code_risk=excluded.code_risk,
              data_risk=excluded.data_risk,
              compute_risk=excluded.compute_risk,
              deps_risk=excluded.deps_risk,
              overall_risk=excluded.overall_risk,
              risk_score=excluded.risk_score,
              ease_score=excluded.ease_score,
              reasons_json=excluded.reasons_json,
              evidence_json=excluded.evidence_json,
              created_at=excluded.created_at
            """,
            (
                item.paper_id,
                item.code_risk,
                item.data_risk,
                item.compute_risk,
                item.deps_risk,
                item.overall_risk,
                item.risk_score,
                item.ease_score,
                json.dumps(item.reasons, ensure_ascii=False),
                json.dumps(item.evidence, ensure_ascii=False),
                item.created_at,
            ),
        )
        self.conn.commit()

    def get_repro(self, paper_id: str) -> ReproAssessment | None:
        row = self.conn.execute("select * from repro where paper_id = ?", (paper_id,)).fetchone()
        if not row:
            return None
        return ReproAssessment(
            paper_id=row["paper_id"],
            code_risk=float(row["code_risk"] or 0.0),
            data_risk=float(row["data_risk"] or 0.0),
            compute_risk=float(row["compute_risk"] or 0.0),
            deps_risk=float(row["deps_risk"] or 0.0),
            overall_risk=float(row["overall_risk"] or 0.0),
            risk_score=float(row["risk_score"] or 0.0),
            ease_score=float(row["ease_score"] or 0.0),
            reasons=json.loads(row["reasons_json"] or "[]"),
            evidence=json.loads(row["evidence_json"] or "{}"),
            created_at=row["created_at"] or utc_now_iso(),
        )

    def get_paper(self, paper_id: str) -> Paper | None:
        row = self.conn.execute("select * from papers where paper_id = ?", (paper_id,)).fetchone()
        return self._row_to_paper(row) if row else None

    def upsert_score(self, score: PaperScore) -> None:
        self.conn.execute(
            """
            insert into scores values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(paper_id) do update set
              novelty=excluded.novelty,
              evidence=excluded.evidence,
              reproducibility=excluded.reproducibility,
              engineering_value=excluded.engineering_value,
              trend_relevance=excluded.trend_relevance,
              risk=excluded.risk,
              audience_fit=excluded.audience_fit,
              final_score=excluded.final_score,
              priority=excluded.priority,
              reasons_json=excluded.reasons_json,
              scored_at=excluded.scored_at
            """,
            (
                score.paper_id,
                score.novelty,
                score.evidence,
                score.reproducibility,
                score.engineering_value,
                score.trend_relevance,
                score.risk,
                score.audience_fit,
                score.final_score,
                score.priority,
                json.dumps(score.reasons, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        self.conn.commit()

    def get_score(self, paper_id: str) -> PaperScore | None:
        row = self.conn.execute("select * from scores where paper_id = ?", (paper_id,)).fetchone()
        if not row:
            return None
        return PaperScore(
            paper_id=row["paper_id"],
            novelty=row["novelty"] or 0,
            evidence=row["evidence"] or 0,
            reproducibility=row["reproducibility"] or 0,
            engineering_value=row["engineering_value"] or 0,
            trend_relevance=row["trend_relevance"] or 0,
            risk=row["risk"] or 0,
            audience_fit=row["audience_fit"] or 0,
            final_score=row["final_score"] or 0,
            priority=row["priority"] or "Archive",
            reasons=json.loads(row["reasons_json"] or "[]"),
        )

    def list_ranked(self, limit: int = 20) -> list[tuple[Paper, PaperScore | None]]:
        rows = self.conn.execute(
            """
            select p.*, s.novelty, s.evidence, s.reproducibility, s.engineering_value,
                   s.trend_relevance, s.risk, s.audience_fit, s.final_score,
                   s.priority, s.reasons_json
            from papers p
            left join scores s on p.paper_id = s.paper_id
            order by coalesce(s.final_score, 0) desc, p.published desc
            limit ?
            """,
            (limit,),
        ).fetchall()
        output: list[tuple[Paper, PaperScore | None]] = []
        for row in rows:
            paper = self._row_to_paper(row)
            score = None
            if row["final_score"] is not None:
                score = PaperScore(
                    paper_id=paper.paper_id,
                    novelty=row["novelty"] or 0,
                    evidence=row["evidence"] or 0,
                    reproducibility=row["reproducibility"] or 0,
                    engineering_value=row["engineering_value"] or 0,
                    trend_relevance=row["trend_relevance"] or 0,
                    risk=row["risk"] or 0,
                    audience_fit=row["audience_fit"] or 0,
                    final_score=row["final_score"] or 0,
                    priority=row["priority"] or "Archive",
                    reasons=json.loads(row["reasons_json"] or "[]"),
                )
            output.append((paper, score))
        return output

    def upsert_parsed(self, parsed: ParsedPaper) -> None:
        self.conn.execute(
            """
            insert into parsed values (?, ?, ?, ?, ?, ?, ?)
            on conflict(paper_id) do update set
              markdown_path=excluded.markdown_path,
              images_dir=excluded.images_dir,
              json_path=excluded.json_path,
              parser=excluded.parser,
              page_count=excluded.page_count,
              created_at=excluded.created_at
            """,
            (
                parsed.paper_id,
                parsed.markdown_path,
                parsed.images_dir,
                parsed.json_path,
                parsed.parser,
                parsed.page_count,
                parsed.created_at,
            ),
        )
        self.conn.commit()

    def get_parsed(self, paper_id: str) -> ParsedPaper | None:
        row = self.conn.execute("select * from parsed where paper_id = ?", (paper_id,)).fetchone()
        if not row:
            return None
        return ParsedPaper(
            paper_id=row["paper_id"],
            markdown_path=row["markdown_path"],
            images_dir=row["images_dir"] or "",
            json_path=row["json_path"] or "",
            parser=row["parser"] or "",
            page_count=row["page_count"],
            created_at=row["created_at"],
        )

    def add_role_analysis(self, analysis: RoleAnalysis) -> None:
        self.conn.execute(
            """
            insert into role_analysis (
              paper_id, role, verdict, confidence, evidence_refs_json, created_at
            ) values (?, ?, ?, ?, ?, ?)
            """,
            (
                analysis.paper_id,
                analysis.role,
                analysis.verdict,
                analysis.confidence,
                json.dumps(analysis.evidence_refs, ensure_ascii=False),
                analysis.created_at,
            ),
        )
        self.conn.commit()

    def list_role_analysis(self, paper_id: str) -> list[RoleAnalysis]:
        rows = self.conn.execute(
            "select * from role_analysis where paper_id = ? order by created_at",
            (paper_id,),
        ).fetchall()
        return [
            RoleAnalysis(
                paper_id=row["paper_id"],
                role=row["role"],
                verdict=row["verdict"],
                confidence=row["confidence"] or 0.5,
                evidence_refs=json.loads(row["evidence_refs_json"] or "[]"),
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def add_artifact(self, paper_id: str, artifact_type: str, path: Path) -> None:
        self.conn.execute(
            "insert into artifacts (paper_id, artifact_type, path, created_at) values (?, ?, ?, ?)",
            (paper_id, artifact_type, str(path), utc_now_iso()),
        )
        self.conn.commit()

    def list_artifacts(self, paper_id: str | None = None) -> list[dict[str, str]]:
        if paper_id:
            rows = self.conn.execute(
                "select paper_id, artifact_type, path, created_at from artifacts where paper_id = ? order by created_at desc",
                (paper_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "select paper_id, artifact_type, path, created_at from artifacts order by created_at desc"
            ).fetchall()
        return [dict(row) for row in rows]

    def add_feedback(self, paper_id: str, signal: str, note: str = "") -> None:
        self.conn.execute(
            "insert into feedback (paper_id, signal, note, created_at) values (?, ?, ?, ?)",
            (paper_id, signal, note, utc_now_iso()),
        )
        self.conn.commit()

    def list_feedback(self, paper_id: str | None = None) -> list[dict[str, str]]:
        if paper_id:
            rows = self.conn.execute(
                "select paper_id, signal, note, created_at from feedback where paper_id = ? order by created_at desc",
                (paper_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "select paper_id, signal, note, created_at from feedback order by created_at desc"
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _row_to_paper(row: sqlite3.Row) -> Paper:
        return Paper(
            paper_id=row["paper_id"],
            title=row["title"],
            abstract=row["abstract"] or "",
            authors=json.loads(row["authors_json"] or "[]"),
            source=row["source"] or "",
            source_url=row["source_url"] or "",
            pdf_url=row["pdf_url"] or "",
            venue=row["venue"] or "",
            published=row["published"] or "",
            updated=row["updated"] or "",
            doi=row["doi"] or "",
            code_url=row["code_url"] or "",
            project_url=row["project_url"] or "",
            categories=json.loads(row["categories_json"] or "[]"),
            raw=json.loads(row["raw_json"] or "{}"),
            discovered_at=row["discovered_at"] or "",
        )
