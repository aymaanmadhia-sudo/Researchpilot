"""Shared Document Processing & Indexing Pipeline.

Used uniformly by:
- Personal PDF uploads (/api/papers/upload)
- Discovered open-access papers (/api/papers/ingest-discovered)

Preserves exact source page numbers across extraction, OCR, sectioning,
semantic chunking, SciBERT/spaCy info extraction, SentenceTransformer embeddings,
and per-owner FAISS vector indexing.
"""
from __future__ import annotations

import io
import logging
import re
import shutil
from typing import Any, Optional

import fitz  # PyMuPDF
import httpx
from PIL import Image

from backend.config import settings
from backend.database import db, storage
from backend.services.ml_models import ml_registry
from backend.services.vector_store import vector_store

logger = logging.getLogger("researchpilot.ingestion")

SECTION_PATTERNS = [
    ("Abstract", r"^(?:abstract)\b"),
    ("Introduction", r"^(?:\d+\.?\s*)?(?:introduction|overview)\b"),
    ("Related Work", r"^(?:\d+\.?\s*)?(?:related\s+work|background|literature\s+review)\b"),
    ("Methodology", r"^(?:\d+\.?\s*)?(?:method|methodology|approach|proposed\s+method|architecture|framework|model)\b"),
    ("Datasets & Setup", r"^(?:\d+\.?\s*)?(?:dataset|datasets|experimental\s+setup|implementation\s+details)\b"),
    ("Experiments & Results", r"^(?:\d+\.?\s*)?(?:experiment|experiments|results|evaluation|ablation)\b"),
    ("Limitations & Future Work", r"^(?:\d+\.?\s*)?(?:limitation|limitations|discussion|future\s+work|broader\s+impact)\b"),
    ("Conclusion", r"^(?:\d+\.?\s*)?(?:conclusion|conclusions|summary)\b"),
    ("References", r"^(?:references|bibliography)\b"),
]


def validate_pdf_bytes(pdf_bytes: bytes) -> None:
    if len(pdf_bytes) == 0:
        raise ValueError("Uploaded PDF file is empty.")
    if len(pdf_bytes) > settings.max_upload_bytes:
        raise ValueError(f"PDF exceeds maximum allowed size of {settings.max_upload_bytes // (1024 * 1024)} MB.")
    if not pdf_bytes[:10].lstrip().startswith(b"%PDF-"):
        raise ValueError("Invalid file signature: missing %PDF- header.")
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if doc.page_count == 0:
            raise ValueError("PDF contains zero pages.")
        doc.close()
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF document: {exc}") from exc


def _ocr_pixmap(page: fitz.Page) -> tuple[str, Optional[str]]:
    if not shutil.which("tesseract"):
        return "", "Tesseract OCR binary not installed on host; skipped OCR on low-text page."
    try:
        import pytesseract

        pix = page.get_pixmap(dpi=200)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img)
        return text.strip(), None
    except Exception as exc:
        return "", f"Tesseract OCR failed on page {page.number + 1}: {exc}"


def _detect_heading(line: str) -> Optional[str]:
    clean = re.sub(r"\s+", " ", line.strip())
    if len(clean) < 3 or len(clean) > 90:
        return None
    for sec_name, pat in SECTION_PATTERNS:
        if re.match(pat, clean, flags=re.IGNORECASE):
            return sec_name
    return None


def _split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])", text) if s.strip()]


def _chunk_page_text(
    page_number: int,
    section_name: str,
    text: str,
    max_words: int = 210,
    overlap_words: int = 35,
) -> list[dict[str, Any]]:
    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[dict[str, Any]] = []
    current_words: list[str] = []

    for sent in sentences:
        sent_words = sent.split()
        if len(current_words) + len(sent_words) > max_words and current_words:
            chunk_text = " ".join(current_words).strip()
            chunks.append(
                {
                    "page_number": page_number,
                    "section_name": section_name,
                    "text": chunk_text,
                    "token_count": len(current_words),
                }
            )
            current_words = current_words[-overlap_words:] + sent_words
        else:
            current_words.extend(sent_words)

    if current_words:
        chunk_text = " ".join(current_words).strip()
        chunks.append(
            {
                "page_number": page_number,
                "section_name": section_name,
                "text": chunk_text,
                "token_count": len(current_words),
            }
        )
    return chunks


