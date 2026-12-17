"""Multi-Paper Comparison Service (2-5 papers across 8 research dimensions)."""
from __future__ import annotations

from typing import Any

from backend.database import db
from backend.schemas import (
    ComparePapersRequest,
    ComparePapersResponse,
    ComparisonCell,
    ComparisonDimensionRow,
)
from backend.services.gemini_client import gemini_client
from backend.services.ml_models import ml_registry
from backend.services.vector_store import hybrid_retrieve_and_rerank

COMPARISON_DIMENSIONS = [
    ("Research Problem", "research problem motivation challenge objective"),
    ("Methodology", "proposed methodology architecture framework pipeline algorithm"),
    ("Model or Algorithm", "neural network model architecture backbone layers loss function"),
    ("Dataset", "dataset benchmark training validation splits images samples"),
    ("Evaluation Metrics", "evaluation metrics mAP accuracy F1 IoU latency FLOPs FPS"),
    ("Results", "experimental results quantitative comparison baseline accuracy mAP"),
    ("Author-Stated Limitations", "limitations failure cases constraints bottlenecks drawbacks"),
    ("Future Work", "future work open problems promising directions extensions"),
]


async def compare_papers(owner_id: str, req: ComparePapersRequest) -> ComparePapersResponse:
    papers: list[dict[str, Any]] = []
    for pid in req.paper_ids:
        p = db.get_paper(pid, owner_id)
        if not p:
            raise KeyError(f"Paper '{pid}' not found for current researcher.")
        if p["processing_status"] not in {"completed", "metadata_only"}:
            raise ValueError(f"Paper '{p['title']}' is still '{p['processing_status']}'.")
        papers.append(p)

    # Retrieve dimension-targeted passages per paper via FAISS + BM25 + Cross-Encoder
    paper_evidence: dict[str, dict[str, list[dict[str, Any]]]] = {}
    prompt_sections: list[str] = []

    for p in papers:
        pid = p["id"]
        paper_evidence[pid] = {}
        snippets_for_llm: list[str] = []
        for dim_name, dim_query in COMPARISON_DIMENSIONS:
            hits, _ = hybrid_retrieve_and_rerank(
                owner_id=owner_id,
                paper_ids=[pid],
                query=dim_query,
                dense_k=6,
                bm25_k=6,
                final_k=2,
            )
            paper_evidence[pid][dim_name] = hits
            for h in hits:
                snippets_for_llm.append(
                    f"[{dim_name} | p.{h['page_number']} | {h['section_name']} | role={h.get('scibert_role', 'n/a')}] {h['text'][:420]}"
                )

        ext = p.get("extracted_info") or {}
        prompt_sections.append(
            f"=== PAPER {pid} ===\nTitle: {p['title']}\nYear: {p.get('publication_year')}\n"
            f"SciBERT/spaCy Extracted Models: {ext.get('models', [])}\n"
            f"Datasets: {ext.get('datasets', [])}\nMetrics: {ext.get('metrics', [])}\n"
            f"Retrieved Passages:\n" + "\n".join(snippets_for_llm)
        )

    dim_names = [d[0] for d in COMPARISON_DIMENSIONS]
    paper_ids_str = ", ".join(p["id"] for p in papers)

    prompt = f"""Compare these {len(papers)} research papers strictly using the retrieved passages below.
Paper IDs: {paper_ids_str}
Dimensions: {dim_names}

{chr(10).join(prompt_sections)}

Return strict JSON:
{{
  "matrix": [
    {{
      "dimension": "Research Problem",
      "entries": {{
        "<paper_id>": {{
          "summary": "Concise factual summary grounded in passages. If missing from passages, write 'Not explicitly reported in retrieved text.'",
          "page_numbers": [1],
          "supporting_quotes": ["short verbatim quote"]
        }}
      }}
    }}
  ],
  "synthesis_notes": "2-3 sentence synthesis highlighting key methodological trade-offs and empirical differences across these papers."
}}"""

    data = await gemini_client.generate_json(
        prompt=prompt,
        system_instruction=(
            "You are an objective scientific literature analyst. Never invent metrics, datasets, or page numbers. "
            "Every entry must cite exact page_numbers present in the provided passages."
        ),
    )

    raw_matrix = data.get("matrix") or []
    matrix_by_dim = {str(r.get("dimension", "")).lower(): r for r in raw_matrix}

    rows: list[ComparisonDimensionRow] = []
    evidence_warnings: list[str] = []

    for dim_name, _ in COMPARISON_DIMENSIONS:
        raw_row = matrix_by_dim.get(dim_name.lower(), {})
        raw_entries = raw_row.get("entries") or {}
        cells: dict[str, ComparisonCell] = {}

        for p in papers:
            pid = p["id"]
            ev_chunks = paper_evidence[pid].get(dim_name, [])
            cell_raw = raw_entries.get(pid) or {}
            summary = str(cell_raw.get("summary") or "Not explicitly reported in retrieved text.").strip()
            pages = [int(pg) for pg in (cell_raw.get("page_numbers") or []) if isinstance(pg, (int, float))]
            if not pages and ev_chunks:
                pages = sorted({int(c["page_number"]) for c in ev_chunks})
            quotes = [str(q) for q in (cell_raw.get("supporting_quotes") or [])][:2]
            if not quotes and ev_chunks:
                quotes = [ev_chunks[0]["text"][:180]]

            combined_premise = " ".join(c["text"] for c in ev_chunks)
            nli_label, nli_score = ml_registry.verify_nli(combined_premise, summary)
            if nli_label == "contradiction":
                evidence_warnings.append(
                    f"{p['title']} ({dim_name}): NLI flagged potential mismatch against retrieved pages {pages}."
                )

            cells[pid] = ComparisonCell(
                summary=summary,
                page_numbers=pages,
                supporting_quotes=quotes,
                nli_label=nli_label,  # type: ignore[arg-type]
                nli_score=nli_score,
            )

        rows.append(ComparisonDimensionRow(dimension=dim_name, entries=cells))

    paper_summaries = [
        {
            "id": p["id"],
            "title": p["title"],
            "authors": p.get("authors", []),
            "publication_year": p.get("publication_year"),
            "processing_status": p["processing_status"],
            "page_count": p.get("page_count", 0),
        }
        for p in papers
    ]

    resp = ComparePapersResponse(
        papers=paper_summaries,
        matrix=rows,
        synthesis_notes=str(data.get("synthesis_notes") or ""),
        evidence_warnings=evidence_warnings,
    )
    db.save_report(
        owner_id,
        "comparison",
        req.paper_ids,
        req.model_dump(),
        resp.model_dump(),
    )
    return resp
