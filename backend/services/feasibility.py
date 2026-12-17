"""Research Feasibility Assessment — Transparent Rule-Based Scoring + Gemini Explanation."""
from __future__ import annotations

from typing import Any

from backend.database import db
from backend.schemas import (
    FeasibilityDimensionScore,
    FeasibilityRequest,
    FeasibilityResponse,
)
from backend.services.gemini_client import gemini_client
from backend.services.vector_store import hybrid_retrieve_and_rerank


def _level_to_score(text: str) -> int:
    t = (text or "").lower()
    if any(k in t for k in ["advanced", "expert", "strong", "published", "graduate"]):
        return 90
    if any(k in t for k in ["intermediate", "solid", "moderate", "comfortable"]):
        return 68
    if any(k in t for k in ["beginner-intermediate", "basic-intermediate", "some"]):
        return 52
    return 38


def _compute_tier(gpu_text: str) -> tuple[int, str]:
    g = (gpu_text or "").lower()
    if any(k in g for k in ["a100", "h100", "v100", "multi-gpu", "cluster", "rtx 4090", "rtx 3090"]):
        return 92, "High-VRAM GPU Cluster"
    if any(k in g for k in ["rtx", "t4", "p100", "colab pro", "kaggle", "16gb", "12gb", "8gb"]):
        return 66, "Single Mid-Tier GPU (8-16GB VRAM)"
    if "colab" in g or "free" in g:
        return 54, "Free Cloud GPU (Colab T4, session limits)"
    return 28, "CPU-Only / Integrated Graphics"


