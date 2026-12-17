import React, { useEffect, useState } from 'react';
import { GitCompare, Loader2, ShieldCheck, AlertTriangle } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

export default function ComparePage() {
  const [papers, setPapers] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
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
        setSelectedIds(ready.slice(0, Math.min(3, ready.length)).map((p) => p.id));
      }
    });
  }, []);

  const togglePaper = (id) => {
    setSelectedIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 5) return prev;
      return [...prev, id];
    });
  };

  const handleCompare = async () => {
    if (selectedIds.length < 2 || selectedIds.length > 5) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.post('/api/papers/compare', { paper_ids: selectedIds });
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
          Module E • Structured Literature Matrix (2–5 Papers)
        </p>
        <h2 className="font-editorial text-3xl font-semibold">Research Paper Comparison</h2>
        <p className="text-sm text-[#52525B] mt-1">
          Compare problem, methodology, models, datasets, metrics, results, limitations, and future work with page citations and NLI verification.
        </p>
      </header>

      <section className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-[#52525B]">
            Select 2–5 indexed papers ({selectedIds.length} selected)
          </div>
          <button
            type="button"
            disabled={loading || selectedIds.length < 2 || selectedIds.length > 5}
            onClick={handleCompare}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium disabled:opacity-50 cursor-pointer"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitCompare className="w-4 h-4" />}
            {loading ? 'Comparing Papers...' : 'Compare Selected Papers'}
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {papers.map((p) => {
            const checked = selectedIds.includes(p.id);
            return (
              <label
                key={p.id}
                className={`flex items-start gap-2.5 p-3 rounded border text-xs cursor-pointer ${
                  checked ? 'border-[#18181B] bg-[#FAF8F5]' : 'border-[#E4E0D8]'
                }`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => togglePaper(p.id)}
                  className="mt-0.5"
                />
                <div className="min-w-0">
                  <div className="font-medium text-[#18181B] truncate">{p.title}</div>
                  <div className="text-[#71717A] font-mono-code">
                    {p.source} • {p.publication_year || 'n/a'} • {p.page_count}p
                  </div>
                </div>
              </label>
            );
          })}
        </div>
      </section>

      {error && (
        <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800">{error}</div>
      )}

      {result && (
        <div className="space-y-4">
          {result.synthesis_notes && (
            <div className="rounded-lg border border-[#E4E0D8] bg-[#F4F1EA] p-4 text-sm text-[#18181B]">
              <div className="text-[11px] font-mono-code uppercase tracking-wider text-[#9A3412] mb-1">
                Cross-Paper Synthesis
              </div>
              {result.synthesis_notes}
            </div>
          )}

          {result.evidence_warnings?.length > 0 && (
            <div className="rounded-lg border border-[#F59E0B]/40 bg-[#FEF3C7] p-3 text-xs text-[#92400E] space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4" /> Evidence Validation Notes
              </div>
              {result.evidence_warnings.map((w, i) => (
                <div key={i}>• {w}</div>
              ))}
            </div>
          )}

          <div className="rounded-lg border border-[#E4E0D8] bg-white overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#F4F1EA] border-b border-[#E4E0D8]">
                <tr>
                  <th className="px-4 py-3 font-semibold w-44">Dimension</th>
                  {result.papers.map((p) => (
                    <th key={p.id} className="px-4 py-3 font-semibold min-w-[230px]">
                      <div className="font-editorial text-sm text-[#18181B]">{p.title}</div>
                      <div className="font-mono-code text-[10px] text-[#71717A] mt-0.5">
                        {p.publication_year || 'n/a'} • {p.page_count} pages
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E0D8]">
                {result.matrix.map((row) => (
                  <tr key={row.dimension} className="align-top hover:bg-[#FAF8F5]">
                    <td className="px-4 py-3.5 font-semibold text-[#18181B] bg-[#FAF8F5]">
                      {row.dimension}
                    </td>
                    {result.papers.map((p) => {
                      const cell = row.entries[p.id];
                      return (
                        <td key={p.id} className="px-4 py-3.5 space-y-2">
                          <p className="text-[#27272A] leading-relaxed">{cell?.summary}</p>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {cell?.page_numbers?.length > 0 && (
                              <span className="font-mono-code text-[10px] px-1.5 py-0.5 rounded bg-[#F4F1EA] border border-[#E4E0D8] text-[#9A3412]">
                                pp. {cell.page_numbers.join(', ')}
                              </span>
                            )}
                            {cell?.nli_label && (
                              <span
                                className={`inline-flex items-center gap-1 font-mono-code text-[10px] px-1.5 py-0.5 rounded ${
                                  cell.nli_label === 'entailment'
                                    ? 'bg-[#DCFCE7] text-[#166534]'
                                    : 'bg-[#F4F1EA] text-[#52525B]'
                                }`}
                              >
                                <ShieldCheck className="w-3 h-3" /> {cell.nli_label}
                              </span>
                            )}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
