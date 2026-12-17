import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Network, Loader2, ArrowRight, AlertTriangle, CheckCircle2, XCircle } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

const NODE_COLORS = {
  paper: '#18181B',
  topic: '#9A3412',
  method: '#1E3A8A',
  dataset: '#166534',
  limitation: '#B45309',
};

function KnowledgeGraphView({ graph }) {
  const [hovered, setHovered] = useState(null);

  const layout = useMemo(() => {
    const nodes = graph?.nodes || [];
    const edges = graph?.edges || [];
    const groups = ['paper', 'topic', 'method', 'dataset', 'limitation'];
    const pos = {};
    const width = 880;
    const height = 430;

    groups.forEach((gType, colIdx) => {
      const colNodes = nodes.filter((n) => n.node_type === gType);
      const x = 90 + colIdx * 175;
      colNodes.forEach((n, rowIdx) => {
        const step = height / Math.max(colNodes.length + 1, 2);
        pos[n.id] = { x, y: step * (rowIdx + 1), ...n };
      });
    });

    return { pos, edges, width, height };
  }, [graph]);

  if (!graph?.nodes?.length) return null;

  return (
    <div className="rounded-lg border border-[#E4E0D8] bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-editorial text-lg font-semibold">
          Research Knowledge Graph (NetworkX)
        </h3>
        <div className="flex flex-wrap gap-3 text-[11px]">
          {Object.entries(NODE_COLORS).map(([k, color]) => (
            <span key={k} className="inline-flex items-center gap-1.5 capitalize">
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
              {k}
            </span>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto border border-[#F4F1EA] rounded bg-[#FAF8F5]">
        <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className="w-full min-w-[720px] h-[380px]">
          {layout.edges.map((e, i) => {
            const u = layout.pos[e.source];
            const v = layout.pos[e.target];
            if (!u || !v) return null;
            const active = hovered && (hovered.id === e.source || hovered.id === e.target);
            return (
              <line
                key={i}
                x1={u.x}
                y1={u.y}
                x2={v.x}
                y2={v.y}
                stroke={active ? '#9A3412' : '#D6D1C7'}
                strokeWidth={active ? 2 : 1}
                strokeOpacity={active ? 0.95 : 0.7}
              />
            );
          })}
          {Object.values(layout.pos).map((n) => (
            <g
              key={n.id}
              onMouseEnter={() => setHovered(n)}
              onMouseLeave={() => setHovered(null)}
              className="cursor-pointer"
            >
              <circle
                cx={n.x}
                cy={n.y}
                r={n.node_type === 'paper' ? 11 : 8}
                fill={NODE_COLORS[n.node_type] || '#52525B'}
                stroke="#FAF8F5"
                strokeWidth="2"
              />
              <text
                x={n.x + 12}
                y={n.y + 4}
                fontSize="10"
                fill="#18181B"
                className="select-none"
              >
                {n.label.length > 24 ? `${n.label.slice(0, 24)}…` : n.label}
              </text>
            </g>
          ))}
        </svg>
      </div>

      {hovered && (
        <div className="text-xs px-3 py-2 rounded bg-[#F4F1EA] border border-[#E4E0D8]">
          <strong className="uppercase font-mono-code text-[10px] mr-2">{hovered.node_type}:</strong>
          {hovered.label}
        </div>
      )}
    </div>
  );
}

export default function GapExplorerPage() {
  const navigate = useNavigate();
  const [papers, setPapers] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [focusTopic, setFocusTopic] = useState('lightweight object detection and edge vision');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/papers').then((res) => {
      const ready = (res.data.papers || []).filter(
        (p) => p.processing_status === 'completed' || p.processing_status === 'metadata_only'
      );
      setPapers(ready);
      if (ready.length >= 2) {
        setSelectedIds(ready.slice(0, Math.min(4, ready.length)).map((p) => p.id));
      }
    });
  }, []);

  const togglePaper = (id) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleExplore = async () => {
    if (selectedIds.length < 2) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.post('/api/gaps/explore', {
        paper_ids: selectedIds,
        focus_topic: focusTopic,
      });
      setResult(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const sendToFeasibility = (gap) => {
    navigate('/feasibility', {
      state: {
        idea_title: gap.question,
        idea_description: `${gap.rationale} (Search query: ${gap.search_query})`,
        paper_ids: selectedIds,
      },
    });
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-[#E4E0D8] pb-4">
        <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
          Module F • BERTopic + HDBSCAN + NetworkX + Live Literature & NLI Verification
        </p>
        <h2 className="font-editorial text-3xl font-semibold">Research Gap Explorer</h2>
        <p className="text-sm text-[#52525B] mt-1">
          Clusters paper limitations, builds a research knowledge graph, drafts candidate questions, and verifies them against live OpenAlex/arXiv/Semantic Scholar studies.
        </p>
      </header>

      <section className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-end">
          <div className="md:col-span-8">
            <label className="block text-xs font-medium mb-1">Focus Research Theme (optional)</label>
            <input
              value={focusTopic}
              onChange={(e) => setFocusTopic(e.target.value)}
              className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm"
              placeholder="e.g., efficient vision models on constrained edge GPUs"
            />
          </div>
          <div className="md:col-span-4 flex justify-end">
            <button
              type="button"
              disabled={loading || selectedIds.length < 2}
              onClick={handleExplore}
              className="w-full md:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium disabled:opacity-50 cursor-pointer"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Network className="w-4 h-4" />}
              {loading ? 'Analyzing Literature & Gaps...' : `Explore Gaps (${selectedIds.length} papers)`}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {papers.map((p) => (
            <label
              key={p.id}
              className={`flex items-center gap-2 p-2.5 rounded border text-xs cursor-pointer ${
                selectedIds.includes(p.id) ? 'border-[#18181B] bg-[#FAF8F5]' : 'border-[#E4E0D8]'
              }`}
            >
              <input
                type="checkbox"
                checked={selectedIds.includes(p.id)}
                onChange={() => togglePaper(p.id)}
              />
              <span className="truncate font-medium">{p.title}</span>
            </label>
          ))}
        </div>
      </section>

      {error && (
        <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800">{error}</div>
      )}

      {result && (
        <div className="space-y-6">
          {/* Narrative + Literature API status */}
          <div className="rounded-lg border border-[#E4E0D8] bg-[#F4F1EA] p-5 space-y-2">
            <div className="text-[11px] font-mono-code uppercase tracking-wider text-[#9A3412]">
              Evidence-Based Exploration Report
            </div>
            <p className="text-sm leading-relaxed">{result.narrative_summary}</p>
          </div>

          {/* Interactive Knowledge Graph */}
          <KnowledgeGraphView graph={result.knowledge_graph} />

          {/* Epistemic Tier 1 & 2 */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2.5">
              <h3 className="font-editorial text-lg font-semibold">
                1. Author-Acknowledged Limitations
              </h3>
              <ul className="space-y-2 text-xs text-[#3F3F46]">
                {result.author_acknowledged_limitations.slice(0, 6).map((item, i) => (
                  <li key={i} className="p-2.5 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                    <span className="font-semibold text-[#18181B] block mb-0.5">{item.paper_title}</span>
                    {item.text}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2.5">
              <h3 className="font-editorial text-lg font-semibold">
                2. Observed Research Patterns & Topic Clusters
              </h3>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {result.topics.map((t) => (
                  <span
                    key={t.topic_id}
                    className="text-[11px] px-2 py-0.5 rounded bg-[#EFF6FF] border border-[#BFDBFE] text-[#1E3A8A] font-mono-code"
                  >
                    {t.label} ({t.count})
                  </span>
                ))}
              </div>
              <ul className="space-y-2 text-xs text-[#3F3F46]">
                {result.observed_research_patterns.map((pat, i) => (
                  <li key={i} className="p-2.5 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                    {pat.pattern}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {/* Epistemic Tier 3: Candidate Research Gaps + Evidence */}
          <div className="space-y-4">
            <h3 className="font-editorial text-xl font-semibold">
              3. Candidate Research Gaps (Literature & NLI Verified)
            </h3>
            {result.candidate_research_gaps.map((gap, idx) => (
              <div key={idx} className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono-code">
                      <span className="px-2 py-0.5 rounded bg-[#F4F1EA] border border-[#E4E0D8]">
                        {gap.novelty_assessment}
                      </span>
                      <span>Max Cosine Sim: {gap.max_literature_similarity}</span>
                      <span>Query: “{gap.search_query}”</span>
                    </div>
                    <h4 className="font-editorial text-lg font-semibold">{gap.question}</h4>
                    <p className="text-xs text-[#52525B]">{gap.rationale}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => sendToFeasibility(gap)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#18181B] text-[#FAF8F5] text-xs font-medium cursor-pointer shrink-0"
                  >
                    Assess Feasibility <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-[#F4F1EA] text-xs">
                  <div className="space-y-1.5">
                    <div className="font-semibold text-[#166534] flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Supporting Evidence ({gap.supporting_studies.length})
                    </div>
                    {gap.supporting_studies.length === 0 ? (
                      <p className="text-[#71717A]">No direct supporting abstracts matched.</p>
                    ) : (
                      gap.supporting_studies.map((st, sIdx) => (
                        <div key={sIdx} className="p-2 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                          <div className="font-medium">{st.title} ({st.publication_year || 'n/a'})</div>
                          <div className="font-mono-code text-[10px] text-[#52525B]">
                            cos={st.cosine_similarity} • NLI={st.nli_score}
                          </div>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <div className="font-semibold text-[#9A3412] flex items-center gap-1">
                      <XCircle className="w-3.5 h-3.5" /> Contradictory / Overlapping Work ({gap.contradictory_studies.length + gap.related_studies.length})
                    </div>
                    {[...gap.contradictory_studies, ...gap.related_studies].slice(0, 3).map((st, sIdx) => (
                      <div key={sIdx} className="p-2 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                        <div className="font-medium">{st.title} ({st.publication_year || 'n/a'})</div>
                        <div className="font-mono-code text-[10px] text-[#52525B]">
                          stance={st.nli_stance} • cos={st.cosine_similarity}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Epistemic Tier 4: Unverified Novelty Claims */}
          {result.unverified_novelty_claims?.length > 0 && (
            <div className="rounded-lg border border-[#F59E0B]/40 bg-[#FEF3C7] p-4 space-y-1.5 text-xs text-[#92400E]">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4" /> 4. Unverified Novelty Claims (Caution)
              </div>
              {result.unverified_novelty_claims.map((c, i) => (
                <div key={i}>• {c}</div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
