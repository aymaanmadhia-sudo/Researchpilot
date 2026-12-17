# ResearchPilot — UML Sequence Diagrams

All six core workflows are modeled using UML sequence diagrams (`sequenceDiagram`) with `autonumber`, `alt`, `opt`, and `loop` blocks.
- **Solid arrows (`->>`)**: HTTP API requests or synchronous/triggered calls.
- **Dashed arrows (`-->>`)**: Responses or return values.
- **Internal Python calls** are explicitly prefixed `[internal]` vs external HTTP/REST calls `[HTTP ...]`.

---

## Flow 1: Academic Paper Discovery

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant Supabase as Supabase / DB Store
    participant APIs as Academic APIs (OpenAlex / arXiv / S2)
    participant Ranker as Recommendation Engine

    Student->>React: Enter topic, year & open-access filters
    React->>FastAPI: [HTTP POST /api/papers/search] JSON query + filters
    FastAPI->>Supabase: [internal] db.get_profile(owner_id)
    Supabase-->>FastAPI: ResearcherProfile (skills, interests, GPU, hours)

    par Concurrent Academic Source Queries
        FastAPI->>APIs: [HTTP GET] OpenAlex /works?search=...
        APIs-->>FastAPI: OpenAlex JSON works + OA PDF URLs
    and
        FastAPI->>APIs: [HTTP GET] arXiv /api/query?search_query=...
        APIs-->>FastAPI: Atom XML entries + arXiv PDF URLs
    and
        FastAPI->>APIs: [HTTP GET] Semantic Scholar /paper/search
        alt Semantic Scholar Available (200 OK)
            APIs-->>FastAPI: S2 JSON papers + openAccessPdf
        else Rate Limited / Unavailable (429/5xx)
            APIs-->>FastAPI: HTTP Error (logged as degraded source)
        end
    end

    FastAPI->>FastAPI: [internal] deduplicate_by_doi_and_title(results)
    FastAPI->>Ranker: [internal] score_and_rank_papers(papers, profile)
    loop For each candidate paper
        Ranker->>Ranker: [internal] match_prerequisites(paper.abstract, profile)
        Ranker->>Ranker: [internal] compute_relevance_and_fit_score()
    end
    Ranker-->>FastAPI: Ranked papers + fit_score + prerequisite_tags
    FastAPI-->>React: [HTTP 200 JSON] Ranked results + source_statuses
    React-->>Student: Render paper table, PDF badges & fit explanations
```

---

## Flow 2: Personal PDF Upload and Processing

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant Storage as Supabase Storage / Local Store
    participant PyMuPDF as PyMuPDF (fitz)
    participant OCR as Tesseract OCR
    participant SciBERT as SciBERT + spaCy
    participant Chunk as Semantic Chunker
    participant ST as SentenceTransformers
    participant FAISS as FAISS Vector Index
    participant PG as PostgreSQL / SQLite

    Student->>React: Select PDF file & optional title
    React->>FastAPI: [HTTP POST /api/papers/upload] Multipart PDF + X-User-Id
    FastAPI->>FastAPI: [internal] validate_pdf_header_and_size(file)
    alt Invalid MIME, corrupted header, or > 25MB
        FastAPI-->>React: [HTTP 400 JSON] Validation error details
        React-->>Student: Show upload error alert
    else Valid PDF
        FastAPI->>Storage: [internal] save_original_pdf(owner_id, paper_id, bytes)
        Storage-->>FastAPI: storage_path
        FastAPI->>PG: [internal] insert_paper(status="queued", storage_path)
        PG-->>FastAPI: paper_record (id, status="queued")
        FastAPI->>FastAPI: [internal] BackgroundTasks.add_task(run_ingestion_pipeline, paper_id)
        FastAPI-->>React: [HTTP 202 JSON] {paper_id, status: "queued"}
        React-->>Student: Display "Processing queued" badge

        FastAPI->>PG: [internal] update_status(paper_id, "processing", stage="extracting_text")
        FastAPI->>PyMuPDF: [internal] extract_pages_with_layout(pdf_bytes)
        loop For each page (1..N)
            PyMuPDF-->>FastAPI: page_text + font_spans (page_number)
            opt len(page_text.strip()) < 50 chars
                FastAPI->>OCR: [internal] ocr_page_image(pixmap)
                OCR-->>FastAPI: ocr_text (or graceful warning if binary missing)
            end
        end

        FastAPI->>PG: [internal] update_status(stage="analyzing_sections")
        FastAPI->>SciBERT: [internal] identify_sections_and_extract_entities(pages)
        SciBERT-->>FastAPI: sections + structured_info (methods, datasets, limitations)

        FastAPI->>Chunk: [internal] build_page_preserving_chunks(pages, sections)
        Chunk-->>FastAPI: chunks[] (text, page_number, section_name)

        FastAPI->>PG: [internal] update_status(stage="embedding_and_indexing")
        FastAPI->>ST: [internal] encode_normalized(chunk_texts)
        ST-->>FastAPI: float32 embeddings (N x 384)
        FastAPI->>FAISS: [internal] add_vectors_with_owner(owner_id, paper_id, embeddings)
        FAISS-->>FastAPI: faiss_vector_ids[]
        FastAPI->>PG: [internal] save_chunks_and_mark_completed(paper_id, chunks, faiss_ids)
        PG-->>FastAPI: Updated status="completed"

        loop Poll status until terminal state
            React->>FastAPI: [HTTP GET /api/papers/{id}/status]
            FastAPI->>PG: [internal] get_paper_status(id, owner_id)
            PG-->>FastAPI: {status, stage, page_count}
            FastAPI-->>React: [HTTP 200 JSON] status payload
        end
        React-->>Student: Paper ready in Library & Reader
    end
```

