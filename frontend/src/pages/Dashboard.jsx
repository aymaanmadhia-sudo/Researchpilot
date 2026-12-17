import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BookOpen,
  Compass,
  FileText,
  Gauge,
  GitCompare,
  Network,
  UserCheck,
} from 'lucide-react';
import { api } from '../api/client';

export default function Dashboard() {
  const [profile, setProfile] = useState(null);
  const [papers, setPapers] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.allSettled([
      api.get('/api/profile'),
      api.get('/api/papers'),
      api.get('/api/reports'),
    ]).then(([pRes, libRes, repRes]) => {
      if (pRes.status === 'fulfilled') setProfile(pRes.value.data.profile);
      if (libRes.status === 'fulfilled') setPapers(libRes.value.data.papers || []);
      if (repRes.status === 'fulfilled') setReports(repRes.value.data.reports || []);
      setLoading(false);
    });
  }, []);

  const processedCount = papers.filter((p) => p.processing_status === 'completed').length;

  const steps = [
    {
      num: '01',
      title: 'Researcher Profile',
      desc: profile ? `${profile.education_level} • ${profile.weekly_hours} hrs/wk` : 'Define background, skills & GPU limits',
      to: '/profile',
      icon: UserCheck,
      done: Boolean(profile),
    },
    {
      num: '02',
      title: 'Discover Papers',
      desc: 'Search OpenAlex, arXiv & Semantic Scholar with prerequisite ranking',
      to: '/discover',
      icon: Compass,
      done: papers.some((p) => p.source !== 'upload'),
    },
    {
      num: '03',
      title: 'Upload & Ingest PDFs',
      desc: `${papers.length} in library (${processedCount} full-text indexed)`,
      to: '/library',
      icon: FileText,
      done: processedCount > 0,
    },
    {
      num: '04',
      title: 'AI Paper Reader',
      desc: 'Split-screen PDF + hybrid RAG answers with NLI-checked page citations',
      to: '/reader',
      icon: BookOpen,
      done: false,
    },
    {
      num: '05',
      title: 'Compare Literature',
      desc: 'Compare 2–5 papers across 8 dimensions with page citations',
      to: '/compare',
      icon: GitCompare,
      done: reports.some((r) => r.report_type === 'comparison'),
    },
    {
      num: '06',
      title: 'Explore Research Gaps',
      desc: 'Topic clustering, knowledge graph & live literature verification',
      to: '/gaps',
      icon: Network,
      done: reports.some((r) => r.report_type === 'gap_exploration'),
    },
    {
      num: '07',
      title: 'Feasibility Assessment',
      desc: 'Rule-based scoring against your compute, knowledge & timeline',
      to: '/feasibility',
      icon: Gauge,
      done: reports.some((r) => r.report_type === 'feasibility'),
    },
  ];

  return (
    <div className="space-y-8">
      <header className="border-b border-[#E4E0D8] pb-5">
        <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
          Academic Research Exploration Workspace
        </p>
        <h2 className="font-editorial text-3xl font-semibold tracking-tight text-[#18181B]">
          ResearchPilot Overview
        </h2>
        <p className="text-sm text-[#52525B] mt-1.5 max-w-2xl">
          An integrated literature workflow from paper discovery and page-grounded reading to multi-paper comparison, verified gap exploration, and student feasibility evaluation.
        </p>
      </header>

      {/* Summary Metrics */}
      <section className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="rounded-lg border border-[#E4E0D8] bg-white p-4">
          <div className="text-xs text-[#71717A] uppercase tracking-wider">Profile Status</div>
          <div className="mt-1.5 font-editorial text-xl font-semibold">
            {loading ? '...' : profile ? 'Configured' : 'Not Set'}
          </div>
          <div className="text-xs text-[#52525B] mt-1 truncate">
            {profile ? profile.gpu_resources : 'Set skills & GPU tier'}
          </div>
        </div>
        <div className="rounded-lg border border-[#E4E0D8] bg-white p-4">
          <div className="text-xs text-[#71717A] uppercase tracking-wider">Library Papers</div>
          <div className="mt-1.5 font-editorial text-xl font-semibold font-mono-code">
            {papers.length}
          </div>
          <div className="text-xs text-[#52525B] mt-1">
            {processedCount} indexed in FAISS + BM25
          </div>
        </div>
        <div className="rounded-lg border border-[#E4E0D8] bg-white p-4">
          <div className="text-xs text-[#71717A] uppercase tracking-wider">Total Pages Indexed</div>
          <div className="mt-1.5 font-editorial text-xl font-semibold font-mono-code">
            {papers.reduce((acc, p) => acc + (p.page_count || 0), 0)}
          </div>
          <div className="text-xs text-[#52525B] mt-1">Page-level citations preserved</div>
        </div>
        <div className="rounded-lg border border-[#E4E0D8] bg-white p-4">
          <div className="text-xs text-[#71717A] uppercase tracking-wider">Saved Analyses</div>
          <div className="mt-1.5 font-editorial text-xl font-semibold font-mono-code">
            {reports.length}
          </div>
          <div className="text-xs text-[#52525B] mt-1">Comparisons, gaps & feasibility</div>
        </div>
      </section>

      {/* Workflow Grid */}
      <section>
        <h3 className="font-editorial text-xl font-semibold mb-3">Research Exploration Pipeline</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {steps.map((s) => {
            const Icon = s.icon;
            return (
              <Link
                key={s.num}
                to={s.to}
                className="group rounded-lg border border-[#E4E0D8] bg-white p-4 hover:border-[#18181B] transition-colors flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono-code text-xs text-[#71717A]">STEP {s.num}</span>
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded border ${
                        s.done
                          ? 'bg-[#DCFCE7] border-[#86EFAC] text-[#166534]'
                          : 'bg-[#F4F1EA] border-[#E4E0D8] text-[#52525B]'
                      }`}
                    >
                      {s.done ? 'Active' : 'Open'}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 mb-1">
                    <Icon className="w-4 h-4 text-[#9A3412]" />
                    <h4 className="font-semibold text-sm text-[#18181B]">{s.title}</h4>
                  </div>
                  <p className="text-xs text-[#52525B] leading-relaxed">{s.desc}</p>
                </div>
                <div className="mt-4 flex items-center text-xs font-medium text-[#18181B] group-hover:underline">
                  Open workspace <ArrowRight className="w-3.5 h-3.5 ml-1" />
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Recent Papers Table */}
      <section className="rounded-lg border border-[#E4E0D8] bg-white overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E4E0D8] flex items-center justify-between">
          <h3 className="font-editorial text-lg font-semibold">Recent Library Documents</h3>
          <Link to="/library" className="text-xs font-medium text-[#9A3412] hover:underline">
            Manage Library →
          </Link>
        </div>
        {papers.length === 0 ? (
          <div className="p-6 text-sm text-[#52525B]">
            No papers in your library yet. Start by{' '}
            <Link to="/discover" className="underline text-[#18181B]">
              discovering papers
            </Link>{' '}
            or{' '}
            <Link to="/library" className="underline text-[#18181B]">
              uploading a PDF
            </Link>
            .
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F4F1EA] text-[#52525B] uppercase tracking-wider">
              <tr>
                <th className="px-5 py-2.5">Title</th>
                <th className="px-4 py-2.5">Source</th>
                <th className="px-4 py-2.5">Year</th>
                <th className="px-4 py-2.5">Pages</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E4E0D8]">
              {papers.slice(0, 5).map((p) => (
                <tr key={p.id} className="hover:bg-[#FAF8F5]">
                  <td className="px-5 py-3 font-medium text-[#18181B] max-w-md truncate">
                    {p.title}
                  </td>
                  <td className="px-4 py-3 font-mono-code text-[#52525B]">{p.source}</td>
                  <td className="px-4 py-3 font-mono-code">{p.publication_year || '—'}</td>
                  <td className="px-4 py-3 font-mono-code">{p.page_count || 0}</td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded bg-[#F4F1EA] border border-[#E4E0D8] font-mono-code">
                      {p.processing_status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
