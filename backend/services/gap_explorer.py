"""Research Gap Explorer — Primary Innovation Module.

Workflow:
1. Extract limitations and future work from selected papers.
2. Identify recurring research themes.
3. Topic modeling via BERTopic + HDBSCAN (with clean small-N clustering guard).
4. Build NetworkX research knowledge graph (Paper -> Topic -> Method -> Dataset -> Limitation).
5. Generate candidate research questions & academic search queries (Gemini).
6. Search OpenAlex, arXiv & Semantic Scholar for existing literature.
7. Compute SentenceTransformer cosine similarity against related abstracts.
8. Verify supporting vs contradictory evidence via NLI.
9. Produce separated 4-tier evidence report (Author Limitations, Observed Patterns,
   Candidate Gaps, Unverified Novelty Claims).
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import networkx as nx
import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.database import db
from backend.schemas import (
    CandidateResearchGap,
    EvidenceStudyMatch,
    GapExploreRequest,
    GapExploreResponse,
)
from backend.services.academic_apis import discover_papers
from backend.services.gemini_client import gemini_client
from backend.services.ml_models import ml_registry
from backend.services.vector_store import hybrid_retrieve_and_rerank

logger = logging.getLogger("researchpilot.gaps")


def _cluster_topics_bertopic_or_hdbscan(
    statements: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[int, int], str]:
    """Runs BERTopic + HDBSCAN when installed & N >= 6; falls back cleanly for small N."""
    texts = [s["text"] for s in statements]
    if len(texts) < 2:
        return ([{"topic_id": 0, "label": "Primary Research Direction", "keywords": [], "count": len(texts)}], {0: 0} if texts else {}, "single_doc")

    embeddings = ml_registry.embed_texts(texts)

    # Try full BERTopic + HDBSCAN when N >= 6
    if len(texts) >= 6:
        try:
            from bertopic import BERTopic
            from hdbscan import HDBSCAN
            from umap import UMAP

            n_neighbors = min(5, len(texts) - 1)
            umap_model = UMAP(n_neighbors=n_neighbors, n_components=min(3, len(texts) - 2), min_dist=0.0, metric="cosine", random_state=42)
            hdbscan_model = HDBSCAN(min_cluster_size=2, metric="euclidean", prediction_data=True)
            topic_model = BERTopic(umap_model=umap_model, hdbscan_model=hdbscan_model, calculate_probabilities=False, verbose=False)
            topics, _ = topic_model.fit_transform(texts, embeddings)
            info = topic_model.get_topic_info()

            out_topics: list[dict[str, Any]] = []
            assign: dict[int, int] = {}
            for idx, tid in enumerate(topics):
                assign[idx] = int(tid)
            for _, row in info.iterrows():
                tid = int(row["Topic"])
                words = [w for w, _ in (topic_model.get_topic(tid) or [])[:5]]
                label = " / ".join(words[:3]) if words else f"Cluster {tid}"
                out_topics.append({"topic_id": tid, "label": label, "keywords": words, "count": int(row["Count"])})
            return out_topics, assign, "BERTopic+HDBSCAN"
        except Exception as exc:
            logger.info("BERTopic/HDBSCAN skipped (%s); using embedding clustering", exc)

    # Embedding-based Agglomerative clustering + TF-IDF top terms for small N (2-5 papers)
    n_clusters = min(3, max(2, len(texts) // 2)) if len(texts) >= 3 else 1
    if n_clusters == 1:
        labels = [0] * len(texts)
    else:
        clustering = AgglomerativeClustering(n_clusters=n_clusters, metric="cosine", linkage="average")
        labels = clustering.fit_predict(embeddings).tolist()

    tfidf = TfidfVectorizer(stop_words="english", max_features=30)
    try:
        mat = tfidf.fit_transform(texts).toarray()
        vocab = tfidf.get_feature_names_out()
    except Exception:
        mat = np.zeros((len(texts), 0))
        vocab = np.array([])

    out_topics = []
    assign = {i: int(lbl) for i, lbl in enumerate(labels)}
    for tid in sorted(set(labels)):
        idxs = [i for i, l in enumerate(labels) if l == tid]
        if len(vocab) > 0:
            mean_vec = mat[idxs].mean(axis=0)
            top_indices = np.argsort(-mean_vec)[:4]
            kws = [str(vocab[j]) for j in top_indices if mean_vec[j] > 0]
        else:
            kws = []
        label = " / ".join(kws[:3]).title() if kws else f"Theme Cluster {tid + 1}"
        out_topics.append({"topic_id": int(tid), "label": label, "keywords": kws, "count": len(idxs)})

    return out_topics, assign, "MiniLM-Embeddings+Agglomerative (small-N guard)"


def _build_knowledge_graph(
    papers: list[dict[str, Any]],
    limitation_items: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    assignments: dict[int, int],
) -> dict[str, Any]:
    G = nx.Graph()

    for p in papers:
        p_node = f"paper:{p['id']}"
        short_title = p["title"][:42] + ("..." if len(p["title"]) > 42 else "")
        G.add_node(p_node, label=short_title, node_type="paper", paper_id=p["id"])

        ext = p.get("extracted_info") or {}
        for m in (ext.get("models") or [])[:4] + (ext.get("methods") or [])[:3]:
            m_node = f"method:{m.lower()}"
            G.add_node(m_node, label=m, node_type="method")
            G.add_edge(p_node, m_node, relation="uses_method")

        for d in (ext.get("datasets") or [])[:4]:
            d_node = f"dataset:{d.lower()}"
            G.add_node(d_node, label=d, node_type="dataset")
            G.add_edge(p_node, d_node, relation="evaluates_on")

    topic_map = {t["topic_id"]: t for t in topics}
    for t in topics:
        t_node = f"topic:{t['topic_id']}"
        G.add_node(t_node, label=t["label"], node_type="topic")

    for idx, item in enumerate(limitation_items[:12]):
        lim_text = re.sub(r"^\[p\.\d+\]\s*", "", item["text"])
        lim_label = lim_text[:52] + ("..." if len(lim_text) > 52 else "")
        l_node = f"lim:{idx}"
        G.add_node(l_node, label=lim_label, node_type="limitation", paper_id=item["paper_id"])
        G.add_edge(f"paper:{item['paper_id']}", l_node, relation="reports_limitation")
        tid = assignments.get(idx)
        if tid is not None and tid in topic_map:
            G.add_edge(l_node, f"topic:{tid}", relation="belongs_to_theme")
            G.add_edge(f"paper:{item['paper_id']}", f"topic:{tid}", relation="contributes_to")

    nodes = [
        {"id": nid, **attrs}
        for nid, attrs in G.nodes(data=True)
    ]
    edges = [
        {"source": u, "target": v, "relation": attrs.get("relation", "related")}
        for u, v, attrs in G.edges(data=True)
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "stats": {"node_count": G.number_of_nodes(), "edge_count": G.number_of_edges()},
    }


async def explore_research_gaps(owner_id: str, req: GapExploreRequest) -> GapExploreResponse:
    papers: list[dict[str, Any]] = []
    for pid in req.paper_ids:
        p = db.get_paper(pid, owner_id)
        if not p:
            raise KeyError(f"Paper '{pid}' not found.")
        papers.append(p)

    # 1. Extract author-acknowledged limitations & future work from extracted info + FAISS
    author_limitations: list[dict[str, Any]] = []
    statement_pool: list[dict[str, Any]] = []

    for p in papers:
        pid = p["id"]
        ext = p.get("extracted_info") or {}
        for lim in ext.get("limitations") or []:
            author_limitations.append({"paper_id": pid, "paper_title": p["title"], "kind": "limitation", "text": lim})
            statement_pool.append({"paper_id": pid, "paper_title": p["title"], "text": lim})
        for fw in ext.get("future_work") or []:
            author_limitations.append({"paper_id": pid, "paper_title": p["title"], "kind": "future_work", "text": fw})
            statement_pool.append({"paper_id": pid, "paper_title": p["title"], "text": fw})

        hits, _ = hybrid_retrieve_and_rerank(
            owner_id=owner_id,
            paper_ids=[pid],
            query="limitations failure cases computational bottleneck future work",
            dense_k=5,
            bm25_k=5,
            final_k=2,
        )
        for h in hits:
            snippet = f"[p.{h['page_number']}] {h['text'][:320]}"
            statement_pool.append({"paper_id": pid, "paper_title": p["title"], "text": snippet})
            if not (ext.get("limitations") or ext.get("future_work")):
                author_limitations.append({"paper_id": pid, "paper_title": p["title"], "kind": "retrieved_passage", "text": snippet})

    # 2-3. Topic modeling + clustering
    topics, assignments, clustering_method = _cluster_topics_bertopic_or_hdbscan(statement_pool)

    # 4. NetworkX Research Knowledge Graph
    knowledge_graph = _build_knowledge_graph(papers, statement_pool, topics, assignments)

    # 5. Gemini identifies recurring patterns + candidate research questions + academic search queries
    paper_digest = "\n\n".join(
        f"Paper: {p['title']} ({p.get('publication_year')})\n"
        f"Models: {(p.get('extracted_info') or {}).get('models', [])}\n"
        f"Datasets: {(p.get('extracted_info') or {}).get('datasets', [])}\n"
        f"Limitations/Future Work: {[x['text'] for x in author_limitations if x['paper_id'] == p['id']][:5]}"
        for p in papers
    )

    prompt = f"""Analyze these selected papers and clustered limitation themes to propose verifiable candidate research directions.