---

## Flow 3: RAG Paper Reader

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant ST as SentenceTransformers
    participant BM25 as BM25 Index
    participant FAISS as FAISS Vector Index
    participant CE as Cross-Encoder Reranker
    participant Gemini as Google Gemini API
    participant NLI as NLI Verification Model

    Student->>React: Ask question in split-screen Reader (with chat history)
    React->>FastAPI: [HTTP POST /api/reader/ask] {paper_id, question, history}
    FastAPI->>FastAPI: [internal] verify_paper_ownership_and_status(paper_id, owner_id)

    FastAPI->>ST: [internal] encode_query(question)
    ST-->>FastAPI: query_embedding (1 x 384)

    par Hybrid Retrieval
        FastAPI->>FAISS: [internal] search_dense(owner_id, paper_id, query_embedding, top_k=12)
        FAISS-->>FastAPI: dense_candidates (chunk_id, score)
    and
        FastAPI->>BM25: [internal] search_sparse(paper_id, question, top_k=12)
        BM25-->>FastAPI: sparse_candidates (chunk_id, bm25_score)
    end

    FastAPI->>FastAPI: [internal] reciprocal_rank_fusion(dense, sparse, k=60)
    FastAPI->>CE: [internal] rerank_pairs(question, fused_chunks[:10])
    CE-->>FastAPI: top_5_reranked_chunks (with page_number & section_name)

    FastAPI->>FastAPI: [internal] build_grounded_prompt(question, history, top_5_chunks)
    FastAPI->>Gemini: [HTTP POST] generate_content(grounded_prompt)
    alt GEMINI_API_KEY valid & API responds
        Gemini-->>FastAPI: Structured JSON answer + cited chunk_ids
    else Missing key or API failure
        Gemini-->>FastAPI: Error
        FastAPI-->>React: [HTTP 503 JSON] Explicit Gemini API configuration/runtime error
    end

    FastAPI->>NLI: [internal] verify_claims_against_chunks(answer_claims, top_5_chunks)
    NLI-->>FastAPI: entailment_scores & verification_status per citation
    FastAPI-->>React: [HTTP 200 JSON] {answer, citations[{page_number, quote, nli_label, score}], verification_summary}
    React-->>Student: Display answer + clickable page-level evidence cards
```

---

## Flow 4: Research Paper Comparison

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant FAISS as FAISS Vector Index
    participant SciBERT as SciBERT + Extractor
    participant Gemini as Google Gemini API
    participant NLI as NLI Evidence Validator

    Student->>React: Select 2 to 5 processed papers & click Compare
    React->>FastAPI: [HTTP POST /api/papers/compare] {paper_ids[2..5]}
    FastAPI->>FastAPI: [internal] validate_count_and_ownership(paper_ids, owner_id)

    loop For each selected paper
        FastAPI->>FAISS: [internal] retrieve_dimension_passages(paper_id, dimensions)
        FAISS-->>FastAPI: Top passages per dimension (with page_number)
        FastAPI->>SciBERT: [internal] extract_scientific_signals(passages)
        SciBERT-->>FastAPI: Structured candidate snippets (problem, method, dataset, metric, result, limitations, future_work)
    end

    FastAPI->>Gemini: [HTTP POST] synthesize_comparison_matrix(papers_evidence)
    Gemini-->>FastAPI: Structured comparison JSON across 8 dimensions + page citations

    FastAPI->>NLI: [internal] validate_comparison_evidence(comparison_cells, source_passages)
    NLI-->>FastAPI: Verified cell confidence & flagged unsupported claims
    FastAPI-->>React: [HTTP 200 JSON] Comparison matrix + supporting citations + validation flags
    React-->>Student: Render multi-paper comparison table & evidence drawer
```

