import React, { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import { Gauge, Loader2 } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

export default function FeasibilityPage() {
  const location = useLocation();
  const passed = location.state || {};

  const [papers, setPapers] = useState([]);
  const [ideaTitle, setIdeaTitle] = useState(
    passed.idea_title || 'Lightweight Knowledge Distillation for Edge Surface Defect Detection'
  );
  const [ideaDescription, setIdeaDescription] = useState(
    passed.idea_description ||
      'Distill a compact Vision Transformer teacher into a MobileNetV3 student for steel surface defect classification on NEU-DET using PyTorch and Google Colab T4.'
  );
  const [paperIds, setPaperIds] = useState(passed.paper_ids || []);
  const [targetWeeks, setTargetWeeks] = useState(8);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/papers').then((res) => {
      setPapers(
        (res.data.papers || []).filter(
          (p) => p.processing_status === 'completed' || p.processing_status === 'metadata_only'
        )
      );
    });
  }, []);

  const handleAssess = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await api.post('/api/feasibility', {
        idea_title: ideaTitle,
        idea_description: ideaDescription,
        paper_ids: paperIds,
        target_weeks: Number(targetWeeks),
      });
      setResult(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-[#E4E0D8] pb-4">
        <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
          Module G • Transparent Rule-Based Scoring + Gemini Scaffolding
        </p>
        <h2 className="font-editorial text-3xl font-semibold">Research Feasibility Assessment</h2>
        <p className="text-sm text-[#52525B] mt-1">
          Evaluates a candidate research direction against your Researcher Profile, GPU tier, dataset access, and weekly hours.
        </p>
      </header>

      <form onSubmit={handleAssess} className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-4">
        {error && (
          <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800">{error}</div>
        )}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="md:col-span-3">
            <label className="block text-xs font-medium mb-1">Candidate Research Idea Title</label>
            <input
              required
              value={ideaTitle}
              onChange={(e) => setIdeaTitle(e.target.value)}
              className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Target Timeline (Weeks)</label>
            <input
              type="number"
              min={1}
              max={52}
              value={targetWeeks}
              onChange={(e) => setTargetWeeks(e.target.value)}
              className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm font-mono-code"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">Proposed Methodology, Dataset & Hardware Plan</label>
          <textarea
            required
            rows={3}
            value={ideaDescription}
            onChange={(e) => setIdeaDescription(e.target.value)}
            className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm"
          />
        </div>

        {papers.length > 0 && (
          <div>
            <label className="block text-xs font-medium mb-1">Optional Reference Papers from Library</label>
            <div className="flex flex-wrap gap-2">
              {papers.map((p) => (
                <label
                  key={p.id}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs cursor-pointer ${
                    paperIds.includes(p.id) ? 'border-[#18181B] bg-[#F4F1EA]' : 'border-[#E4E0D8]'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={paperIds.includes(p.id)}
                    onChange={() =>
                      setPaperIds((prev) =>
                        prev.includes(p.id) ? prev.filter((x) => x !== p.id) : [...prev, p.id]
                      )
                    }
                  />
                  <span className="truncate max-w-[220px]">{p.title}</span>
                </label>
              ))}
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium cursor-pointer"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Gauge className="w-4 h-4" />}
          {loading ? 'Evaluating Feasibility...' : 'Run Feasibility Assessment'}
        </button>
      </form>

      {result && (
        <div className="space-y-5">
          {/* Score Header */}
          <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-mono-code uppercase tracking-wider text-[#71717A]">
                Difficulty Classification
              </div>
              <h3 className="font-editorial text-2xl font-semibold mt-0.5">
                {result.difficulty_classification}
              </h3>
              <p className="text-sm text-[#3F3F46] mt-2 max-w-3xl">{result.llm_explanation}</p>
            </div>
            <div className="text-center px-6 py-4 rounded-lg border border-[#E4E0D8] bg-[#FAF8F5]">
              <div className="font-mono-code text-4xl font-bold text-[#18181B]">
                {result.overall_score}
              </div>
              <div className="text-[11px] uppercase tracking-wider text-[#71717A]">/ 100 Score</div>
            </div>
          </div>

          {/* Recharts Rule-Based Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-6 rounded-lg border border-[#E4E0D8] bg-white p-5">
              <h4 className="font-editorial text-lg font-semibold mb-3">
                Transparent Rule-Based Breakdown
              </h4>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={result.dimension_scores}
                    layout="vertical"
                    margin={{ left: 20, right: 20 }}
                  >
                    <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="dimension" width={155} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="score" radius={[0, 4, 4, 0]}>
                      {result.dimension_scores.map((entry, index) => (
                        <Cell
                          key={index}
                          fill={entry.score >= 70 ? '#166534' : entry.score >= 50 ? '#9A3412' : '#B91C1C'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-6 rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-3">
              <h4 className="font-editorial text-lg font-semibold">Rule Basis & Compute Requirements</h4>
              <div className="space-y-2 text-xs">
                {result.dimension_scores.map((d) => (
                  <div key={d.dimension} className="p-2 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                    <div className="flex justify-between font-medium">
                      <span>{d.dimension} (wt {Math.round(d.weight * 100)}%)</span>
                      <span className="font-mono-code">{d.score}/100</span>
                    </div>
                    <div className="text-[#52525B] mt-0.5">{d.rule_basis}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Prerequisites, Alternatives, Learning Steps */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2">
              <h4 className="font-editorial text-lg font-semibold">Missing Prerequisites</h4>
              {result.missing_prerequisites.length === 0 ? (
                <p className="text-xs text-[#166534]">No critical prerequisite gaps detected.</p>
              ) : (
                <ul className="space-y-1.5 text-xs text-[#3F3F46] list-disc pl-4">
                  {result.missing_prerequisites.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              )}
              <div className="pt-2 border-t border-[#F4F1EA] text-xs space-y-1">
                <div><strong>GPU:</strong> {result.resource_requirements?.recommended_gpu}</div>
                <div><strong>Est. Hours:</strong> {result.resource_requirements?.estimated_total_hours} hrs</div>
              </div>
            </div>

            <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2">
              <h4 className="font-editorial text-lg font-semibold">Smaller Experimental Alternatives</h4>
              <div className="space-y-2.5 text-xs">
                {result.smaller_alternatives.map((alt, i) => (
                  <div key={i} className="p-2.5 rounded bg-[#FAF8F5] border border-[#E4E0D8]">
                    <div className="font-semibold text-[#18181B]">{alt.title}</div>
                    <div className="text-[#52525B] mt-0.5">{alt.description}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2">
              <h4 className="font-editorial text-lg font-semibold">Recommended Learning Steps</h4>
              <ol className="space-y-1.5 text-xs text-[#3F3F46] list-decimal pl-4">
                {result.recommended_learning_steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