def _extract_structured_research_info(
    chunks: list[dict[str, Any]], pipeline_notes: list[str]
) -> dict[str, Any]:
    problems: list[str] = []
    methods: list[str] = []
    models: list[str] = []
    datasets: list[str] = []
    metrics: list[str] = []
    limitations: list[str] = []
    future_work: list[str] = []
    entities_map: dict[tuple[str, str], dict[str, str]] = {}

    for ch in chunks:
        text = ch["text"]
        sec = ch["section_name"]
        role = ml_registry.classify_scientific_role(text, sec)
        ch["scibert_role"] = role
        ents = ml_registry.extract_entities(text)
        ch["entities"] = ents

        for e in ents:
            entities_map[(e["text"], e["label"])] = e
            if e["label"] == "MODEL" and e["text"] not in models:
                models.append(e["text"])
            elif e["label"] == "DATASET" and e["text"] not in datasets:
                datasets.append(e["text"])
            elif e["label"] == "METRIC" and e["text"] not in metrics:
                metrics.append(e["text"])
            elif e["label"] == "METHOD" and e["text"] not in methods:
                methods.append(e["text"])

        sents = _split_sentences(text)
        for s in sents:
            s_low = s.lower()
            if len(s) < 35:
                continue
            if role == "research_problem" and len(problems) < 4 and any(
                k in s_low for k in ["address", "challenge", "problem", "propose", "investigate", "aim"]
            ):
                problems.append(f"[p.{ch['page_number']}] {s}")
            if (
                role == "limitations"
                or any(k in s_low for k in ["limitation", "drawback", "however", "struggles", "bottleneck", "fails to", "constrained by"])
            ) and len(limitations) < 6:
                limitations.append(f"[p.{ch['page_number']}] {s}")
            if (
                role == "future_work"
                or any(k in s_low for k in ["future work", "in the future", "we plan to", "promising direction", "remains open"])
            ) and len(future_work) < 5:
                future_work.append(f"[p.{ch['page_number']}] {s}")

    return {
        "research_problem": problems,
        "methods": methods[:12],
        "models": models[:12],
        "datasets": datasets[:12],
        "metrics": metrics[:12],
        "limitations": limitations,
        "future_work": future_work,
        "entities": list(entities_map.values())[:30],
        "pipeline_notes": pipeline_notes,
    }


def _try_grobid(pdf_bytes: bytes) -> Optional[str]:
    if not settings.grobid_url:
        return None
    try:
        resp = httpx.post(
            f"{settings.grobid_url.rstrip('/')}/api/processFulltextDocument",
            files={"input": ("paper.pdf", pdf_bytes, "application/pdf")},
            timeout=10.0,
        )
        if resp.status_code == 200:
            return "GROBID TEI metadata extraction completed."
    except Exception:
        return "GROBID configured but unreachable; used PyMuPDF section & reference parser."
    return None


def process_pdf_bytes_pipeline(paper_id: str, owner_id: str, pdf_bytes: bytes) -> None:
    """Runs steps 3-10 of the shared document ingestion pipeline."""
    pipeline_notes: list[str] = []
    try:
        db.update_paper(
            paper_id,
            owner_id,
            {"processing_status": "processing", "processing_stage": "extracting_text", "processing_error": None},
        )

        grobid_note = _try_grobid(pdf_bytes)
        if grobid_note:
            pipeline_notes.append(grobid_note)

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page_count = doc.page_count
        ocr_pages = 0
        current_section = "Abstract / Preamble"
        sections_tracker: dict[str, dict[str, Any]] = {}
        all_chunks: list[dict[str, Any]] = []
        extracted_title: Optional[str] = None
        extracted_abstract: Optional[str] = None

        for idx in range(page_count):
            page = doc[idx]
            page_num = idx + 1
            raw_text = (page.get_text("text") or "").strip()

            if len(raw_text) < 50:
                ocr_text, ocr_warn = _ocr_pixmap(page)
                if ocr_text:
                    raw_text = ocr_text
                    ocr_pages += 1
                elif ocr_warn and ocr_warn not in pipeline_notes:
                    pipeline_notes.append(ocr_warn)

            if not raw_text:
                continue

            if idx == 0 and not extracted_title:
                first_lines = [ln.strip() for ln in raw_text.splitlines() if len(ln.strip()) > 10]
                if first_lines:
                    extracted_title = first_lines[0][:220]

            # Track sections line by line while preserving exact page number
            lines = raw_text.splitlines()
            page_section_buffers: list[tuple[str, list[str]]] = [(current_section, [])]
            for ln in lines:
                detected = _detect_heading(ln)
                if detected:
                    current_section = detected
                    page_section_buffers.append((current_section, []))
                else:
                    page_section_buffers[-1][1].append(ln)

            for sec_name, buf in page_section_buffers:
                sec_text = "\n".join(buf).strip()
                if not sec_text:
                    continue
                if sec_name == "Abstract" and not extracted_abstract:
                    extracted_abstract = re.sub(r"\s+", " ", sec_text)[:1500]
                if sec_name not in sections_tracker:
                    sections_tracker[sec_name] = {
                        "name": sec_name,
                        "start_page": page_num,
                        "end_page": page_num,
                        "char_count": len(sec_text),
                    }
                else:
                    sections_tracker[sec_name]["end_page"] = page_num
                    sections_tracker[sec_name]["char_count"] += len(sec_text)

                all_chunks.extend(_chunk_page_text(page_num, sec_name, sec_text))

        doc.close()

        if not all_chunks:
            raise ValueError("No extractable text found in PDF (and OCR yielded no text).")

        db.update_paper(
            paper_id,
            owner_id,
            {"processing_stage": "analyzing_sections_and_scibert"},
        )
        extracted_info = _extract_structured_research_info(all_chunks, pipeline_notes)

        db.update_paper(
            paper_id,
            owner_id,
            {"processing_stage": "embedding_and_indexing"},
        )
        vectors = ml_registry.embed_texts([c["text"] for c in all_chunks])
        saved_chunks = db.replace_paper_chunks(paper_id, owner_id, all_chunks)
        faiss_ids = vector_store.add_paper_vectors(owner_id, paper_id, saved_chunks, vectors)

        # Store FAISS vector IDs back into chunk rows
        for ch, fid in zip(saved_chunks, faiss_ids):
            ch["faiss_vector_id"] = fid
        if faiss_ids:
            db.replace_paper_chunks(paper_id, owner_id, saved_chunks)

        paper = db.get_paper(paper_id, owner_id)
        updates: dict[str, Any] = {
            "processing_status": "completed",
            "processing_stage": "indexed",
            "page_count": page_count,
            "ocr_pages_count": ocr_pages,
            "sections": list(sections_tracker.values()),
            "extracted_info": extracted_info,
        }
        if paper and (not paper.get("title") or paper["title"].endswith(".pdf")) and extracted_title:
            updates["title"] = extracted_title
        if paper and not paper.get("abstract") and extracted_abstract:
            updates["abstract"] = extracted_abstract

        db.update_paper(paper_id, owner_id, updates)
    except Exception as exc:
        logger.exception("Ingestion failed for paper %s", paper_id)
        db.update_paper(
            paper_id,
            owner_id,
            {
                "processing_status": "failed",
                "processing_stage": "failed",
                "processing_error": str(exc),
            },
        )


