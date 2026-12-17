import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FileUp, Trash2, RefreshCw, BookOpen, AlertCircle } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

export default function LibraryPage() {
  const [papers, setPapers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [title, setTitle] = useState('');
  const [authors, setAuthors] = useState('');
  const [year, setYear] = useState('');
  const [file, setFile] = useState(null);

  const fetchPapers = async () => {
    try {
      const res = await api.get('/api/papers');
      setPapers(res.data.papers || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPapers();
  }, []);

  // Poll while any paper is queued or processing
  useEffect(() => {
    const active = papers.some((p) => p.processing_status === 'queued' || p.processing_status === 'processing');
    if (!active) return undefined;
    const timer = setInterval(fetchPapers, 2500);
    return () => clearInterval(timer);
  }, [papers]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (title.trim()) fd.append('title', title.trim());
      if (authors.trim()) fd.append('authors', authors.trim());
      if (year.trim()) fd.append('publication_year', year.trim());
      await api.post('/api/papers/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setFile(null);
      setTitle('');
      setAuthors('');
      setYear('');
      await fetchPapers();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.delete(`/api/papers/${id}`);
      setPapers((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-[#E4E0D8] pb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
            Module C • Shared Ingestion Pipeline (PyMuPDF + OCR + SciBERT + FAISS)
          </p>
          <h2 className="font-editorial text-3xl font-semibold">My Paper Library</h2>
          <p className="text-sm text-[#52525B] mt-1">
            Upload personal research PDFs or inspect discovered papers processed through the shared vector pipeline.
          </p>
        </div>
        <button
          type="button"
          onClick={fetchPapers}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[#D6D1C7] bg-white text-xs hover:border-[#18181B] cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh Status
        </button>
      </header>

      {/* Upload Form */}
      <form onSubmit={handleUpload} className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-4">
        <h3 className="font-editorial text-lg font-semibold">Upload Personal Research PDF</h3>
        {error && (
          <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </div>
        )}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium mb-1">PDF File (max 25 MB)</label>
            <input
              type="file"
              accept="application/pdf,.pdf"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full text-xs border border-[#D6D1C7] rounded p-1.5 bg-[#FAF8F5]"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Title (optional)</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Auto-detected from PDF"
              className="w-full px-3 py-1.5 rounded border border-[#D6D1C7] text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Year (optional)</label>
            <input
              type="number"
              value={year}
              onChange={(e) => setYear(e.target.value)}
              placeholder="2024"
              className="w-full px-3 py-1.5 rounded border border-[#D6D1C7] text-sm font-mono-code"
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <input
            value={authors}
            onChange={(e) => setAuthors(e.target.value)}
            placeholder="Authors (comma-separated, optional)"
            className="flex-1 min-w-[240px] px-3 py-1.5 rounded border border-[#D6D1C7] text-sm"
          />
          <button
            type="submit"
            disabled={uploading || !file}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium hover:bg-[#27272A] disabled:opacity-50 cursor-pointer"
          >
            <FileUp className="w-4 h-4" />
            {uploading ? 'Uploading & Queueing...' : 'Upload & Process PDF'}
          </button>
        </div>
      </form>

      {/* Library List */}
      {loading ? (
        <div className="text-sm text-[#52525B]">Loading library...</div>
      ) : papers.length === 0 ? (
        <div className="rounded-lg border border-dashed border-[#D6D1C7] bg-white p-8 text-center text-sm text-[#52525B]">
          Your library is empty. Upload a PDF above or ingest open-access papers from Discover Papers.
        </div>
      ) : (
        <div className="space-y-3">
          {papers.map((p) => (
            <div key={p.id} className="rounded-lg border border-[#E4E0D8] bg-white p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1 flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono-code">
                    <span className="px-2 py-0.5 rounded bg-[#F4F1EA] border border-[#E4E0D8] uppercase">
                      {p.source}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded border ${
                        p.processing_status === 'completed'
                          ? 'bg-[#DCFCE7] border-[#86EFAC] text-[#166534]'
                          : p.processing_status === 'failed'
                          ? 'bg-red-50 border-red-300 text-red-800'
                          : p.processing_status === 'metadata_only'
                          ? 'bg-[#FEF3C7] border-[#F59E0B]/40 text-[#92400E]'
                          : 'bg-[#EFF6FF] border-[#BFDBFE] text-[#1E3A8A]'
                      }`}
                    >
                      {p.processing_status}
                      {p.processing_stage ? ` (${p.processing_stage})` : ''}
                    </span>
                    <span>{p.page_count || 0} pages</span>
                    {p.ocr_pages_count > 0 && <span>• OCR: {p.ocr_pages_count}p</span>}
                    {p.publication_year && <span>• {p.publication_year}</span>}
                  </div>
                  <h4 className="font-editorial text-lg font-semibold text-[#18181B]">{p.title}</h4>
                  <p className="text-xs text-[#52525B]">
                    {(p.authors || []).join(', ') || 'Authors not specified'}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  {(p.processing_status === 'completed' || p.processing_status === 'metadata_only') && (
                    <Link
                      to={`/reader?paperId=${p.id}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#18181B] text-[#FAF8F5] text-xs font-medium hover:bg-[#27272A]"
                    >
                      <BookOpen className="w-3.5 h-3.5" /> Open in Reader
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDelete(p.id)}
                    className="p-1.5 rounded border border-[#D6D1C7] text-[#71717A] hover:text-red-700 hover:border-red-300 cursor-pointer"
                    title="Delete paper and vectors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {p.processing_error && (
                <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded p-2">
                  {p.processing_error}
                </div>
              )}

              {/* Extracted Sections & SciBERT/spaCy tags */}
              {(p.sections?.length > 0 || p.extracted_info?.models?.length > 0 || p.extracted_info?.datasets?.length > 0) && (
                <div className="pt-2 border-t border-[#F4F1EA] flex flex-wrap gap-1.5 text-[11px]">
                  {(p.extracted_info?.models || []).slice(0, 4).map((m) => (
                    <span key={m} className="px-2 py-0.5 rounded bg-[#F4F1EA] text-[#18181B] font-mono-code">
                      Model: {m}
                    </span>
                  ))}
                  {(p.extracted_info?.datasets || []).slice(0, 4).map((d) => (
                    <span key={d} className="px-2 py-0.5 rounded bg-[#EFF6FF] text-[#1E3A8A] font-mono-code">
                      Dataset: {d}
                    </span>
                  ))}
                  {(p.extracted_info?.metrics || []).slice(0, 4).map((mt) => (
                    <span key={mt} className="px-2 py-0.5 rounded bg-[#DCFCE7] text-[#166534] font-mono-code">
                      Metric: {mt}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