def _evaluate_rule_based_scores(
    profile: dict[str, Any],
    idea_text: str,
    target_weeks: int,
) -> tuple[int, str, list[FeasibilityDimensionScore], list[str], dict[str, Any]]:
    idea_low = idea_text.lower()
    skills_str = " ".join(profile.get("programming_skills") or []).lower()

    # 1. Knowledge & Prerequisites (weight 0.25)
    ml_score = _level_to_score(profile.get("ml_knowledge", ""))
    math_score = _level_to_score(profile.get("math_knowledge", ""))
    py_bonus = 12 if "python" in skills_str else 0
    framework_bonus = 10 if any(f in skills_str for f in ["pytorch", "tensorflow", "jax", "keras"]) else 0

    heavy_topics = {
        "diffusion": ("Denoising Diffusion Probabilistic Models & SDEs", 22),
        "3d": ("3D Geometry / Multi-view Projection Math", 18),
        "transformer": ("Self-Attention & Transformer Optimization", 10),
        "distillation": ("Teacher-Student Logit/Feature Alignment", 8),
        "quantization": ("INT8/FP16 Quantization-Aware Training", 10),
        "reinforcement": ("Policy Gradient / RL Optimization", 18),
    }
    missing_prereqs: list[str] = []
    penalty = 0
    for kw, (prereq_label, pen) in heavy_topics.items():
        if kw in idea_low and ml_score < 75:
            missing_prereqs.append(prereq_label)
            penalty += pen
    if "pytorch" not in skills_str and "tensorflow" not in skills_str:
        missing_prereqs.append("Deep Learning Framework Fluency (PyTorch training loops & DataLoaders)")

    know_score = max(15, min(98, int((ml_score * 0.55 + math_score * 0.45) + py_bonus + framework_bonus - penalty)))

    # 2. Compute & GPU Fit (weight 0.25)
    gpu_score, gpu_tier = _compute_tier(profile.get("gpu_resources", ""))
    heavy_compute = any(k in idea_low for k in ["pretrain", "imagenet", "video", "3d", "diffusion", "billion", "foundation"])
    efficient_compute = any(k in idea_low for k in ["lightweight", "mobilenet", "tiny", "distill", "prun", "quantiz", "lora", "edge", "neu-det", "cifar"])

    if heavy_compute and gpu_score < 80:
        compute_score = max(15, gpu_score - 30)
        missing_prereqs.append("High-VRAM GPU access (idea mentions large-scale training/datasets)")
    elif efficient_compute:
        compute_score = min(95, gpu_score + 18)
    else:
        compute_score = gpu_score

    # 3. Dataset Availability (weight 0.15)
    public_datasets = ["coco", "cifar", "mnist", "voc", "neu-det", "kitti", "imagenet", "cityscapes", "roboflow", "huggingface"]
    if any(ds in idea_low for ds in public_datasets):
        dataset_score = 88
        dataset_basis = "References publicly benchmarked dataset; verify subset size for Colab/local disk."
    elif any(k in idea_low for k in ["collect", "clinical", "proprietary", "custom dataset", "annotate"]):
        dataset_score = 42
        dataset_basis = "Requires custom data collection/annotation, adding significant timeline risk."
        missing_prereqs.append("Curated & labeled dataset acquisition plan")
    else:
        dataset_score = 68
        dataset_basis = "No specific public benchmark named; assumes public CV dataset selection."

    # 4. Implementation Complexity (weight 0.20)
    complexity_penalty = 0
    if "from scratch" in idea_low or "custom cuda" in idea_low:
        complexity_penalty += 22
    if "multi-modal" in idea_low or "generative" in idea_low:
        complexity_penalty += 12
    if any(k in idea_low for k in ["fine-tun", "benchmark", "ablation", "baseline", "distill"]):
        complexity_penalty -= 8
    impl_score = max(20, min(92, 74 - complexity_penalty + (8 if framework_bonus > 0 else 0)))

    # 5. Weekly Time Budget (weight 0.15)
    weekly_hours = int(profile.get("weekly_hours", 8))
    total_hours = weekly_hours * target_weeks
    if total_hours >= 100:
        time_score = 88
    elif total_hours >= 60:
        time_score = 72
    elif total_hours >= 35:
        time_score = 54
    else:
        time_score = 34
        missing_prereqs.append(f"Tight time budget ({total_hours} total hours over {target_weeks} weeks)")

    dimensions = [
        FeasibilityDimensionScore(
            dimension="Prerequisite & Knowledge Fit",
            score=know_score,
            weight=0.25,
            rule_basis=f"ML={profile.get('ml_knowledge')}, Math={profile.get('math_knowledge')}, Skills={profile.get('programming_skills')}",
        ),
        FeasibilityDimensionScore(
            dimension="Compute & GPU Alignment",
            score=compute_score,
            weight=0.25,
            rule_basis=f"Detected tier: {gpu_tier} ({profile.get('gpu_resources')})",
        ),
        FeasibilityDimensionScore(
            dimension="Dataset Availability",
            score=dataset_score,
            weight=0.15,
            rule_basis=dataset_basis,
        ),
        FeasibilityDimensionScore(
            dimension="Implementation Complexity",
            score=impl_score,
            weight=0.20,
            rule_basis="Evaluated architectural novelty, custom kernel/loss signals, and framework readiness.",
        ),
        FeasibilityDimensionScore(
            dimension="Time Budget Adequacy",
            score=time_score,
            weight=0.15,
            rule_basis=f"{weekly_hours} hrs/week x {target_weeks} weeks = {total_hours} total research hours.",
        ),
    ]

    overall = round(sum(d.score * d.weight for d in dimensions))
    if overall >= 78:
        difficulty = "Low-Moderate Difficulty — Ready for Independent Execution"
    elif overall >= 58:
        difficulty = "Moderate Difficulty — Achievable with Guided Scoping"
    elif overall >= 40:
        difficulty = "High Difficulty — Requires Smaller Experimental Scope"
    else:
        difficulty = "Very High Difficulty — Strongly Recommend Prerequisite Prep & Toy Baseline"

    resource_reqs = {
        "recommended_gpu": "1x T4 (16GB) / RTX 3060 (12GB)" if not heavy_compute else "1x A100 (40GB+) or multi-GPU",
        "estimated_total_hours": max(50, int(120 - impl_score * 0.5)),
        "student_available_hours": total_hours,
        "recommended_frameworks": ["PyTorch", "timm / torchvision", "Weights & Biases or TensorBoard"],
    }
    return overall, difficulty, dimensions, list(dict.fromkeys(missing_prereqs)), resource_reqs


