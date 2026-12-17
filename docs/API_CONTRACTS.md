# ResearchPilot — REST API Contracts

Base URL: `http://localhost:8000`
Authentication / User Scoping Header: `X-User-Id` (defaults to `demo-student-001` if omitted during local hackathon evaluation; every profile, paper, chunk, vector, and report is strictly partitioned by `owner_id`).

---

## 1. `POST /api/profile` — Create or Update Researcher Profile
- **Request Body (`application/json`)**:
  ```json
  {
    "full_name": "Aarav Sharma",
    "education_level": "2nd Year Undergraduate (B.Tech CSE)",
    "academic_background": "Data Structures, Linear Algebra, Intro Python, Basic Neural Networks",
    "programming_skills": ["Python", "NumPy", "PyTorch (Beginner)"],
    "math_knowledge": "Intermediate (Calculus, Linear Algebra, Basic Probability)",
    "ml_knowledge": "Beginner-Intermediate (CNNs, basic PyTorch training loops)",
    "research_interests": ["Computer Vision", "Object Detection", "Efficient Deep Learning"],
    "weekly_hours": 10,
    "gpu_resources": "Google Colab Free (T4 16GB, limited sessions)"
  }
  ```
- **Backend Steps**: Validate fields with Pydantic -> Upsert `researcher_profiles` row keyed by `owner_id`.
- **AI/ML Components**: None (used downstream by Discovery Ranker and Feasibility Scorer).
- **Success (`200 OK`)**: `{ "profile": { ... } }`
- **Error (`422 Unprocessable Entity`)**: `{ "detail": "Validation error...", "code": "VALIDATION_ERROR" }`

## 2. `GET /api/profile` — Retrieve Researcher Profile
- **Request**: Header `X-User-Id`
- **Backend Steps**: Query `researcher_profiles` where `owner_id = X-User-Id`.
- **Success (`200 OK`)**: `{ "profile": { ... } }`
- **Error (`404 Not Found`)**: `{ "detail": "Researcher profile not found", "code": "PROFILE_NOT_FOUND" }`

## 3. `POST /api/papers/search` — Search Academic Papers
- **Request Body (`application/json`)**:
  ```json
  {
    "query": "lightweight object detection edge devices",
    "year_from": 2020,
    "year_to": 2026,
    "open_access_only": true,
    "limit_per_source": 6
  }
  ```
- **Backend Steps**: Fetch researcher profile -> Query OpenAlex, arXiv, and Semantic Scholar concurrently -> Deduplicate by DOI / normalized title -> Match against profile prerequisites & interests -> Rank.
- **AI/ML Components**: Profile-aware prerequisite & semantic/lexical relevance ranker.
- **Success (`200 OK`)**: `{ "query": "...", "total": 12, "source_statuses": { "openalex": "ok", "arxiv": "ok", "semantic_scholar": "rate_limited_fallback_skipped" }, "papers": [ ... ] }`
- **Error (`400 Bad Request` / `502 Bad Gateway`)**: `{ "detail": "...", "code": "SEARCH_FAILED" }`

## 4. `POST /api/papers/upload` — Upload Personal PDF
- **Request (`multipart/form-data`)**: `file` (PDF binary, max 25 MB), optional `title` (string), optional `authors` (comma-separated string), optional `publication_year` (int).
- **Backend Steps**: Validate MIME & `%PDF-` magic header -> Store original PDF -> Insert `papers` record (`status="queued"`) -> Enqueue `BackgroundTasks` ingestion job.
- **AI/ML Components**: Background trigger for PyMuPDF, Tesseract OCR, SciBERT/spaCy, SentenceTransformers, FAISS, BM25.
- **Success (`202 Accepted`)**: `{ "paper": { "id": "...", "processing_status": "queued", ... } }`
- **Error (`400 Bad Request` / `413 Payload Too Large`)**: `{ "detail": "Invalid PDF file...", "code": "INVALID_PDF" }`

## 5. `POST /api/papers/ingest-discovered` — Import & Process a Discovered Paper
- **Request Body (`application/json`)**: Discovered paper metadata (`title`, `abstract`, `authors`, `publication_year`, `doi`, `pdf_url`, `source`, `external_id`, `is_open_access`).
- **Backend Steps**: Persist paper in `papers` table -> If `pdf_url` exists, download PDF in background and run the exact same Shared Ingestion Pipeline; if no PDF full text is available, index abstract as `metadata_only` with clear notice.
- **Success (`202 Accepted`)**: `{ "paper": { "id": "...", "processing_status": "queued" } }`

## 6. `GET /api/papers` — Retrieve Paper Library
- **Backend Steps**: Query `papers` where `owner_id = X-User-Id` ordered by `created_at DESC`.
- **Success (`200 OK`)**: `{ "papers": [ ... ], "total": 4 }`

## 7. `GET /api/papers/{id}` — Retrieve Single Paper Details
- **Backend Steps**: Fetch paper + sections + extracted scientific info + chunk count (owner-checked).
- **Success (`200 OK`)**: `{ "paper": { ... }, "chunk_count": 42 }`
- **Error (`404 Not Found`)**: `{ "detail": "Paper not found", "code": "PAPER_NOT_FOUND" }`

