"""End-to-end pipeline verification using real downloaded arXiv CV PDFs and personal sample PDF."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.feasibility import _evaluate_rule_based_scores
from backend.services.gap_explorer import _build_knowledge_graph, _cluster_topics_bertopic_or_hdbscan
from backend.services.vector_store import hybrid_retrieve_and_rerank

client = TestClient(app)
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


def test_real_cv_pdfs_ingestion_retrieval_graph_and_feasibility():
    owner = "e2e-cv-student"
    headers = {"X-User-Id": owner}

    profile_payload = {
        "full_name": "Aarav Patel",
        "education_level": "2nd Year Undergraduate (B.Tech Engineering)",
        "academic_background": "Data Structures, Linear Algebra, Intro Python, Basic CNNs",
        "programming_skills": ["Python", "PyTorch", "OpenCV"],
        "math_knowledge": "Intermediate (Linear Algebra, Calculus)",
        "ml_knowledge": "Beginner-Intermediate (CNNs, Transfer Learning)",
        "research_interests": ["Computer Vision", "Lightweight Object Detection"],
        "weekly_hours": 10,
        "gpu_resources": "Google Colab Free (T4 16GB)",
    }
    assert client.post("/api/profile", json=profile_payload, headers=headers).status_code == 200

    pdf_files = [
        ("personal_cv_defect_detection_draft.pdf", "Lightweight Attention-Guided Surface Defect Detection"),
        ("arxiv_mobilenets_efficient_cnn.pdf", "MobileNets: Efficient CNNs for Mobile Vision Applications"),
        ("arxiv_ssd_single_shot_detector.pdf", "SSD: Single Shot MultiBox Detector"),
    ]

    uploaded_ids = []
    for fname, title in pdf_files:
        fpath = SAMPLE_DIR / fname
        assert fpath.exists(), f"Missing sample PDF: {fpath}"
        res = client.post(
            "/api/papers/upload",
            files={"file": (fname, fpath.read_bytes(), "application/pdf")},
            data={"title": title},
            headers=headers,
        )
        assert res.status_code == 202
        pid = res.json()["paper"]["id"]
        uploaded_ids.append(pid)

        status = "queued"
        for _ in range(120):
            st = client.get(f"/api/papers/{pid}/status", headers=headers).json()
            status = st["processing_status"]
            if status in {"completed", "failed"}:
                break
            time.sleep(0.25)
        assert status == "completed", f"Ingestion failed for {fname}: {st}"

    # Verify Hybrid FAISS + BM25 + Cross-Encoder retrieval returns real page citations
    hits, stats = hybrid_retrieve_and_rerank(
        owner_id=owner,
        paper_ids=[uploaded_ids[1]],  # MobileNets
        query="depthwise separable convolutions width multiplier",
        final_k=4,
    )
    assert len(hits) >= 2
    assert all(h["page_number"] >= 1 for h in hits)
    assert stats["dense_hits"] >= 1

    # Verify Topic Clustering + NetworkX Knowledge Graph on extracted limitations
    lib = client.get("/api/papers", headers=headers).json()["papers"]
    target_papers = [p for p in lib if p["id"] in uploaded_ids]
    statements = []
    for p in target_papers:
        for lim in (p.get("extracted_info") or {}).get("limitations", []):
            statements.append({"paper_id": p["id"], "paper_title": p["title"], "text": lim})
        if not (p.get("extracted_info") or {}).get("limitations"):
            statements.append({"paper_id": p["id"], "paper_title": p["title"], "text": f"Latency vs accuracy trade-off in {p['title']}"})

    topics, assignments, _ = _cluster_topics_bertopic_or_hdbscan(statements)
    assert len(topics) >= 1
    graph = _build_knowledge_graph(target_papers, statements, topics, assignments)
    assert graph["stats"]["node_count"] >= 4
    assert graph["stats"]["edge_count"] >= 3

    # Verify transparent rule-based feasibility scoring
    overall, difficulty, dims, prereqs, reqs = _evaluate_rule_based_scores(
        profile_payload,
        "Distill MobileNetV3 detector on NEU-DET surface defect dataset in PyTorch",
        target_weeks=8,
    )
    assert 0 <= overall <= 100
    assert len(dims) == 5
    assert "recommended_gpu" in reqs

    # Cleanup
    for pid in uploaded_ids:
        assert client.delete(f"/api/papers/{pid}", headers=headers).status_code == 200
