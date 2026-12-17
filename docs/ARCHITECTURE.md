# ResearchPilot — System Architecture & AI/ML Stack Mapping

## 1. High-Level System Architecture

The architecture separates **User-Facing Feature Workflows** from the **Shared Document Ingestion Pipeline**, ensuring that both personally uploaded PDFs and discovered open-access papers with full-text PDFs pass through the exact same page-preserving extraction, sectioning, embedding, and indexing pipeline.

```mermaid
flowchart TB
    User([Student / Researcher]) --> React[React.js + Vite + Tailwind CSS\nRecharts + Interactive Knowledge Graph]
    React -->|HTTPS / REST + Multipart JSON| FastAPI[FastAPI Backend\nPydantic Validation + User Access Control]
    FastAPI --> Router[API Request Router]

    subgraph UserFacingFeatures["User-Facing Feature Services"]
        direction TB
        F_Profile[Researcher Profile Service]
        F_Discover[Academic Discovery &\nPrerequisite Ranker]
        F_Reader[AI Paper Reader\nHybrid RAG + NLI Verification]
        F_Compare[Multi-Paper Comparison\n2-5 Papers + Evidence Validation]
        F_Gap[Research Gap Explorer\nTopic Modeling + Graph + Literature Verification]
        F_Feasibility[Feasibility Evaluator\nRule-Based Scorer + LLM Explainer]
    end

    Router --> F_Profile
    Router --> F_Discover
    Router --> F_Reader
    Router --> F_Compare
    Router --> F_Gap
    Router --> F_Feasibility
    Router -->|Trigger Async Job| Worker[FastAPI BackgroundTasks\nDocument Ingestion Worker]

    subgraph SharedIngestionPipeline["Shared Document Ingestion & Indexing Pipeline"]
        direction TB
        Ingest_Val[1. PDF Validation & Owner Binding] --> Ingest_Store[2. Original PDF Storage]
        Ingest_Store --> Ingest_PyMuPDF[3. PyMuPDF Page-by-Page Text Extraction]
        Ingest_PyMuPDF -->|Low text / Scanned page| Ingest_OCR[4. Tesseract OCR Fallback]
        Ingest_PyMuPDF --> Ingest_Sec[5. Academic Section Identifier]
        Ingest_OCR --> Ingest_Sec
        Ingest_Sec --> Ingest_NLP[6. SciBERT & spaCy Entity / Info Extraction]
        Ingest_Sec --> Ingest_Chunk[7. Page-Preserving Semantic Chunking]
        Ingest_Chunk --> Ingest_Emb[8. SentenceTransformers\nall-MiniLM-L6-v2 Embeddings]
        Ingest_Emb --> Ingest_FAISS[9. Per-Owner FAISS Vector Index]
        Ingest_Chunk --> Ingest_BM25[9b. BM25 Lexical Index]
        Ingest_NLP --> Ingest_Meta[10. Document Metadata & Status Persistence]
    end

    Worker --> Ingest_Val
    F_Discover -->|Optional Full-Text Ingest| Worker

    subgraph DataAndStorage["Persistence & Vector Store"]
        PG[(Supabase PostgreSQL\nor Local SQLite MVP)]
        Storage[(Supabase Storage\nor Local Object Store)]
        FAISS[(FAISS Local Vector Index\nUser-Scoped Partitioning)]
    end

    subgraph ExternalAcademicAPIs["Academic Literature Sources"]
        OpenAlex[OpenAlex API]
        ArXiv[arXiv API]
        S2[Semantic Scholar API]
    end

    subgraph AIMLModels["AI / ML & Verification Layer"]
        SciBERT[SciBERT\nallenai/scibert_scivocab_uncased]
        SpaCy[spaCy\nen_core_web_sm]
        ST[SentenceTransformers\nall-MiniLM-L6-v2]
        CrossEnc[Cross-Encoder\nms-marco-MiniLM-L-6-v2]
        BM25Model[BM25Okapi]
        BERTopic[BERTopic + HDBSCAN]
        NX[NetworkX Knowledge Graph]
        NLI[NLI Model\ncross-encoder/nli-deberta-v3-small]
        Gemini[Google Gemini API]
    end

    F_Profile --> PG
    F_Discover --> PG
    F_Discover --> ExternalAcademicAPIs
    Ingest_Store --> Storage
    Ingest_Meta --> PG
    Ingest_FAISS --> FAISS
    Ingest_PyMuPDF -.-> Ingest_NLP

    Ingest_NLP --> SciBERT
    Ingest_NLP --> SpaCy
    Ingest_Emb --> ST

    F_Reader --> ST
    F_Reader --> BM25Model
    F_Reader --> FAISS
    F_Reader --> CrossEnc
    F_Reader --> Gemini
    F_Reader --> NLI

    F_Compare --> FAISS
    F_Compare --> SciBERT
    F_Compare --> Gemini
    F_Compare --> NLI

    F_Gap --> FAISS
    F_Gap --> BERTopic
    F_Gap --> NX
    F_Gap --> ExternalAcademicAPIs
    F_Gap --> ST
    F_Gap --> Gemini
    F_Gap --> NLI

    F_Feasibility --> PG
    F_Feasibility --> FAISS
    F_Feasibility --> Gemini
```

