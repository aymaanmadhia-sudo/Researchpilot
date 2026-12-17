"""AI Research Paper Reader — Hybrid RAG + Cross-Encoder + Gemini + NLI Verification."""
from __future__ import annotations

from typing import Any

from backend.database import db
from backend.schemas import (
    CitationEvidence,
    QuizQuestion,
    ReaderAskRequest,
    ReaderAskResponse,
    ReaderQuizRequest,
    ReaderQuizResponse,
)
from backend.services.gemini_client import gemini_client
from backend.services.ml_models import ml_registry
from backend.services.vector_store import hybrid_retrieve_and_rerank

MODE_GUIDANCE = {
    "general": "Answer clearly and accurately for an undergraduate researcher.",
    "terminology": "Define complex academic terms simply first, then explain how the paper uses them.",
    "methodology": "Break down the methodology step by step: inputs, architecture/algorithm, objective/loss, and training procedure.",
    "datasets_metrics": "Explain the datasets, splits, preprocessing, and exact evaluation metrics reported.",
    "limitations": "Focus strictly on limitations, failure modes, compute trade-offs, and open questions stated or evidenced in the passages.",
}


async def answer_paper_question(owner_id: str, req: ReaderAskRequest) -> ReaderAskResponse:
    paper = db.get_paper(req.paper_id, owner_id)
    if not paper:
        raise KeyError("Paper not found")
    if paper["processing_status"] not in {"completed", "metadata_only"}:
        raise ValueError(
            f"Paper is currently '{paper['processing_status']}'. Wait until processing completes before querying."
        )

    top_chunks, stats = hybrid_retrieve_and_rerank(
        owner_id=owner_id,
        paper_ids=[req.paper_id],
        query=req.question,
        dense_k=12,
        bm25_k=12,
        final_k=5,
    )
    if not top_chunks:
        raise ValueError("No indexed passages found for this paper.")

    context_blocks = []
    for idx, ch in enumerate(top_chunks, start=1):
        context_blocks.append(
            f"[Passage {idx} | chunk_id={ch['id']} | Page {ch['page_number']} | Section: {ch['section_name']}]\n{ch['text']}"
        )

    history_text = ""
    if req.history:
        history_text = "\n".join(f"{t.role.upper()}: {t.content}" for t in req.history[-4:])

    prompt = f"""Paper Title: {paper['title']}
Mode Guidance: {MODE_GUIDANCE.get(req.mode, MODE_GUIDANCE['general'])}
{f"Conversation History:{chr(10)}{history_text}{chr(10)}" if history_text else ""}
Student Question: {req.question}

Retrieved Passages (ONLY cite facts from these passages):
{chr(10).join(context_blocks)}

Return strict JSON matching this schema:
{{
  "answer": "Clear, well-structured explanation with inline [p.X] references. If the passages do not contain enough evidence, state that explicitly.",
  "cited_passages": [
    {{
      "chunk_id": "exact chunk_id from above",
      "supporting_claim": "concise claim from your answer supported by this passage",
      "quote": "short verbatim quote from the passage"
    }}
  ]
}}"""

    system_inst = (
        "You are ResearchPilot's grounded academic paper tutor. "
        "NEVER fabricate results, numbers, citations, or claims outside the retrieved passages. "
        "Keep retrieved evidence clearly separated from your pedagogical explanation."
    )

    llm_data = await gemini_client.generate_json(prompt=prompt, system_instruction=system_inst)
    answer_text = str(llm_data.get("answer", "")).strip()
    if not answer_text:
        raise ValueError("Gemini returned an empty answer.")

    chunk_map = {c["id"]: c for c in top_chunks}
    raw_cited = llm_data.get("cited_passages") or []

    citations: list[CitationEvidence] = []
    seen_chunks: set[str] = set()
    entailed_count = 0

    for item in raw_cited:
        cid = str(item.get("chunk_id", ""))
        ch = chunk_map.get(cid)
        if not ch or cid in seen_chunks:
            continue
        seen_chunks.add(cid)
        claim = str(item.get("supporting_claim") or answer_text[:280])
        nli_label, nli_score = ml_registry.verify_nli(ch["text"], claim)
        if nli_label == "entailment":
            entailed_count += 1
        citations.append(
            CitationEvidence(
                chunk_id=cid,
                paper_id=req.paper_id,
                paper_title=paper["title"],
                page_number=int(ch["page_number"]),
                section_name=ch["section_name"],
                quote=str(item.get("quote") or ch["text"][:220]),
                retrieval_score=float(ch.get("retrieval_score", 0.0)),
                rerank_score=float(ch.get("rerank_score", 0.0)),
                nli_label=nli_label,  # type: ignore[arg-type]
                nli_score=nli_score,
            )
        )

    # Ensure top retrieved chunks are still surfaced with NLI verification if LLM omitted chunk_id
    if not citations:
        for ch in top_chunks[:3]:
            nli_label, nli_score = ml_registry.verify_nli(ch["text"], answer_text[:300])
            if nli_label == "entailment":
                entailed_count += 1
            citations.append(
                CitationEvidence(
                    chunk_id=ch["id"],
                    paper_id=req.paper_id,
                    paper_title=paper["title"],
                    page_number=int(ch["page_number"]),
                    section_name=ch["section_name"],
                    quote=ch["text"][:220],
                    retrieval_score=float(ch.get("retrieval_score", 0.0)),
                    rerank_score=float(ch.get("rerank_score", 0.0)),
                    nli_label=nli_label,  # type: ignore[arg-type]
                    nli_score=nli_score,
                )
            )

    summary = f"NLI verified {entailed_count}/{len(citations)} cited passage(s) as directly entailing the response."
    return ReaderAskResponse(
        paper_id=req.paper_id,
        question=req.question,
        mode=req.mode,
        answer=answer_text,
        citations=citations,
        verification_summary=summary,
        retrieval_stats=stats,
    )


