import React, { useState } from 'react';
import { ExternalLink, FilePlus2, Search, Check, Loader2 } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

export default function DiscoverPage() {
  const [query, setQuery] = useState('lightweight object detection computer vision');
  const [yearFrom, setYearFrom] = useState('2020');
  const [yearTo, setYearTo] = useState('2026');
  const [openAccessOnly, setOpenAccessOnly] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [ingestedIds, setIngestedIds] = useState({});

  const handleSearch = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await api.post('/api/papers/search', {
        query,
        year_from: yearFrom ? Number(yearFrom) : null,
        year_to: yearTo ? Number(yearTo) : null,
        open_access_only: openAccessOnly,
        limit_per_source: 6,
      });
      setResult(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleIngest = async (paper) => {
    const key = `${paper.source}:${paper.external_id}`;
    setIngestedIds((prev) => ({ ...prev, [key]: 'loading' }));
    try {
      await api.post('/api/papers/ingest-discovered', {
        source: paper.source,
        external_id: paper.external_id,
        doi: paper.doi,
        title: paper.title,
        abstract: paper.abstract,
        authors: paper.authors,
        publication_year: paper.publication_year,
        venue: paper.venue,
        pdf_url: paper.pdf_url,
        is_open_access: paper.is_open_access,
      });
      setIngestedIds((prev) => ({ ...prev, [key]: 'done' }));
    } catch (err) {
      setIngestedIds((prev) => ({ ...prev, [key]: 'error' }));
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-[#E4E0D8] pb-4">
        <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
          Module B • OpenAlex + arXiv + Semantic Scholar
        </p>
        <h2 className="font-editorial text-3xl font-semibold">Academic Paper Discovery</h2>
        <p className="text-sm text-[#52525B] mt-1">
          Retrieves real academic metadata and open-access PDFs, ranked against your Researcher Profile prerequisites.
        </p>
      </header>

      <form
        onSubmit={handleSearch}
        className="rounded-lg border border-[#E4E0D8] bg-white p-5 grid grid-cols-1 md:grid-cols-12 gap-4 items-end"
      >
        <div className="md:col-span-5">
          <label className="block text-xs font-medium mb-1">Topic or Keywords</label>
          <input
            required
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
            placeholder="e.g., efficient vision transformer edge devices"
          />
        </div>
        <div className="md:col-span-2">
          <label className="block text-xs font-medium mb-1">Year From</label>
          <input
            type="number"
            value={yearFrom}
            onChange={(e) => setYearFrom(e.target.value)}
            className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm font-mono-code"
          />
        </div>
        <div className="md:col-span-2">
          <label className="block text-xs font-medium mb-1">Year To</label>
          <input
            type="number"
            value={yearTo}
            onChange={(e) => setYearTo(e.target.value)}
            className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm font-mono-code"
          />
        </div>
        <div className="md:col-span-3 flex items-center justify-between gap-3">
          <label className="inline-flex items-center gap-2 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={openAccessOnly}
              onChange={(e) => setOpenAccessOnly(e.target.checked)}
              className="rounded border-[#D6D1C7]"
            />
            Open Access Only
          </label>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium hover:bg-[#27272A] disabled:opacity-50 cursor-pointer"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
            Search
          </button>
        </div>
      </form>

      {error && (
        <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800">{error}</div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#52525B]">
            <span>
              Found <strong className="text-[#18181B]">{result.total}</strong> deduplicated papers
              {result.profile_applied ? ' • Ranked using your Researcher Profile' : ' • Default ranking (set profile for prerequisite matching)'}
            </span>
            <div className="flex flex-wrap gap-2">
              {Object.entries(result.source_statuses || {}).map(([src, st]) => (
                <span
                  key={src}
                  className={`px-2 py-0.5 rounded border font-mono-code text-[11px] ${
                    st === 'ok'
                      ? 'bg-[#DCFCE7] border-[#86EFAC] text-[#166534]'
                      : 'bg-[#FEF3C7] border-[#F59E0B]/40 text-[#92400E]'
                  }`}
                >
                  {src}: {st}
                </span>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {result.papers.map((paper) => {
              const key = `${paper.source}:${paper.external_id}`;
              const st = ingestedIds[key];
              return (
                <article
                  key={key}
                  className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-2.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1 flex-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono-code">
                        <span className="px-2 py-0.5 rounded bg-[#F4F1EA] border border-[#E4E0D8] uppercase">
                          {paper.source}
                        </span>
                        {paper.publication_year && <span>{paper.publication_year}</span>}
                        {paper.venue && <span className="text-[#52525B] truncate max-w-xs">• {paper.venue}</span>}
                        <span className="px-2 py-0.5 rounded bg-[#EFF6FF] border border-[#BFDBFE] text-[#1E3A8A]">
                          {paper.prerequisite_match}
                        </span>
                        <span className="text-[#166534] font-semibold">
                          Fit {paper.recommendation_score}%
                        </span>
                      </div>
                      <h3 className="font-editorial text-lg font-semibold text-[#18181B]">
                        {paper.title}
                      </h3>
                      <p className="text-xs text-[#52525B]">
                        {(paper.authors || []).join(', ') || 'Authors unavailable'}
                        {paper.doi && <span className="font-mono-code ml-2">DOI: {paper.doi}</span>}
                      </p>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {paper.pdf_url && (
                        <a
                          href={paper.pdf_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-[#D6D1C7] text-xs hover:border-[#18181B]"
                        >
                          PDF <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                      <button
                        type="button"
                        disabled={st === 'loading' || st === 'done'}
                        onClick={() => handleIngest(paper)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium cursor-pointer ${
                          st === 'done'
                            ? 'bg-[#DCFCE7] border border-[#86EFAC] text-[#166534]'
                            : 'bg-[#18181B] text-[#FAF8F5] hover:bg-[#27272A]'
                        }`}
                      >
                        {st === 'loading' ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : st === 'done' ? (
                          <Check className="w-3.5 h-3.5" />
                        ) : (
                          <FilePlus2 className="w-3.5 h-3.5" />
                        )}
                        {st === 'done' ? 'Added to Library' : 'Ingest to Library'}
                      </button>
                    </div>
                  </div>

                  {paper.abstract && (
                    <p className="text-xs text-[#3F3F46] leading-relaxed line-clamp-3">
                      {paper.abstract}
                    </p>
                  )}

                  {paper.fit_reasons?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {paper.fit_reasons.map((r, i) => (
                        <span
                          key={i}
                          className="text-[11px] px-2 py-0.5 rounded bg-[#FAF8F5] border border-[#E4E0D8] text-[#52525B]"
                        >
                          {r}
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