---

## Flow 5: Research Gap Exploration

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant FAISS as FAISS Index
    participant BERTopic as BERTopic + HDBSCAN
    participant NX as NetworkX Graph Builder
    participant APIs as Academic APIs (OpenAlex / arXiv / S2)
    participant Gemini as Google Gemini API
    participant NLI as NLI Evidence Verifier

    Student->>React: Select 2+ papers & topic focus -> Explore Gaps
    React->>FastAPI: [HTTP POST /api/gaps/explore] {paper_ids, focus_topic}
    FastAPI->>FAISS: [internal] fetch_limitations_future_work_and_methods(paper_ids)
    FAISS-->>FastAPI: Extracted passages with page citations

    FastAPI->>BERTopic: [internal] fit_transform_topics_and_hdbscan(passages)
    BERTopic-->>FastAPI: Recurring themes, topic clusters & keywords

    FastAPI->>NX: [internal] build_knowledge_graph(papers, topics, methods, datasets, limitations)
    NX-->>FastAPI: Graph nodes & edges JSON + centrality metrics

    FastAPI->>Gemini: [HTTP POST] draft_candidate_questions_and_queries(themes, limitations)
    Gemini-->>FastAPI: Candidate research questions + academic search queries

    loop For each candidate research question
        FastAPI->>APIs: [HTTP GET] Search OpenAlex / arXiv / Semantic Scholar with query
        APIs-->>FastAPI: Related literature abstracts & metadata
        FastAPI->>FastAPI: [internal] compute_cosine_similarity(question_emb, related_abstract_embs)
        FastAPI->>NLI: [internal] classify_supporting_and_contradictory_evidence(question, abstracts)
        NLI-->>FastAPI: Supporting evidence, contradictory evidence & novelty status
    end

    FastAPI->>Gemini: [HTTP POST] compile_gap_report(author_limitations, patterns, verified_candidates)
    Gemini-->>FastAPI: Grounded gap exploration narrative
    FastAPI-->>React: [HTTP 200 JSON] Separated buckets (Author Limitations, Patterns, Candidate Gaps, Unverified Novelty Claims) + Knowledge Graph
    React-->>Student: Render interactive NetworkX graph & evidence-based gap report
```

---

## Flow 6: Feasibility Assessment

```mermaid
sequenceDiagram
    autonumber
    participant Student
    participant React as React Frontend
    participant FastAPI as FastAPI Backend
    participant Supabase as Supabase / DB Store
    participant Scorer as Rule-Based Feasibility Scorer
    participant FAISS as FAISS Vector Index
    participant Gemini as Google Gemini API

    Student->>React: Submit candidate research idea (or select from Gap Explorer)
    React->>FastAPI: [HTTP POST /api/feasibility] {idea_title, idea_description, paper_ids, target_weeks}
    FastAPI->>Supabase: [internal] get_profile(owner_id)
    Supabase-->>FastAPI: Profile (education, math, ML, programming, weekly_hours, GPU)

    opt paper_ids provided
        FastAPI->>FAISS: [internal] retrieve_method_and_dataset_complexity(idea_description, paper_ids)
        FAISS-->>FastAPI: Referenced architectures, datasets & compute hints
    end

    FastAPI->>Scorer: [internal] evaluate_rules(profile, idea_description, paper_context, target_weeks)
    Scorer->>Scorer: [internal] score_prerequisite_match()
    Scorer->>Scorer: [internal] score_compute_and_gpu_fit()
    Scorer->>Scorer: [internal] score_dataset_and_time_budget()
    Scorer-->>FastAPI: Transparent dimension scores, weights, difficulty_tier & missing_prereqs

    FastAPI->>Gemini: [HTTP POST] explain_feasibility_and_alternatives(rule_breakdown, profile, idea)
    Gemini-->>FastAPI: Narrative explanation, smaller experimental alternatives & learning roadmap
    FastAPI-->>React: [HTTP 200 JSON] Rule-based score breakdown + Gemini recommendations
    React-->>Student: Display feasibility gauge, Recharts breakdown & action plan
```