## 8. `GET /api/papers/{id}/status` — Processing Status
- **Backend Steps**: Return `processing_status`, `processing_stage`, `processing_error`, `page_count`, `ocr_pages_count`.
- **Success (`200 OK`)**: `{ "paper_id": "...", "processing_status": "completed", "processing_stage": "indexed", "page_count": 11, "ocr_pages_count": 0 }`

## 9. `DELETE /api/papers/{id}` — Delete Paper
- **Backend Steps**: Verify ownership -> Remove chunks from SQLite/Postgres -> Rebuild/remove FAISS entries for `paper_id` -> Delete PDF file from storage -> Delete `papers` row.
- **Success (`200 OK`)**: `{ "deleted": true, "paper_id": "..." }`

## 10. `POST /api/reader/ask` — RAG Question Answering
- **Request Body (`application/json`)**:
  ```json
  {
    "paper_id": "...",
    "question": "Explain the attention mechanism and loss function step by step.",
    "mode": "methodology",
    "history": [{ "role": "user", "content": "..." }, { "role": "assistant", "content": "..." }]
  }
  ```
- **Backend Steps**: Embed question -> FAISS dense top-12 + BM25 sparse top-12 -> Reciprocal Rank Fusion -> Cross-Encoder rerank to top-5 -> Gemini grounded generation -> NLI entailment verification per citation.
- **AI/ML Components**: `all-MiniLM-L6-v2`, FAISS, `BM25Okapi`, `ms-marco-MiniLM-L-6-v2`, Gemini API, NLI model.
- **Success (`200 OK`)**: `{ "answer": "...", "citations": [{ "chunk_id": "...", "page_number": 4, "section_name": "Method", "quote": "...", "nli_label": "entailment", "nli_score": 0.91 }], "retrieval_stats": { ... } }`
- **Error (`503 Service Unavailable`)**: `{ "detail": "GEMINI_API_KEY is not configured...", "code": "GEMINI_KEY_MISSING" }`

## 11. `POST /api/reader/quiz` — Generate Comprehension Knowledge Check
- **Request Body (`application/json`)**: `{ "paper_id": "...", "num_questions": 3, "focus": "methodology and datasets" }`
- **Backend Steps**: Sample key chunks across Abstract/Method/Experiments -> Gemini generates multiple-choice questions strictly grounded in passages with page citations -> Return structured questions.
- **Success (`200 OK`)**: `{ "paper_id": "...", "questions": [{ "question": "...", "options": ["..."], "correct_index": 1, "explanation": "...", "page_number": 5 }] }`

## 12. `POST /api/papers/compare` — Compare 2–5 Papers
- **Request Body (`application/json`)**: `{ "paper_ids": ["id1", "id2", "id3"] }`
- **Backend Steps**: Validate 2 <= len <= 5 and ownership -> Retrieve dimension-targeted passages from FAISS + SciBERT/spaCy extracted signals -> Gemini structured synthesis across 8 dimensions -> NLI evidence validation against source chunks.
- **Success (`200 OK`)**: `{ "papers": [...], "matrix": [{ "dimension": "Methodology", "entries": { "id1": { "summary": "...", "page_numbers": [3, 4], "nli_verified": true } } }], "synthesis_notes": "..." }`

## 13. `POST /api/gaps/explore` — Explore Research Gaps
- **Request Body (`application/json`)**: `{ "paper_ids": ["id1", "id2", "id3"], "focus_topic": "real-time vision transformers on edge GPUs" }`
- **Backend Steps**: Extract limitations & future work chunks -> BERTopic + HDBSCAN clustering -> NetworkX knowledge graph construction -> Gemini drafts candidate research questions & academic queries -> Search OpenAlex/arXiv/S2 -> SentenceTransformer cosine similarity vs retrieved abstracts -> NLI supporting/contradictory evidence classification -> Report separated into 4 epistemic tiers.
- **Success (`200 OK`)**: `{ "author_acknowledged_limitations": [...], "observed_research_patterns": [...], "candidate_research_gaps": [...], "unverified_novelty_claims": [...], "topics": [...], "knowledge_graph": { "nodes": [...], "edges": [...] } }`

## 14. `POST /api/feasibility` — Assess Research Feasibility
- **Request Body (`application/json`)**:
  ```json
  {
    "idea_title": "Quantized Knowledge Distillation for Edge Defect Detection",
    "idea_description": "Distill a ViT teacher into a MobileNet-style student on NEU-DET surface defect dataset.",
    "paper_ids": ["id1", "id2"],
    "target_weeks": 8
  }
  ```
- **Backend Steps**: Retrieve researcher profile -> Optional FAISS retrieval for referenced method/dataset requirements -> Deterministic rule-based scoring across 5 dimensions -> Gemini generates tailored explanation, missing prerequisites, smaller experimental alternatives, and learning steps.
- **Success (`200 OK`)**: `{ "overall_score": 74, "difficulty_classification": "Moderate — Achievable with Guided Scaffolding", "dimension_scores": [...], "missing_prerequisites": [...], "resource_requirements": {...}, "smaller_alternatives": [...], "recommended_learning_steps": [...], "llm_explanation": "..." }`