Focus Topic (if specified): {req.focus_topic or "General synthesis of selected papers"}
Topic Clusters ({clustering_method}): {topics}

{paper_digest}

Return strict JSON:
{{
  "observed_research_patterns": [
    {{
      "pattern": "Concrete pattern observed across >=2 papers (e.g., shared dataset bias or compute bottleneck)",
      "supporting_paper_titles": ["..."]
    }}
  ],
  "candidate_questions": [
    {{
      "question": "Specific, testable candidate research question",
      "search_query": "concise 4-7 word academic search query for OpenAlex/arXiv",
      "rationale": "Why this emerges from the extracted limitations and patterns"
    }}
  ],
  "unverified_novelty_claims": [
    "Explicit warning about any gap hypothesis that cannot be declared novel without broader systematic review"
  ]
}}"""

    llm_data = await gemini_client.generate_json(
        prompt=prompt,
        system_instruction=(
            "You are a rigorous scientific methodology advisor. NEVER claim a research gap is definitively novel "
            "prior to literature verification. Propose 3 focused, realistic candidate research questions."
        ),
    )

    observed_patterns = llm_data.get("observed_research_patterns") or []
    raw_candidates = (llm_data.get("candidate_questions") or [])[:3]
    unverified_claims = [str(c) for c in (llm_data.get("unverified_novelty_claims") or [])]

    # 6-8. Search live academic literature & compare via Cosine Similarity + NLI
    profile = db.get_profile(owner_id)
    literature_statuses: dict[str, str] = {}
    verified_candidates: list[CandidateResearchGap] = []

    for cand in raw_candidates:
        q_text = str(cand.get("question") or "").strip()
        search_q = str(cand.get("search_query") or q_text[:80]).strip()
        rationale = str(cand.get("rationale") or "").strip()
        if not q_text:
            continue

        related_papers, statuses = await discover_papers(
            query=search_q,
            year_from=2019,
            year_to=None,
            open_access_only=False,
            limit_per_source=4,
            profile=profile,
        )
        for src, st in statuses.items():
            literature_statuses[src] = st

        with_abs = [rp for rp in related_papers if rp.abstract or rp.title][:8]
        supporting: list[EvidenceStudyMatch] = []
        contradictory: list[EvidenceStudyMatch] = []
        related_neutral: list[EvidenceStudyMatch] = []
        max_sim = 0.0

        if with_abs:
            q_vec = ml_registry.embed_texts([q_text])[0]
            rel_texts = [f"{rp.title}. {rp.abstract or ''}" for rp in with_abs]
            rel_vecs = ml_registry.embed_texts(rel_texts)

            for rp, r_vec, r_text in zip(with_abs, rel_vecs, rel_texts):
                cos_sim = round(float(np.dot(q_vec, r_vec)), 4)
                max_sim = max(max_sim, cos_sim)
                nli_label, nli_score = ml_registry.verify_nli(r_text[:900], q_text)

                if nli_label == "entailment":
                    stance = "supporting"
                elif nli_label == "contradiction":
                    stance = "contradictory"
                else:
                    stance = "related_neutral"

                match = EvidenceStudyMatch(
                    title=rp.title,
                    source=rp.source,
                    publication_year=rp.publication_year,
                    doi=rp.doi,
                    pdf_url=rp.pdf_url,
                    cosine_similarity=cos_sim,
                    nli_stance=stance,
                    nli_score=nli_score,
                    snippet=(rp.abstract or rp.title)[:260],
                )
                if stance == "supporting":
                    supporting.append(match)
                elif stance == "contradictory":
                    contradictory.append(match)
                else:
                    related_neutral.append(match)

        # Conservative novelty classification: NEVER claim novel without literature check
        if not with_abs:
            novelty_status = "needs_further_verification"
            unverified_claims.append(
                f"'{q_text}' could not be checked against external abstracts (API unavailable or empty results); novelty remains unverified."
            )
        elif max_sim >= 0.72 or len(contradictory) > 0:
            novelty_status = "partially_explored"
            unverified_claims.append(
                f"'{q_text}' shows high semantic overlap (max cosine={max_sim:.2f}) with existing literature; refine scope before claiming novelty."
            )
        else:
            novelty_status = "literature_supported_gap"

        verified_candidates.append(
            CandidateResearchGap(
                question=q_text,
                search_query=search_q,
                rationale=rationale,
                novelty_assessment=novelty_status,  # type: ignore[arg-type]
                max_literature_similarity=round(max_sim, 4),
                supporting_studies=supporting[:4],
                contradictory_studies=contradictory[:4],
                related_studies=related_neutral[:4],
            )
        )

    narrative_prompt = f"""Write a concise, evidence-based research exploration summary (max 180 words) based ONLY on these verified outputs:
- Author-acknowledged limitations count: {len(author_limitations)}
- Topic clustering method: {clustering_method}, topics: {[t['label'] for t in topics]}
- Candidate gaps evaluated against live academic APIs: {[c.model_dump() for c in verified_candidates]}
Clearly emphasize what is directly supported by the papers vs what remains an unverified novelty hypothesis."""

    narrative_summary = await gemini_client.generate_text(
        prompt=narrative_prompt,
        system_instruction="Be scientifically conservative. Distinguish retrieved evidence from unverified novelty claims.",
    )

    resp = GapExploreResponse(
        author_acknowledged_limitations=author_limitations[:15],
        observed_research_patterns=observed_patterns,
        candidate_research_gaps=verified_candidates,
        unverified_novelty_claims=list(dict.fromkeys(unverified_claims)),
        topics=topics,
        knowledge_graph=knowledge_graph,
        literature_search_statuses=literature_statuses,
        narrative_summary=narrative_summary,
    )
    db.save_report(
        owner_id,
        "gap_exploration",
        req.paper_ids,
        req.model_dump(),
        resp.model_dump(),
    )
    return resp
