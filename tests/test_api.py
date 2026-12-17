"""Automated API and Pipeline Verification Tests for ResearchPilot."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient
from fpdf import FPDF

from backend.main import app

client = TestClient(app)


def _make_test_pdf(title: str, limitation: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, title)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        6,
        (
            "Abstract\nWe investigate lightweight Computer Vision object detection on edge GPUs using "
            "MobileNetV3 and knowledge distillation on COCO and NEU-DET.\n\n"
            "1. Methodology\nOur student network uses depthwise separable convolutions and focal loss.\n\n"
        ),
    )
    pdf.add_page()
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        6,
        (
            "2. Experiments and Results\nMeasured mAP@0.5 of 74.2% at 62 FPS on an NVIDIA T4 GPU.\n\n"
            f"3. Limitations and Future Work\n{limitation}\n"
            "In future work, we plan to explore quantization-aware training on broader benchmarks."
        ),
    )
    return bytes(pdf.output())


def test_health_and_profile_lifecycle():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    headers = {"X-User-Id": "pytest-student-1"}
    payload = {
        "full_name": "Test CV Student",
        "education_level": "2nd Year Undergraduate",
        "academic_background": "Linear Algebra, Data Structures, Intro Python",
        "programming_skills": ["Python", "PyTorch"],
        "math_knowledge": "Intermediate",
        "ml_knowledge": "Beginner-Intermediate",
        "research_interests": ["Computer Vision", "Object Detection"],
        "weekly_hours": 10,
        "gpu_resources": "Google Colab Free (T4 16GB)",
    }
    post_res = client.post("/api/profile", json=payload, headers=headers)
    assert post_res.status_code == 200
    assert post_res.json()["profile"]["owner_id"] == "pytest-student-1"

    get_res = client.get("/api/profile", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["profile"]["weekly_hours"] == 10


def test_upload_validation_owner_isolation_and_ingestion():
    h1 = {"X-User-Id": "pytest-owner-a"}
    h2 = {"X-User-Id": "pytest-owner-b"}

    # Invalid file rejected
    bad = client.post(
        "/api/papers/upload",
        files={"file": ("not_a_pdf.txt", b"hello world", "text/plain")},
        headers=h1,
    )
    assert bad.status_code == 400

    # Valid PDF uploaded & processed
    pdf_bytes = _make_test_pdf(
        "Edge Object Detection via Distillation",
        "A key limitation is sensitivity to motion blur and small training datasets.",
    )
    up = client.post(
        "/api/papers/upload",
        files={"file": ("edge_det.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Edge Object Detection via Distillation", "publication_year": "2024"},
        headers=h1,
    )
    assert up.status_code == 202
    paper_id = up.json()["paper"]["id"]

    # Poll until background processing completes
    status = "queued"
    for _ in range(30):
        st = client.get(f"/api/papers/{paper_id}/status", headers=h1)
        assert st.status_code == 200
        status = st.json()["processing_status"]
        if status in {"completed", "failed"}:
            break
        time.sleep(0.25)

    assert status == "completed"
    detail = client.get(f"/api/papers/{paper_id}", headers=h1)
    assert detail.status_code == 200
    assert detail.json()["paper"]["page_count"] == 2
    assert detail.json()["chunk_count"] >= 2

    # Owner isolation: owner B cannot access or delete owner A's paper
    assert client.get(f"/api/papers/{paper_id}", headers=h2).status_code == 404
    assert client.delete(f"/api/papers/{paper_id}", headers=h2).status_code == 404

    # Cleanup by owner A
    del_res = client.delete(f"/api/papers/{paper_id}", headers=h1)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


def test_rule_based_feasibility_and_gemini_key_enforcement():
    headers = {"X-User-Id": "pytest-student-1"}
    # Ensure profile exists
    client.post(
        "/api/profile",
        json={
            "full_name": "Test CV Student",
            "education_level": "2nd Year Undergraduate",
            "academic_background": "Linear Algebra, Intro Python",
            "programming_skills": ["Python", "PyTorch"],
            "math_knowledge": "Intermediate",
            "ml_knowledge": "Beginner-Intermediate",
            "research_interests": ["Computer Vision"],
            "weekly_hours": 10,
            "gpu_resources": "Google Colab Free (T4 16GB)",
        },
        headers=headers,
    )

    from backend.config import settings

    if not settings.gemini_api_key:
        # When GEMINI_API_KEY is unset, API must fail explicitly (503) without fabricating output
        res = client.post(
            "/api/feasibility",
            json={
                "idea_title": "Lightweight Defect Detection",
                "idea_description": "Train MobileNetV3 distillation on NEU-DET in PyTorch.",
                "target_weeks": 8,
            },
            headers=headers,
        )
        assert res.status_code == 503
        assert res.json()["code"] == "GEMINI_KEY_MISSING"
