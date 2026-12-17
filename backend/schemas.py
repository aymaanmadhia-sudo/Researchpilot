"""Pydantic schemas for all ResearchPilot API contracts."""
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


# --- Researcher Profile ---
class ResearcherProfileInput(BaseModel):
    full_name: str = Field(default="Undergraduate Researcher", min_length=1, max_length=120)
    education_level: str = Field(..., min_length=2, max_length=120)
    academic_background: str = Field(..., min_length=2, max_length=1000)
    programming_skills: list[str] = Field(default_factory=list)
    math_knowledge: str = Field(..., min_length=2, max_length=300)
    ml_knowledge: str = Field(..., min_length=2, max_length=300)
    research_interests: list[str] = Field(default_factory=list)
    weekly_hours: int = Field(..., ge=1, le=100)
    gpu_resources: str = Field(..., min_length=2, max_length=300)


class ResearcherProfile(ResearcherProfileInput):
    id: str
    owner_id: str
    created_at: str
    updated_at: str


class ProfileResponse(BaseModel):
    profile: ResearcherProfile


# --- Academic Paper Discovery ---
class PaperSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    year_from: Optional[int] = Field(default=None, ge=1950, le=2030)
    year_to: Optional[int] = Field(default=None, ge=1950, le=2030)
    open_access_only: bool = False
    limit_per_source: int = Field(default=6, ge=1, le=15)


class DiscoveredPaper(BaseModel):
    source: Literal["openalex", "arxiv", "semantic_scholar"]
    external_id: str
    doi: Optional[str] = None
    title: str
    abstract: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    pdf_url: Optional[str] = None
    landing_url: Optional[str] = None
    is_open_access: bool = False
    citation_count: Optional[int] = None
    recommendation_score: float = 0.0
    prerequisite_match: Literal["Beginner-Friendly", "Moderate Prerequisites", "Advanced Prerequisites"] = "Moderate Prerequisites"
    fit_reasons: list[str] = Field(default_factory=list)


class PaperSearchResponse(BaseModel):
    query: str
    total: int
    source_statuses: dict[str, str]
    profile_applied: bool
    papers: list[DiscoveredPaper]


class IngestDiscoveredRequest(BaseModel):
    source: Literal["openalex", "arxiv", "semantic_scholar"]
    external_id: str
    doi: Optional[str] = None
    title: str
    abstract: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    pdf_url: Optional[str] = None
    is_open_access: bool = False


# --- Paper Library & Ingestion ---
class PaperSection(BaseModel):
    name: str
    start_page: int
    end_page: int
    char_count: int = 0


class ExtractedPaperInfo(BaseModel):
    research_problem: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    future_work: list[str] = Field(default_factory=list)
    entities: list[dict[str, str]] = Field(default_factory=list)
    pipeline_notes: list[str] = Field(default_factory=list)


class PaperRecord(BaseModel):
    id: str
    owner_id: str
    source: Literal["upload", "openalex", "arxiv", "semantic_scholar"]
    external_id: Optional[str] = None
    doi: Optional[str] = None
    title: str
    abstract: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    pdf_url: Optional[str] = None
    storage_path: Optional[str] = None
    is_open_access: bool = False
    processing_status: Literal["pending", "queued", "processing", "completed", "metadata_only", "failed"]
    processing_stage: Optional[str] = None
    processing_error: Optional[str] = None
    page_count: int = 0
    ocr_pages_count: int = 0
    sections: list[PaperSection] = Field(default_factory=list)
    extracted_info: ExtractedPaperInfo = Field(default_factory=ExtractedPaperInfo)
    created_at: str
    updated_at: str


class PaperResponse(BaseModel):
    paper: PaperRecord
    chunk_count: int = 0


class PaperListResponse(BaseModel):
    papers: list[PaperRecord]
    total: int


class PaperStatusResponse(BaseModel):
    paper_id: str
    processing_status: str
    processing_stage: Optional[str] = None
    processing_error: Optional[str] = None
    page_count: int = 0
    ocr_pages_count: int = 0


class DeletePaperResponse(BaseModel):
    deleted: bool
    paper_id: str


# --- AI Paper Reader (RAG) ---
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ReaderAskRequest(BaseModel):
    paper_id: str
    question: str = Field(..., min_length=2, max_length=2000)
    mode: Literal["general", "terminology", "methodology", "datasets_metrics", "limitations"] = "general"
    history: list[ChatTurn] = Field(default_factory=list)