---

## 2. AI/ML Technology Stack Mapping

| Layer | Component / Model | Specific Role in ResearchPilot | Pipeline Stage |
|---|---|---|---|
| **Document Parsing** | **PyMuPDF (`fitz`)** | Extracts raw text page-by-page with exact `page_number` preservation, font-size heuristics for academic heading detection, and PDF structural validation. | Shared Ingestion (Steps 1, 3, 5) |
| **OCR Fallback** | **Tesseract OCR (`pytesseract`)** | Triggered automatically per page when PyMuPDF extracts fewer than 50 characters (scanned PDFs / image-only pages). Gracefully reports unavailability if binary is absent. | Shared Ingestion (Step 4) |
| **Scientific NLP** | **SciBERT** (`allenai/scibert_scivocab_uncased`) | Encodes scientific sentences/sections to classify research roles (Problem, Method, Dataset, Metric, Result, Limitation, Future Work) and extract scientific embeddings for comparison. | Shared Ingestion (Step 6), Comparison |
| **Entity Extraction** | **spaCy** (`en_core_web_sm` + scientific pattern matcher) | Extracts candidate tasks, methods, models, datasets, metrics, and technical terminology for structured summaries and knowledge graph nodes. | Shared Ingestion (Step 6), Knowledge Graph |
| **Bibliography (Optional)** | **GROBID** (optional HTTP service) | Configurable TEI-XML bibliography/citation parser when a local GROBID server is configured; falls back transparently to PyMuPDF + regex reference parsing when offline. | Shared Ingestion (Metadata) |
| **Dense Embeddings** | **SentenceTransformers** (`all-MiniLM-L6-v2`) | Generates 384-d normalized semantic vectors for all paper chunks, search queries, candidate research questions, and external abstract similarity scoring. | Ingestion (Step 8), RAG, Gap Explorer |
| **Vector Store** | **FAISS** (`IndexFlatIP` with per-owner ID mapping) | Fast cosine similarity search across user-owned paper chunks, strictly filtered by `owner_id` and selected `paper_ids`. | Ingestion (Step 9), RAG, Compare, Gap, Feasibility |
| **Lexical Retrieval** | **BM25 (`rank-bm25`)** | Exact-keyword & formula/acronym matching over paper chunks (e.g., `mAP@0.5`, `ResNet-50`, `IoU`), combined with FAISS via Reciprocal Rank Fusion (RRF). | AI Paper Reader |
| **Reranker** | **Cross-Encoder** (`cross-encoder/ms-marco-MiniLM-L-6-v2`) | Jointly scores `(query, chunk)` pairs on top-K hybrid candidates to surface the highest-precision passages before LLM prompting. | AI Paper Reader |
| **Topic Modeling & Clustering** | **BERTopic + HDBSCAN** | Clusters limitations, future-work statements, and method chunks across selected papers to surface recurring research themes. | Research Gap Explorer |
| **Knowledge Graph** | **NetworkX** | Builds a typed heterogeneous graph linking `Paper` -> `Topic` -> `Method` -> `Dataset` -> `Limitation` for structural gap inspection and UI graph visualization. | Research Gap Explorer |
| **Related-Work Similarity** | **Cosine Similarity** (SentenceTransformer vectors) | Measures semantic overlap between generated candidate research questions and newly retrieved OpenAlex/arXiv/Semantic Scholar abstracts. | Research Gap Explorer |
| **Evidence Verification** | **NLI Model** (`cross-encoder/nli-deberta-v3-small`) | Verifies entailment/neutral/contradiction between: (a) generated RAG/comparison claims and cited chunks, and (b) candidate research gaps and external literature abstracts. | RAG, Comparison, Gap Explorer |
| **Generative Reasoning** | **Google Gemini API** (`google-generativeai`) | Grounded explanation, quiz generation, structured 8-dimension comparison synthesis, candidate research question drafting, and feasibility narrative explanation. Strictly requires `GEMINI_API_KEY`. | Reader, Comparison, Gap Explorer, Feasibility |
| **Feasibility Scoring** | **Transparent Rule-Based Engine** | Deterministic weighted scoring across knowledge prerequisites, compute/GPU tier, dataset accessibility, implementation complexity, and weekly time budget, paired with Gemini explanations. | Feasibility Assessment |