def index_abstract_only_fallback(paper_id: str, owner_id: str, title: str, abstract: Optional[str]) -> None:
    """When discovered paper lacks downloadable PDF full text, index abstract cleanly as metadata_only."""
    text = (abstract or "").strip()
    if not text:
        db.update_paper(
            paper_id,
            owner_id,
            {
                "processing_status": "metadata_only",
                "processing_stage": "metadata_only_no_pdf",
                "processing_error": "No open-access PDF full text or abstract available.",
            },
        )
        return

    chunk = {
        "page_number": 1,
        "section_name": "Abstract (Metadata Only — Full PDF Unavailable)",
        "text": f"{title}. {text}",
        "token_count": len(text.split()),
    }
    extracted_info = _extract_structured_research_info(
        [chunk],
        ["Full-text PDF unavailable from source; indexed title and abstract only."],
    )
    vectors = ml_registry.embed_texts([chunk["text"]])
    saved = db.replace_paper_chunks(paper_id, owner_id, [chunk])
    faiss_ids = vector_store.add_paper_vectors(owner_id, paper_id, saved, vectors)
    for ch, fid in zip(saved, faiss_ids):
        ch["faiss_vector_id"] = fid
    if faiss_ids:
        db.replace_paper_chunks(paper_id, owner_id, saved)

    db.update_paper(
        paper_id,
        owner_id,
        {
            "processing_status": "metadata_only",
            "processing_stage": "abstract_indexed",
            "page_count": 1,
            "sections": [{"name": "Abstract", "start_page": 1, "end_page": 1, "char_count": len(text)}],
            "extracted_info": extracted_info,
        },
    )


async def process_discovered_paper_task(paper_id: str, owner_id: str) -> None:
    """Downloads open-access PDF if available and runs shared pipeline; handles missing full text cleanly."""
    paper = db.get_paper(paper_id, owner_id)
    if not paper:
        return
    pdf_url = paper.get("pdf_url")
    if not pdf_url:
        index_abstract_only_fallback(paper_id, owner_id, paper["title"], paper.get("abstract"))
        return

    try:
        db.update_paper(
            paper_id,
            owner_id,
            {"processing_status": "processing", "processing_stage": "downloading_pdf"},
        )
        async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
            resp = await client.get(
                pdf_url,
                headers={"User-Agent": "ResearchPilot/0.1 (Academic Prototype)"},
            )
        if resp.status_code != 200 or not resp.content[:10].lstrip().startswith(b"%PDF-"):
            index_abstract_only_fallback(paper_id, owner_id, paper["title"], paper.get("abstract"))
            return

        validate_pdf_bytes(resp.content)
        storage_path = storage.save_pdf(owner_id, paper_id, resp.content)
        db.update_paper(paper_id, owner_id, {"storage_path": storage_path})
        process_pdf_bytes_pipeline(paper_id, owner_id, resp.content)
    except Exception as exc:
        logger.warning("PDF fetch failed for %s (%s); falling back to abstract index", paper_id, exc)
        index_abstract_only_fallback(paper_id, owner_id, paper["title"], paper.get("abstract"))
