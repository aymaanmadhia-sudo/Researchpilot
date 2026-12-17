import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Send, HelpCircle, ShieldCheck, FileText, Loader2 } from 'lucide-react';
import { api, extractErrorMessage, paperFileUrl } from '../api/client';

const MODES = [
  { id: 'general', label: 'General Q&A' },
  { id: 'methodology', label: 'Step-by-Step Method' },
  { id: 'terminology', label: 'Explain Terminology' },
  { id: 'datasets_metrics', label: 'Datasets & Metrics' },
  { id: 'limitations', label: 'Limitations' },
];

export default function ReaderPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [papers, setPapers] = useState([]);
  const [selectedId, setSelectedId] = useState(searchParams.get('paperId') || '');
  const [selectedPaper, setSelectedPaper] = useState(null);
  const [pdfPage, setPdfPage] = useState(1);

  const [tab, setTab] = useState('chat');
  const [mode, setMode] = useState('methodology');
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [asking, setAsking] = useState(false);
  const [quiz, setQuiz] = useState(null);
  const [quizLoading, setQuizLoading] = useState(false);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/papers').then((res) => {
      const ready = (res.data.papers || []).filter(
        (p) => p.processing_status === 'completed' || p.processing_status === 'metadata_only'
      );
      setPapers(ready);
      if (!selectedId && ready.length > 0) {
        setSelectedId(ready[0].id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setSearchParams({ paperId: selectedId });
    api.get(`/api/papers/${selectedId}`).then((res) => {
      setSelectedPaper(res.data.paper);
      setMessages([]);
      setQuiz(null);
      setPdfPage(1);
    });
  }, [selectedId]);

  const handleAsk = async (e) => {
    e.preventDefault();
    if (!question.trim() || !selectedId) return;
    const q = question.trim();
    setQuestion('');
    setError('');
    const history = messages.map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, { role: 'user', content: q }]);
    setAsking(true);
    try {
      const res = await api.post('/api/reader/ask', {
        paper_id: selectedId,
        question: q,
        mode,
        history,
      });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.data.answer,
          citations: res.data.citations,
          verification_summary: res.data.verification_summary,
          retrieval_stats: res.data.retrieval_stats,
        },
      ]);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setAsking(false);
    }
  };

  const handleQuiz = async () => {
    if (!selectedId) return;
    setQuizLoading(true);
    setError('');
    setQuizAnswers({});
    try {
      const res = await api.post('/api/reader/quiz', {
        paper_id: selectedId,
        num_questions: 3,
      });
      setQuiz(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setQuizLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <header className="border-b border-[#E4E0D8] pb-3 flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412]">
            Module D • Hybrid RAG (FAISS + BM25 + Cross-Encoder + NLI)
          </p>
          <h2 className="font-editorial text-2xl font-semibold">AI Research Paper Reader</h2>
        </div>

        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="px-3 py-2 rounded border border-[#D6D1C7] bg-white text-sm max-w-md"
        >
          <option value="">Select a processed paper...</option>
          {papers.map((p) => (
            <option key={p.id} value={p.id}>
              {p.title} ({p.page_count}p)
            </option>
          ))}
        </select>
      </header>

      {papers.length === 0 ? (
        <div className="rounded-lg border border-dashed border-[#D6D1C7] bg-white p-8 text-center text-sm text-[#52525B]">
          No processed papers available yet. Upload or ingest a paper in My Library first.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-190px)] min-h-[580px]">
          {/* LEFT: Document Viewer */}
          <section className="lg:col-span-6 rounded-lg border border-[#E4E0D8] bg-white flex flex-col overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[#E4E0D8] bg-[#F4F1EA] flex items-center justify-between text-xs">
              <span className="font-medium truncate max-w-sm flex items-center gap-1.5">
                <FileText className="w-3.5 h-3.5 text-[#9A3412]" />
                {selectedPaper?.title}
              </span>
              <span className="font-mono-code text-[#52525B]">Viewing Page {pdfPage}</span>
            </div>

            {selectedPaper?.storage_path ? (
              <iframe
                key={`${selectedId}-${pdfPage}`}
                src={`${paperFileUrl(selectedId)}#page=${pdfPage}`}
                title="PDF Document Viewer"
                className="w-full flex-1 border-0"
              />
            ) : (
              <div className="p-6 overflow-y-auto space-y-4 text-sm">
                <div className="p-3 rounded bg-[#FEF3C7] border border-[#F59E0B]/40 text-xs text-[#92400E]">
                  Full-text PDF was unavailable from the external source; showing indexed abstract & extracted metadata.
                </div>
                <div>
                  <h4 className="font-semibold mb-1">Abstract</h4>
                  <p className="text-[#3F3F46] leading-relaxed">{selectedPaper?.abstract}</p>
                </div>
              </div>
            )}
          </section>

          {/* RIGHT: AI Assistant + Citations + Quiz */}
          <section className="lg:col-span-6 rounded-lg border border-[#E4E0D8] bg-white flex flex-col overflow-hidden">
            <div className="px-4 py-2 border-b border-[#E4E0D8] bg-[#F4F1EA] flex items-center justify-between">
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setTab('chat')}
                  className={`px-3 py-1 rounded text-xs font-medium cursor-pointer ${
                    tab === 'chat' ? 'bg-[#18181B] text-[#FAF8F5]' : 'text-[#52525B]'
                  }`}
                >
                  Grounded Q&A
                </button>
                <button
                  type="button"
                  onClick={() => setTab('quiz')}
                  className={`px-3 py-1 rounded text-xs font-medium cursor-pointer ${
                    tab === 'quiz' ? 'bg-[#18181B] text-[#FAF8F5]' : 'text-[#52525B]'
                  }`}
                >
                  Knowledge Check
                </button>
              </div>

              {tab === 'chat' && (
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  className="px-2 py-1 rounded border border-[#D6D1C7] bg-white text-xs"
                >
                  {MODES.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {error && (
              <div className="m-3 p-2.5 rounded border border-red-300 bg-red-50 text-xs text-red-800">
                {error}
              </div>
            )}

            {tab === 'chat' ? (
              <>
                <div className="flex-1 overflow-y-auto p-4 space-y-4">
                  {messages.length === 0 && (
                    <div className="space-y-3 text-xs text-[#52525B]">
                      <p>Ask a question grounded in this paper. Click any page citation to jump the PDF viewer.</p>
                      <div className="flex flex-wrap gap-2">
                        {[
                          'Explain the proposed methodology step by step.',
                          'What datasets and evaluation metrics are used?',
                          'What limitations do the authors acknowledge?',
                        ].map((preset) => (
                          <button
                            key={preset}
                            type="button"
                            onClick={() => setQuestion(preset)}
                            className="text-left px-2.5 py-1.5 rounded border border-[#E4E0D8] bg-[#FAF8F5] hover:border-[#18181B] cursor-pointer"
                          >
                            {preset}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {messages.map((m, idx) => (
                    <div
                      key={idx}
                      className={`rounded-lg p-3.5 text-sm ${
                        m.role === 'user'
                          ? 'bg-[#F4F1EA] border border-[#E4E0D8] ml-8'
                          : 'bg-white border border-[#D6D1C7] mr-4 space-y-3'
                      }`}
                    >
                      <div className="text-[10px] font-mono-code uppercase tracking-wider text-[#71717A] mb-1">
                        {m.role === 'user' ? 'Student Question' : 'ResearchPilot Grounded Explanation'}
                      </div>
                      <div className="whitespace-pre-wrap leading-relaxed text-[#18181B]">
                        {m.content}
                      </div>

                      {m.verification_summary && (
                        <div className="flex items-center gap-1.5 text-[11px] text-[#166534] bg-[#DCFCE7] border border-[#86EFAC] rounded px-2.5 py-1">
                          <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                          <span>{m.verification_summary}</span>
                        </div>
                      )}

                      {m.citations?.length > 0 && (
                        <div className="space-y-2 pt-2 border-t border-[#F4F1EA]">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#52525B]">
                            Retrieved Paper Passages & Page Citations
                          </div>
                          {m.citations.map((cit, cIdx) => (
                            <div
                              key={cIdx}
                              className="rounded border border-[#E4E0D8] bg-[#FAF8F5] p-2.5 text-xs space-y-1"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <button
                                  type="button"
                                  onClick={() => setPdfPage(cit.page_number)}
                                  className="font-mono-code font-semibold text-[#9A3412] hover:underline cursor-pointer"
                                >
                                  Page {cit.page_number} • {cit.section_name}
                                </button>
                                <span
                                  className={`font-mono-code text-[10px] px-1.5 py-0.5 rounded ${
                                    cit.nli_label === 'entailment'
                                      ? 'bg-[#DCFCE7] text-[#166534]'
                                      : 'bg-[#F4F1EA] text-[#52525B]'
                                  }`}
                                >
                                  NLI: {cit.nli_label} ({cit.nli_score})
                                </span>
                              </div>
                              <p className="text-[#3F3F46] italic">“{cit.quote}”</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}

                  {asking && (
                    <div className="flex items-center gap-2 text-xs text-[#52525B]">
                      <Loader2 className="w-4 h-4 animate-spin" /> Running FAISS + BM25 + Cross-Encoder + Gemini + NLI...
                    </div>
                  )}
                </div>

                <form onSubmit={handleAsk} className="p-3 border-t border-[#E4E0D8] flex gap-2">
                  <input
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask about methodology, equations, metrics, or limitations..."
                    className="flex-1 px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                  />
                  <button
                    type="submit"
                    disabled={asking || !question.trim()}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium disabled:opacity-50 cursor-pointer"
                  >
                    <Send className="w-3.5 h-3.5" /> Ask
                  </button>
                </form>
              </>
            ) : (
              <div className="flex-1 overflow-y-auto p-4 space-y-4">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-[#52525B]">
                    Generate a comprehension check grounded in retrieved passages.
                  </p>
                  <button
                    type="button"
                    onClick={handleQuiz}
                    disabled={quizLoading}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#18181B] text-[#FAF8F5] text-xs font-medium cursor-pointer"
                  >
                    <HelpCircle className="w-3.5 h-3.5" />
                    {quizLoading ? 'Generating...' : 'Generate Quiz'}
                  </button>
                </div>

                {quiz?.questions?.map((q, qIdx) => {
                  const chosen = quizAnswers[qIdx];
                  return (
                    <div key={qIdx} className="rounded border border-[#E4E0D8] p-4 space-y-2.5">
                      <div className="flex items-center justify-between text-xs font-mono-code text-[#9A3412]">
                        <span>Question {qIdx + 1}</span>
                        <button
                          type="button"
                          onClick={() => setPdfPage(q.page_number)}
                          className="hover:underline cursor-pointer"
                        >
                          Source: Page {q.page_number} ({q.section_name})
                        </button>
                      </div>
                      <p className="text-sm font-medium">{q.question}</p>
                      <div className="space-y-1.5">
                        {q.options.map((opt, oIdx) => {
                          const isSelected = chosen === oIdx;
                          const isCorrect = q.correct_index === oIdx;
                          return (
                            <button
                              key={oIdx}
                              type="button"
                              onClick={() => setQuizAnswers((prev) => ({ ...prev, [qIdx]: oIdx }))}
                              className={`w-full text-left px-3 py-2 rounded border text-xs cursor-pointer ${
                                chosen !== undefined
                                  ? isCorrect
                                    ? 'bg-[#DCFCE7] border-[#86EFAC] text-[#166534]'
                                    : isSelected
                                    ? 'bg-red-50 border-red-300 text-red-800'
                                    : 'border-[#E4E0D8]'
                                  : 'border-[#E4E0D8] hover:bg-[#FAF8F5]'
                              }`}
                            >
                              {opt}
                            </button>
                          );
                        })}
                      </div>
                      {chosen !== undefined && (
                        <p className="text-xs text-[#3F3F46] bg-[#FAF8F5] p-2 rounded border border-[#E4E0D8]">
                          {q.explanation}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
