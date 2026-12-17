"""Academic Paper Discovery & Profile-Aware Recommendation Engine.

Integrates real public endpoints:
1. OpenAlex (/works)
2. arXiv (export.arxiv.org/api/query)
3. Semantic Scholar (/graph/v1/paper/search) - subject to rate limits

Never fabricates paper metadata; reports degraded source status explicitly.
"""
from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET
from typing import Any, Optional

import httpx

from backend.config import settings
from backend.schemas import DiscoveredPaper


def _reconstruct_openalex_abstract(inverted_index: Optional[dict[str, list[int]]]) -> Optional[str]:
    if not inverted_index:
        return None
    positions: dict[int, str] = {}
    for word, idxs in inverted_index.items():
        for i in idxs:
            positions[i] = word
    if not positions:
        return None
    max_idx = max(positions.keys())
    return " ".join(positions.get(i, "") for i in range(max_idx + 1)).strip()


def _normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


async def search_openalex(
    query: str, year_from: Optional[int], year_to: Optional[int], open_access_only: bool, limit: int
) -> tuple[list[DiscoveredPaper], str]:
    filters = []
    if year_from:
        filters.append(f"from_publication_date:{year_from}-01-01")
    if year_to:
        filters.append(f"to_publication_date:{year_to}-12-31")
    if open_access_only:
        filters.append("is_oa:true")

    params: dict[str, Any] = {
        "search": query,
        "per-page": limit,
        "mailto": settings.openalex_email,
    }
    if filters:
        params["filter"] = ",".join(filters)

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get("https://api.openalex.org/works", params=params)
        if resp.status_code != 200:
            return [], f"error_http_{resp.status_code}"
        data = resp.json()
        papers: list[DiscoveredPaper] = []
        for w in data.get("results", []):
            title = (w.get("title") or "").strip()
            if not title:
                continue
            oa = w.get("open_access") or {}
            best_loc = w.get("best_oa_location") or {}
            pdf_url = best_loc.get("pdf_url") or oa.get("oa_url")
            if pdf_url and "pdf" not in pdf_url.lower() and "arxiv.org/abs/" in pdf_url:
                pdf_url = pdf_url.replace("/abs/", "/pdf/") + ".pdf"
            doi_raw = w.get("doi")
            doi = doi_raw.replace("https://doi.org/", "") if doi_raw else None
            authors = [
                a.get("author", {}).get("display_name")
                for a in (w.get("authorships") or [])[:8]
                if a.get("author", {}).get("display_name")
            ]
            venue = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
            papers.append(
                DiscoveredPaper(
                    source="openalex",
                    external_id=w.get("id", ""),
                    doi=doi,
                    title=title,
                    abstract=_reconstruct_openalex_abstract(w.get("abstract_inverted_index")),
                    authors=authors,
                    publication_year=w.get("publication_year"),
                    venue=venue,
                    pdf_url=pdf_url if pdf_url and ("pdf" in pdf_url.lower() or "arxiv" in pdf_url.lower()) else None,
                    landing_url=w.get("id"),
                    is_open_access=bool(oa.get("is_oa")),
                    citation_count=w.get("cited_by_count"),
                )
            )
        return papers, "ok"
    except Exception as exc:
        return [], f"unavailable:{type(exc).__name__}"


async def search_arxiv(
    query: str, year_from: Optional[int], year_to: Optional[int], limit: int
) -> tuple[list[DiscoveredPaper], str]:
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": limit,
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get("https://export.arxiv.org/api/query", params=params)
        if resp.status_code != 200:
            return [], f"error_http_{resp.status_code}"

        ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
        root = ET.fromstring(resp.text)
        papers: list[DiscoveredPaper] = []
        for entry in root.findall("atom:entry", ns):
            title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
            if not title:
                continue
            abstract = " ".join((entry.findtext("atom:summary", "", ns) or "").split())
            published = entry.findtext("atom:published", "", ns) or ""
            pub_year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
            if year_from and pub_year and pub_year < year_from:
                continue
            if year_to and pub_year and pub_year > year_to:
                continue

            authors = [
                a.findtext("atom:name", "", ns).strip()
                for a in entry.findall("atom:author", ns)[:8]
                if a.findtext("atom:name", "", ns)
            ]
            entry_id = (entry.findtext("atom:id", "", ns) or "").strip()
            pdf_url = None
            for link in entry.findall("atom:link", ns):
                if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                    pdf_url = link.attrib.get("href")
                    break
            if not pdf_url and "arxiv.org/abs/" in entry_id:
                pdf_url = entry_id.replace("/abs/", "/pdf/") + ".pdf"
            doi_el = entry.find("arxiv:doi", ns)
            doi = doi_el.text.strip() if doi_el is not None and doi_el.text else None

            papers.append(
                DiscoveredPaper(
                    source="arxiv",
                    external_id=entry_id,
                    doi=doi,
                    title=title,
                    abstract=abstract or None,
                    authors=authors,
                    publication_year=pub_year,
                    venue="arXiv",
                    pdf_url=pdf_url,
                    landing_url=entry_id,
                    is_open_access=True,
                    citation_count=None,
                )
            )
        return papers, "ok"
    except Exception as exc:
        return [], f"unavailable:{type(exc).__name__}"