async def generate_paper_quiz(owner_id: str, req: ReaderQuizRequest) -> ReaderQuizResponse:
    paper = db.get_paper(req.paper_id, owner_id)
    if not paper:
        raise KeyError("Paper not found")

    chunks, _ = hybrid_retrieve_and_rerank(
        owner_id=owner_id,
        paper_ids=[req.paper_id],
        query=req.focus,
        dense_k=10,
        bm25_k=10,
        final_k=6,
    )
    if not chunks:
        raise ValueError("Paper has no indexed passages for quiz generation.")

    passages = "\n\n".join(
        f"[Page {c['page_number']} | {c['section_name']}]\n{c['text']}" for c in chunks
    )
    prompt = f"""Create {req.num_questions} conceptual multiple-choice questions to check an undergraduate student's understanding of this paper.
Paper: {paper['title']}
Focus: {req.focus}

Passages:
{passages}

Return strict JSON:
{{
  "questions": [
    {{
      "question": "...",
      "options": ["A", "B", "C", "D"],
      "correct_index": 0,
      "explanation": "Grounded explanation referencing the passage.",
      "page_number": 1,
      "section_name": "Methodology"
    }}
  ]
}}"""

    data = await gemini_client.generate_json(
        prompt=prompt,
        system_instruction="Generate accurate comprehension questions strictly grounded in the provided passages.",
    )
    questions: list[QuizQuestion] = []
    for q in (data.get("questions") or [])[: req.num_questions]:
        opts = [str(o) for o in (q.get("options") or [])][:4]
        if len(opts) < 2:
            continue
        questions.append(
            QuizQuestion(
                question=str(q.get("question", "")),
                options=opts,
                correct_index=int(q.get("correct_index", 0)) % len(opts),
                explanation=str(q.get("explanation", "")),
                page_number=max(1, int(q.get("page_number", chunks[0]["page_number"]))),
                section_name=str(q.get("section_name", chunks[0]["section_name"])),
            )
        )
    if not questions:
        raise ValueError("Gemini failed to generate valid quiz questions.")
    return ReaderQuizResponse(paper_id=req.paper_id, paper_title=paper["title"], questions=questions)
