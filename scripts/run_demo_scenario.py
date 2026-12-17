"""Live 13-Step End-to-End Prototype Demonstration Runner.

Executes the 2nd-year Computer Vision student scenario against the running
ResearchPilot server at http://127.0.0.1:8000 using real academic APIs,
real PDF documents, FAISS + BM25 + Cross-Encoder, Gemini, NLI, BERTopic,
NetworkX, and rule-based feasibility scoring.
"""
from __future__ import annotations

import time
from pathlib import Path
import httpx

BASE_URL = "http://127.0.0.1:8000"
HEADERS = {"X-User-Id": "demo-student-001"}
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


def main() -> None:
    client = httpx.Client(base_url=BASE_URL, headers=HEADERS, timeout=180.0)

    # Wait for server health
    for _ in range(20):
        try:
            h = client.get("/api/health")
            if h.status_code == 200:
                print("Health:", h.json())
                break
        except Exception:
            time.sleep(1)

    # Step 1: Create researcher profile
    prof = client.post(
        "/api/profile",
        json={
            "full_name": "Aarav Patel",
            "education_level": "2nd Year Undergraduate (B.Tech Engineering)",
            "academic_background": "Data Structures, Linear Algebra, Multivariable Calculus, Intro Python, Basic Neural Networks",
            "programming_skills": ["Python", "NumPy", "PyTorch (Beginner)", "OpenCV"],
            "math_knowledge": "Intermediate (Linear Algebra, Calculus, Basic Probability)",
            "ml_knowledge": "Beginner-Intermediate (CNNs, Transfer Learning, Basic Training Loops)",
            "research_interests": ["Computer Vision", "Lightweight Object Detection", "Edge AI"],
            "weekly_hours": 10,
            "gpu_resources": "Google Colab Free (T4 16GB, 4-hr session limit)",
        },
    )
    prof.raise_for_status()
    print("[Step 1] Profile saved:", prof.json()["profile"]["full_name"])

    # Step 2: Search Computer Vision papers
    search = client.post(
        "/api/papers/search",
        json={
            "query": "lightweight object detection mobile vision",
            "year_from": 2017,
            "open_access_only": True,
            "limit_per_source": 3,
        },
    )
    search.raise_for_status()
    search_data = search.json()
    print("[Step 2] Search results:", search_data["total"], "sources:", search_data["source_statuses"])

    # Step 3: Select and ingest 2 discovered papers with open-access PDFs (or fallback to our real arXiv PDFs)
    existing_lib = client.get("/api/papers").json()["papers"]
    paper_ids: list[str] = [p["id"] for p in existing_lib if p["processing_status"] == "completed"]

    if len(paper_ids) < 3:
        # Ingest up to 2 discovered papers with pdf_url
        with_pdfs = [p for p in search_data["papers"] if p.get("pdf_url")][:2]
        for dp in with_pdfs:
            ing = client.post(
                "/api/papers/ingest-discovered",
                json={
                    "source": dp["source"],
                    "external_id": dp["external_id"],
                    "doi": dp.get("doi"),
                    "title": dp["title"],
                    "abstract": dp.get("abstract"),
                    "authors": dp.get("authors", []),
                    "publication_year": dp.get("publication_year"),
                    "venue": dp.get("venue"),
                    "pdf_url": dp.get("pdf_url"),
                    "is_open_access": dp.get("is_open_access", True),
                },
            )
            ing.raise_for_status()
            paper_ids.append(ing.json()["paper"]["id"])

        # Step 4: Upload additional personal PDF
        personal_pdf = SAMPLE_DIR / "personal_cv_defect_detection_draft.pdf"
        up = client.post(
            "/api/papers/upload",
            files={"file": (personal_pdf.name, personal_pdf.read_bytes(), "application/pdf")},
            data={"title": "Lightweight Attention-Guided Surface Defect Detection on Edge GPUs", "publication_year": "2025"},
        )
        up.raise_for_status()
        paper_ids.append(up.json()["paper"]["id"])

        # Also ensure MobileNets real arXiv PDF is uploaded if discovered papers lacked full PDFs
        mobilenet_pdf = SAMPLE_DIR / "arxiv_mobilenets_efficient_cnn.pdf"
        if mobilenet_pdf.exists():
            up2 = client.post(
                "/api/papers/upload",
                files={"file": (mobilenet_pdf.name, mobilenet_pdf.read_bytes(), "application/pdf")},
                data={"title": "MobileNets: Efficient Convolutional Neural Networks for Mobile Vision Applications", "publication_year": "2017"},
            )
            up2.raise_for_status()
            paper_ids.append(up2.json()["paper"]["id"])

        # Step 5: Poll until processing completes
        for pid in list(paper_ids):
            for _ in range(120):
                st = client.get(f"/api/papers/{pid}/status").json()
                if st["processing_status"] in {"completed", "metadata_only", "failed"}:
                    print(f"[Step 5] Paper {pid[:8]} -> {st['processing_status']} ({st['page_count']}p)")
                    break
                time.sleep(0.5)

    lib_ready = [
        p for p in client.get("/api/papers").json()["papers"]
        if p["processing_status"] in {"completed", "metadata_only"}
    ]
    selected_three = [p["id"] for p in lib_ready[:3]]
    print("[Step 5] Ready papers in library:", len(lib_ready), "Using 3 for demo:", [p["title"][:40] for p in lib_ready[:3]])

    # Steps 6 & 7: Ask AI to explain methodology with page-level citations
    target_pid = selected_three[0]
    ask = client.post(
        "/api/reader/ask",
        json={
            "paper_id": target_pid,
            "question": "Explain the proposed methodology step by step and cite exact page numbers.",
            "mode": "methodology",
            "history": [],
        },
    )
    ask.raise_for_status()
    ask_data = ask.json()
    print("[Steps 6-7] Reader Answer (chars):", len(ask_data["answer"]))
    print("[Steps 6-7] Citations:", [(c["page_number"], c["nli_label"], c["nli_score"]) for c in ask_data["citations"]])
    print("[Steps 6-7] Verification:", ask_data["verification_summary"])

    # Step 8: Compare three papers
    comp = client.post("/api/papers/compare", json={"paper_ids": selected_three})
    comp.raise_for_status()
    comp_data = comp.json()
    print("[Step 8] Comparison rows:", [r["dimension"] for r in comp_data["matrix"]])
    print("[Step 8] Synthesis:", comp_data["synthesis_notes"][:180])

    # Steps 9, 10, 11, 12: Research Gap Explorer
    gaps = client.post(
        "/api/gaps/explore",
        json={
            "paper_ids": selected_three,
            "focus_topic": "lightweight edge object detection and surface defect inspection",
        },
    )
    gaps.raise_for_status()
    gap_data = gaps.json()
    print("[Step 9] Extracted Limitations:", len(gap_data["author_acknowledged_limitations"]))
    print("[Step 10] Candidate Questions:", [g["question"] for g in gap_data["candidate_research_gaps"]])
    print("[Steps 11-12] Literature statuses:", gap_data["literature_search_statuses"])
    for g in gap_data["candidate_research_gaps"]:
        print(
            f"   Gap '{g['question'][:60]}...' -> {g['novelty_assessment']} | max_cos={g['max_literature_similarity']} "
            f"| supporting={len(g['supporting_studies'])} | contradictory={len(g['contradictory_studies'])}"
        )

    # Step 13: Assess feasibility of first candidate direction
    first_gap = gap_data["candidate_research_gaps"][0]
    feas = client.post(
        "/api/feasibility",
        json={
            "idea_title": first_gap["question"][:200],
            "idea_description": first_gap["rationale"],
            "paper_ids": selected_three,
            "target_weeks": 8,
        },
    )
    feas.raise_for_status()
    feas_data = feas.json()
    print("[Step 13] Feasibility Score:", feas_data["overall_score"], "|", feas_data["difficulty_classification"])
    print("[Step 13] Explanation:", feas_data["llm_explanation"][:220])
    print("ALL 13 DEMO STEPS COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