async def search_semantic_scholar(
    query: str, year_from: Optional[int], year_to: Optional[int], open_access_only: bool, limit: int
) -> tuple[list[DiscoveredPaper], str]:
    params: dict[str, Any] = {
        "query": query,
        "limit": limit,
        "fields": "title,abstract,authors,year,venue,externalIds,isOpenAccess,openAccessPdf,citationCount,url",
    }
    if year_from or year_to:
        y1 = str(year_from) if year_from else ""
        y2 = str(year_to) if year_to else ""
        params["year"] = f"{y1}-{y2}"
    headers = {}
    if settings.semantic_scholar_api_key:
        headers["x-api-key"] = settings.semantic_scholar_api_key

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params=params,
                headers=headers,
            )
        if resp.status_code == 429:
            return [], "rate_limited_429_skipped"
        if resp.status_code != 200:
            return [], f"error_http_{resp.status_code}"

        data = resp.json()
        papers: list[DiscoveredPaper] = []
        for item in data.get("data", []):
            is_oa = bool(item.get("isOpenAccess"))
            if open_access_only and not is_oa:
                continue
            title = (item.get("title") or "").strip()
            if not title:
                continue
            ext_ids = item.get("externalIds") or {}
            oa_pdf = (item.get("openAccessPdf") or {}).get("url")
            papers.append(
                DiscoveredPaper(
                    source="semantic_scholar",
                    external_id=item.get("paperId", ""),
                    doi=ext_ids.get("DOI"),
                    title=title,
                    abstract=item.get("abstract"),
                    authors=[a.get("name") for a in (item.get("authors") or [])[:8] if a.get("name")],
                    publication_year=item.get("year"),
                    venue=item.get("venue"),
                    pdf_url=oa_pdf,
                    landing_url=item.get("url"),
                    is_open_access=is_oa,
                    citation_count=item.get("citationCount"),
                )
            )
        return papers, "ok"
    except Exception as exc:
        return [], f"unavailable:{type(exc).__name__}"


def _deduplicate_papers(papers: list[DiscoveredPaper]) -> list[DiscoveredPaper]:
    seen_dois: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[DiscoveredPaper] = []

    # Prefer papers that have abstracts and PDF links
    ordered = sorted(
        papers,
        key=lambda p: (1 if p.pdf_url else 0, 1 if p.abstract else 0, p.citation_count or 0),
        reverse=True,
    )
    for p in ordered:
        doi_norm = p.doi.lower().strip() if p.doi else None
        title_norm = _normalize_title(p.title)
        if doi_norm and doi_norm in seen_dois:
            continue
        if title_norm in seen_titles:
            continue
        if doi_norm:
            seen_dois.add(doi_norm)
        seen_titles.add(title_norm)
        unique.append(p)
    return unique


