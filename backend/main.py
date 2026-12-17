"""ResearchPilot FastAPI Application."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.config import settings
from backend.database import db, storage
from backend.schemas import (
    ComparePapersRequest,
    ComparePapersResponse,
    DeletePaperResponse,
    FeasibilityRequest,
    FeasibilityResponse,
    GapExploreRequest,
    GapExploreResponse,
    IngestDiscoveredRequest,
    PaperListResponse,
    PaperRecord,
    PaperResponse,
    PaperSearchRequest,
    PaperSearchResponse,
    PaperStatusResponse,
    ProfileResponse,
    ReaderAskRequest,
    ReaderAskResponse,
    ReaderQuizRequest,
    ReaderQuizResponse,
    ResearcherProfile,
    ResearcherProfileInput,
)
from backend.services.academic_apis import discover_papers
from backend.services.comparison import compare_papers
from backend.services.feasibility import assess_feasibility
from backend.services.gap_explorer import explore_research_gaps
from backend.services.gemini_client import GeminiError
from backend.services.ingestion import (
    process_discovered_paper_task,
    process_pdf_bytes_pipeline,
    validate_pdf_bytes,
)
from backend.services.ml_models import ml_registry
from backend.services.rag_reader import answer_paper_question, generate_paper_quiz
from backend.services.vector_store import HAS_FAISS, vector_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("researchpilot.api")

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-Powered Research Exploration, Comparison, Gap Discovery, and Feasibility Platform",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_owner_id(x_user_id: Optional[str] = Header(default=None)) -> str:
    uid = (x_user_id or "").strip()
    return uid if uid else settings.default_user_id


@app.exception_handler(GeminiError)
async def gemini_error_handler(_request, exc: GeminiError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "gemini_configured": bool((settings.gemini_api_key or "").strip()),
        "gemini_model": settings.gemini_model,
        "faiss_available": HAS_FAISS,
        "supabase_configured": bool(settings.supabase_url and settings.supabase_service_role_key),
        "ml_models": ml_registry.status,
    }


# --- Researcher Profile ---
@app.post("/api/profile", response_model=ProfileResponse)
def upsert_profile(payload: ResearcherProfileInput, owner_id: str = Depends(get_owner_id)):
    saved = db.upsert_profile(owner_id, payload.model_dump())
    return ProfileResponse(profile=ResearcherProfile(**saved))


@app.get("/api/profile", response_model=ProfileResponse)
def get_profile(owner_id: str = Depends(get_owner_id)):
    profile = db.get_profile(owner_id)
    if not profile:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Researcher profile not found.", "code": "PROFILE_NOT_FOUND"},
        )
    return ProfileResponse(profile=ResearcherProfile(**profile))


# --- Academic Paper Discovery ---
@app.post("/api/papers/search", response_model=PaperSearchResponse)
async def search_papers(payload: PaperSearchRequest, owner_id: str = Depends(get_owner_id)):
    profile = db.get_profile(owner_id)
    papers, statuses = await discover_papers(
        query=payload.query,
        year_from=payload.year_from,
        year_to=payload.year_to,
        open_access_only=payload.open_access_only,
        limit_per_source=payload.limit_per_source,
        profile=profile,
    )
    return PaperSearchResponse(
        query=payload.query,
        total=len(papers),
        source_statuses=statuses,
        profile_applied=profile is not None,
        papers=papers,
    )


@app.post("/api/papers/ingest-discovered", response_model=PaperResponse, status_code=202)
async def ingest_discovered_paper(
    payload: IngestDiscoveredRequest,
    background_tasks: BackgroundTasks,
    owner_id: str = Depends(get_owner_id),
):
    paper = db.create_paper(
        owner_id,
        {
            "source": payload.source,
            "external_id": payload.external_id,
            "doi": payload.doi,
            "title": payload.title,
            "abstract": payload.abstract,
            "authors": payload.authors,
            "publication_year": payload.publication_year,
            "venue": payload.venue,
            "pdf_url": payload.pdf_url,
            "is_open_access": payload.is_open_access,
            "processing_status": "queued",
            "processing_stage": "queued_for_ingestion",
        },
    )
    background_tasks.add_task(process_discovered_paper_task, paper["id"], owner_id)
    return PaperResponse(paper=PaperRecord(**paper), chunk_count=0)


# --- Personal PDF Upload & Library ---
@app.post("/api/papers/upload", response_model=PaperResponse, status_code=202)
async def upload_paper(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    authors: Optional[str] = Form(default=None),
    publication_year: Optional[int] = Form(default=None),
    owner_id: str = Depends(get_owner_id),
):
    if file.content_type and "pdf" not in file.content_type.lower() and not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail={"detail": "Only PDF files are accepted.", "code": "INVALID_FILE_TYPE"},
        )
    pdf_bytes = await file.read()
    try:
        validate_pdf_bytes(pdf_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"detail": str(exc), "code": "INVALID_PDF"},
        ) from exc

    parsed_authors = [a.strip() for a in (authors or "").split(",") if a.strip()]
    paper_title = (title or "").strip() or (file.filename or "Uploaded Research Paper.pdf")

    paper = db.create_paper(
        owner_id,
        {
            "source": "upload",
            "title": paper_title,
            "authors": parsed_authors,
            "publication_year": publication_year,
            "is_open_access": True,
            "processing_status": "queued",
            "processing_stage": "stored_queued",
        },
    )
    storage_path = storage.save_pdf(owner_id, paper["id"], pdf_bytes)
    paper = db.update_paper(paper["id"], owner_id, {"storage_path": storage_path}) or paper

    background_tasks.add_task(process_pdf_bytes_pipeline, paper["id"], owner_id, pdf_bytes)
    return PaperResponse(paper=PaperRecord(**paper), chunk_count=0)


@app.get("/api/papers", response_model=PaperListResponse)
def list_papers(owner_id: str = Depends(get_owner_id)):
    papers = db.list_papers(owner_id)
    return PaperListResponse(papers=[PaperRecord(**p) for p in papers], total=len(papers))


@app.get("/api/papers/{paper_id}", response_model=PaperResponse)
def get_paper(paper_id: str, owner_id: str = Depends(get_owner_id)):
    paper = db.get_paper(paper_id, owner_id)
    if not paper:
        raise HTTPException(status_code=404, detail={"detail": "Paper not found.", "code": "PAPER_NOT_FOUND"})
    cnt = db.get_chunk_count(paper_id, owner_id)
    return PaperResponse(paper=PaperRecord(**paper), chunk_count=cnt)


@app.get("/api/papers/{paper_id}/status", response_model=PaperStatusResponse)
def get_paper_status(paper_id: str, owner_id: str = Depends(get_owner_id)):
    paper = db.get_paper(paper_id, owner_id)
    if not paper:
        raise HTTPException(status_code=404, detail={"detail": "Paper not found.", "code": "PAPER_NOT_FOUND"})
    return PaperStatusResponse(
        paper_id=paper["id"],
        processing_status=paper["processing_status"],
        processing_stage=paper.get("processing_stage"),
        processing_error=paper.get("processing_error"),
        page_count=paper.get("page_count", 0),
        ocr_pages_count=paper.get("ocr_pages_count", 0),
    )


@app.get("/api/papers/{paper_id}/file")
def download_paper_file(paper_id: str, owner_id: str = Depends(get_owner_id)):
    paper = db.get_paper(paper_id, owner_id)
    if not paper or not paper.get("storage_path"):
        raise HTTPException(status_code=404, detail="Stored PDF not available for this paper.")
    path = storage.get_pdf_path(paper["storage_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on storage.")
    return FileResponse(path=str(path), media_type="application/pdf", filename=f"{paper_id}.pdf")


@app.delete("/api/papers/{paper_id}", response_model=DeletePaperResponse)
def delete_paper(paper_id: str, owner_id: str = Depends(get_owner_id)):
    paper = db.get_paper(paper_id, owner_id)
    if not paper:
        raise HTTPException(status_code=404, detail={"detail": "Paper not found.", "code": "PAPER_NOT_FOUND"})
    storage.delete_pdf(paper.get("storage_path"))
    db.delete_paper(paper_id, owner_id)
    vector_store.remove_paper_vectors(owner_id, paper_id)
    return DeletePaperResponse(deleted=True, paper_id=paper_id)


# --- AI Paper Reader (RAG) ---
@app.post("/api/reader/ask", response_model=ReaderAskResponse)
async def reader_ask(payload: ReaderAskRequest, owner_id: str = Depends(get_owner_id)):
    try:
        return await answer_paper_question(owner_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/reader/quiz", response_model=ReaderQuizResponse)
async def reader_quiz(payload: ReaderQuizRequest, owner_id: str = Depends(get_owner_id)):
    try:
        return await generate_paper_quiz(owner_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Research Paper Comparison ---
@app.post("/api/papers/compare", response_model=ComparePapersResponse)
async def api_compare_papers(payload: ComparePapersRequest, owner_id: str = Depends(get_owner_id)):
    try:
        return await compare_papers(owner_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Research Gap Explorer ---
@app.post("/api/gaps/explore", response_model=GapExploreResponse)
async def api_explore_gaps(payload: GapExploreRequest, owner_id: str = Depends(get_owner_id)):
    try:
        return await explore_research_gaps(owner_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Feasibility Assessment ---
@app.post("/api/feasibility", response_model=FeasibilityResponse)
async def api_assess_feasibility(payload: FeasibilityRequest, owner_id: str = Depends(get_owner_id)):
    try:
        return await assess_feasibility(owner_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/reports")
def list_recent_reports(owner_id: str = Depends(get_owner_id)):
    return {"reports": db.list_reports(owner_id, limit=12)}