async def assess_feasibility(owner_id: str, req: FeasibilityRequest) -> FeasibilityResponse:
    profile = db.get_profile(owner_id)
    if not profile:
        raise ValueError(
            "Researcher profile not found. Please create your Researcher Profile before running feasibility assessment."
        )

    paper_context = ""
    if req.paper_ids:
        hits, _ = hybrid_retrieve_and_rerank(
            owner_id=owner_id,
            paper_ids=req.paper_ids,
            query=f"{req.idea_title} {req.idea_description} dataset hardware training",
            dense_k=6,
            bm25_k=6,
            final_k=4,
        )
        if hits:
            paper_context = "\n".join(
                f"[p.{h['page_number']} | {h['section_name']}] {h['text'][:350]}" for h in hits
            )

    overall, difficulty, dimensions, missing_prereqs, resource_reqs = _evaluate_rule_based_scores(
        profile, f"{req.idea_title} {req.idea_description}", req.target_weeks
    )

    prompt = f"""Explain this deterministic rule-based research feasibility assessment to an undergraduate student and suggest realistic next steps.

Student Profile:
- Education: {profile['education_level']}
- Background: {profile['academic_background']}
- Skills: {profile['programming_skills']}
- Math: {profile['math_knowledge']}
- ML: {profile['ml_knowledge']}
- Weekly Hours: {profile['weekly_hours']} hrs/wk over {req.target_weeks} weeks
- GPU: {profile['gpu_resources']}

Candidate Research Idea:
Title: {req.idea_title}
Description: {req.idea_description}

Rule-Based Scores (authoritative — do not contradict these numbers):
- Overall Score: {overall}/100 ({difficulty})
- Breakdown: {[d.model_dump() for d in dimensions]}
- Rule-flagged missing prerequisites: {missing_prereqs}
{f"Referenced Paper Context:{chr(10)}{paper_context}" if paper_context else ""}

Return strict JSON:
{{
  "additional_prerequisites": ["1-2 concrete technical prerequisites specific to this idea"],
  "smaller_alternatives": [
    {{
      "title": "Scoped MVP / Toy Experiment",
      "description": "How to validate the core hypothesis on a smaller dataset/backbone within {profile['gpu_resources']}"
    }}
  ],
  "recommended_learning_steps": [
    "Step 1 (Week 1): ...",
    "Step 2 (Week 2-3): ..."
  ],
  "llm_explanation": "Clear, honest, encouraging 3-4 sentence explanation referencing the exact rule scores and GPU/time constraints."
}}"""

    llm_data = await gemini_client.generate_json(
        prompt=prompt,
        system_instruction="Be realistic about undergraduate compute and time constraints. Never inflate feasibility.",
    )

    combined_prereqs = list(
        dict.fromkeys(missing_prereqs + [str(x) for x in (llm_data.get("additional_prerequisites") or [])])
    )
    alternatives = [
        {"title": str(a.get("title", "")), "description": str(a.get("description", ""))}
        for a in (llm_data.get("smaller_alternatives") or [])[:3]
    ]
    steps = [str(s) for s in (llm_data.get("recommended_learning_steps") or [])[:6]]

    resp = FeasibilityResponse(
        idea_title=req.idea_title,
        overall_score=overall,
        difficulty_classification=difficulty,
        dimension_scores=dimensions,
        missing_prerequisites=combined_prereqs,
        resource_requirements=resource_reqs,
        smaller_alternatives=alternatives,
        recommended_learning_steps=steps,
        llm_explanation=str(llm_data.get("llm_explanation") or ""),
    )
    db.save_report(
        owner_id,
        "feasibility",
        req.paper_ids,
        req.model_dump(),
        resp.model_dump(),
    )
    return resp