def rank_papers_for_profile(
    papers: list[DiscoveredPaper], query: str, profile: Optional[dict[str, Any]]
) -> list[DiscoveredPaper]:
    query_terms = set(_normalize_title(query).split())
    interests = set()
    skills = set()
    ml_level = "beginner"
    is_undergrad = True
    has_heavy_gpu = False

    if profile:
        for item in profile.get("research_interests", []):
            interests.update(_normalize_title(item).split())
        for item in profile.get("programming_skills", []):
            skills.update(_normalize_title(item).split())
        ml_text = (profile.get("ml_knowledge") or "").lower()
        if "advanced" in ml_text or "research" in ml_text:
            ml_level = "advanced"
        elif "intermediate" in ml_text:
            ml_level = "intermediate"
        edu = (profile.get("education_level") or "").lower()
        is_undergrad = any(k in edu for k in ["undergrad", "year", "b.tech", "b.s", "bachelor", "student"])
        gpu = (profile.get("gpu_resources") or "").lower()
        has_heavy_gpu = any(k in gpu for k in ["a100", "v100", "rtx 4090", "rtx 3090", "multi-gpu", "cluster"])

    advanced_markers = {
        "foundation model", "diffusion", "3d gaussian", "neural radiance", "multi-node",
        "pretraining", "billion", "self-supervised pretraining", "theoretical convergence",
        "riemannian", "variational inference", "stochastic differential",
    }
    beginner_friendly_markers = {
        "survey", "review", "lightweight", "efficient", "mobilenet", "tiny",
        "benchmark", "tutorial", "empirical", "distillation", "fine-tuning", "edge",
    }

    ranked: list[DiscoveredPaper] = []
    for p in papers:
        text = f"{p.title} {p.abstract or ''}".lower()
        text_tokens = set(_normalize_title(text).split())

        overlap_q = len(query_terms & text_tokens) / max(len(query_terms), 1)
        overlap_int = len(interests & text_tokens) / max(len(interests), 1) if interests else 0.0

        adv_hits = sum(1 for m in advanced_markers if m in text)
        beg_hits = sum(1 for m in beginner_friendly_markers if m in text)

        if adv_hits >= 2 and ml_level == "beginner":
            prereq_label = "Advanced Prerequisites"
        elif beg_hits >= 1 or ml_level == "advanced":
            prereq_label = "Beginner-Friendly" if beg_hits >= 1 else "Moderate Prerequisites"
        else:
            prereq_label = "Moderate Prerequisites"

        score = 50.0 * overlap_q + 20.0 * overlap_int
        fit_reasons: list[str] = []
        if overlap_q > 0.3:
            fit_reasons.append("Strong query term alignment")
        if overlap_int > 0:
            fit_reasons.append("Matches researcher interest keywords")
        if p.pdf_url:
            score += 12.0
            fit_reasons.append("Direct open-access PDF available for RAG ingestion")
        if p.abstract:
            score += 8.0
        if is_undergrad and beg_hits >= 1:
            score += 10.0
            fit_reasons.append("Accessible scope / survey or lightweight architecture")
        if not has_heavy_gpu and "lightweight" in text or "efficient" in text or "edge" in text:
            score += 6.0
            fit_reasons.append("Compute-efficient focus fits constrained GPU budget")
        if adv_hits >= 2 and ml_level == "beginner":
            score -= 8.0
            fit_reasons.append("Heavy mathematical or large-scale pretraining prerequisites")

        if not fit_reasons:
            fit_reasons.append("Relevant topic metadata match")

        p.recommendation_score = round(max(0.0, min(100.0, score)), 1)
        p.prerequisite_match = prereq_label  # type: ignore[assignment]
        p.fit_reasons = fit_reasons[:3]
        ranked.append(p)

    ranked.sort(key=lambda x: x.recommendation_score, reverse=True)
    return ranked


async def discover_papers(
    query: str,
    year_from: Optional[int],
    year_to: Optional[int],
    open_access_only: bool,
    limit_per_source: int,
    profile: Optional[dict[str, Any]],
) -> tuple[list[DiscoveredPaper], dict[str, str]]:
    oa_task = search_openalex(query, year_from, year_to, open_access_only, limit_per_source)
    arxiv_task = search_arxiv(query, year_from, year_to, limit_per_source)
    s2_task = search_semantic_scholar(query, year_from, year_to, open_access_only, limit_per_source)

    (oa_papers, oa_status), (arx_papers, arx_status), (s2_papers, s2_status) = await asyncio.gather(
        oa_task, arxiv_task, s2_task
    )

    combined = _deduplicate_papers(oa_papers + arx_papers + s2_papers)
    ranked = rank_papers_for_profile(combined, query, profile)
    statuses = {
        "openalex": oa_status,
        "arxiv": arx_status,
        "semantic_scholar": s2_status,
    }
    return ranked, statuses