class CitationEvidence(BaseModel):
    chunk_id: str
    paper_id: str
    paper_title: str
    page_number: int
    section_name: str
    quote: str
    retrieval_score: float
    rerank_score: float
    nli_label: Literal["entailment", "neutral", "contradiction", "unverified"] = "unverified"
    nli_score: float = 0.0


class ReaderAskResponse(BaseModel):
    paper_id: str
    question: str
    mode: str
    answer: str
    citations: list[CitationEvidence]
    verification_summary: str
    retrieval_stats: dict[str, Any] = Field(default_factory=dict)


class ReaderQuizRequest(BaseModel):
    paper_id: str
    num_questions: int = Field(default=3, ge=1, le=5)
    focus: str = Field(default="methodology, datasets, and evaluation metrics", max_length=200)


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    page_number: int
    section_name: str


class ReaderQuizResponse(BaseModel):
    paper_id: str
    paper_title: str
    questions: list[QuizQuestion]


# --- Multi-Paper Comparison ---
class ComparePapersRequest(BaseModel):
    paper_ids: list[str] = Field(..., min_length=2, max_length=5)

    @field_validator("paper_ids")
    @classmethod
    def unique_ids(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("paper_ids must be unique")
        return v


class ComparisonCell(BaseModel):
    summary: str
    page_numbers: list[int] = Field(default_factory=list)
    supporting_quotes: list[str] = Field(default_factory=list)
    nli_label: Literal["entailment", "neutral", "contradiction", "unverified"] = "unverified"
    nli_score: float = 0.0


class ComparisonDimensionRow(BaseModel):
    dimension: str
    entries: dict[str, ComparisonCell]


class ComparePapersResponse(BaseModel):
    papers: list[dict[str, Any]]
    matrix: list[ComparisonDimensionRow]
    synthesis_notes: str
    evidence_warnings: list[str] = Field(default_factory=list)


# --- Research Gap Explorer ---
class GapExploreRequest(BaseModel):
    paper_ids: list[str] = Field(..., min_length=2, max_length=8)
    focus_topic: str = Field(default="", max_length=250)


class EvidenceStudyMatch(BaseModel):
    title: str
    source: str
    publication_year: Optional[int] = None
    doi: Optional[str] = None
    pdf_url: Optional[str] = None
    cosine_similarity: float
    nli_stance: Literal["supporting", "contradictory", "related_neutral"]
    nli_score: float
    snippet: str


class CandidateResearchGap(BaseModel):
    question: str
    search_query: str
    rationale: str
    novelty_assessment: Literal["literature_supported_gap", "partially_explored", "needs_further_verification"]
    max_literature_similarity: float
    supporting_studies: list[EvidenceStudyMatch] = Field(default_factory=list)
    contradictory_studies: list[EvidenceStudyMatch] = Field(default_factory=list)
    related_studies: list[EvidenceStudyMatch] = Field(default_factory=list)


class KnowledgeGraphNode(BaseModel):
    id: str
    label: str
    node_type: Literal["paper", "topic", "method", "dataset", "limitation"]
    paper_id: Optional[str] = None


class KnowledgeGraphEdge(BaseModel):
    source: str
    target: str
    relation: str


class GapExploreResponse(BaseModel):
    author_acknowledged_limitations: list[dict[str, Any]]
    observed_research_patterns: list[dict[str, Any]]
    candidate_research_gaps: list[CandidateResearchGap]
    unverified_novelty_claims: list[str]
    topics: list[dict[str, Any]]
    knowledge_graph: dict[str, Any]
    literature_search_statuses: dict[str, str]
    narrative_summary: str


# --- Feasibility Assessment ---
class FeasibilityRequest(BaseModel):
    idea_title: str = Field(..., min_length=3, max_length=240)
    idea_description: str = Field(..., min_length=10, max_length=2500)
    paper_ids: list[str] = Field(default_factory=list, max_length=5)
    target_weeks: int = Field(default=8, ge=1, le=52)


class FeasibilityDimensionScore(BaseModel):
    dimension: str
    score: int = Field(..., ge=0, le=100)
    weight: float
    rule_basis: str


class FeasibilityResponse(BaseModel):
    idea_title: str
    overall_score: int = Field(..., ge=0, le=100)
    difficulty_classification: str
    dimension_scores: list[FeasibilityDimensionScore]
    missing_prerequisites: list[str]
    resource_requirements: dict[str, Any]
    smaller_alternatives: list[dict[str, str]]
    recommended_learning_steps: list[str]
    llm_explanation: str
