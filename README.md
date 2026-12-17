# ResearchPilot — AI-Powered Research Assistant

ResearchPilot is a functional hackathon prototype built to help undergraduate students discover reliable academic papers, read complex literature with page-grounded RAG citations, compare methodologies across papers, explore evidence-verified research gaps, and assess research feasibility against their knowledge, time, and compute resources.

## Documentation & Deliverables

- **System Architecture & AI/ML Stack Mapping**: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Six Detailed UML Sequence Diagrams**: [docs/SEQUENCE_DIAGRAMS.md](docs/SEQUENCE_DIAGRAMS.md)
- **REST API Contracts**: [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md)
- **Supabase PostgreSQL + RLS + Storage Schema**: [supabase/schema.sql](supabase/schema.sql)

## Prerequisites

- **Python 3.11+** (tested on Python 3.13)
- **Node.js 20+** and `npm`
- **Google Gemini API Key** (`GEMINI_API_KEY` in `.env`) — required for LLM synthesis, RAG explanations, comparisons, gap questions, and feasibility narratives.
- *(Optional)* **Tesseract OCR** binary installed on PATH for scanned/image-only PDF pages.
- *(Optional)* **Supabase project** credentials (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`) to mirror storage and run the Postgres schema in `supabase/schema.sql`. Local SQLite + disk storage runs out of the box for the hackathon MVP.

## Installation & Setup

### 1. Configure Environment Variables

Edit `.env` at the project root (copied from `.env.example`):

```env
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

### 2. Backend Setup

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend\requirements.txt
```

Start the FastAPI backend:

```powershell
.\.venv\Scripts\uvicorn.exe backend.main:app --reload --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### 3. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

## Demonstration Scenario (2nd-Year Engineering Student — Computer Vision)

1. Navigate to **Researcher Profile** and click **Load 2nd-Year CV Student Demo** (or fill in your background, 10 hrs/week, Colab Free T4 GPU), then save.
2. Open **Discover Papers**, search `lightweight object detection computer vision`, and review results from OpenAlex, arXiv, and Semantic Scholar ranked by prerequisite fit.
3. Click **Ingest to Library** on 2–3 open-access Computer Vision papers (e.g., from arXiv).
4. Optionally run `.\.venv\Scripts\python.exe scripts\prepare_demo_data.py` to generate a sample personal CV project PDF in `sample_data/` (or upload any PDF of your own) via **My Library**.
5. Wait for background processing (`PyMuPDF` → `Tesseract OCR` if needed → `SciBERT/spaCy` → `all-MiniLM-L6-v2` → `FAISS + BM25`).
6. Open **AI Paper Reader** (split-screen PDF + assistant), ask for a step-by-step explanation of the methodology, and click any page-level NLI-verified citation to jump the PDF viewer.
7. Open **Compare Papers**, select 2–5 processed papers, and inspect the 8-dimension comparison matrix with page numbers.
8. Open **Research Gap Explorer**, explore the clustered limitation themes, NetworkX knowledge graph, candidate research questions, live literature matches, and separated epistemic tiers.
9. Click **Assess Feasibility** on a candidate gap (or open **Feasibility**) to inspect the transparent rule-based breakdown and tailored learning roadmap.

## Automated Tests

```powershell
.\.venv\Scripts\pytest.exe tests\test_api.py -v
```
