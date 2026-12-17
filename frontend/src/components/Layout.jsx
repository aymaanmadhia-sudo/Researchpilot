import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  BookOpen,
  Compass,
  FolderKanban,
  GitCompare,
  Gauge,
  LayoutDashboard,
  Network,
  UserCheck,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-react';
import { api, getActiveUserId, setActiveUserId } from '../api/client';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/discover', label: 'Discover Papers', icon: Compass },
  { to: '/library', label: 'My Library', icon: FolderKanban },
  { to: '/reader', label: 'AI Paper Reader', icon: BookOpen },
  { to: '/compare', label: 'Compare Papers', icon: GitCompare },
  { to: '/gaps', label: 'Research Gap Explorer', icon: Network },
  { to: '/feasibility', label: 'Feasibility', icon: Gauge },
  { to: '/profile', label: 'Researcher Profile', icon: UserCheck },
];

export default function Layout() {
  const [health, setHealth] = useState(null);
  const [userId, setUserId] = useState(getActiveUserId());

  useEffect(() => {
    api.get('/api/health').then((res) => setHealth(res.data)).catch(() => setHealth(null));
  }, []);

  const handleUserSwitch = (e) => {
    const val = e.target.value;
    setUserId(val);
    setActiveUserId(val);
  };

  return (
    <div className="min-h-screen flex bg-[#FAF8F5] text-[#18181B]">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-[#E4E0D8] bg-[#F4F1EA] flex flex-col justify-between">
        <div>
          <div className="px-5 py-5 border-b border-[#E4E0D8]">
            <div className="flex items-center gap-2">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded border border-[#18181B] bg-[#18181B] text-[#FAF8F5] text-xs font-mono-code font-semibold">
                RP
              </span>
              <div>
                <h1 className="font-editorial text-lg font-semibold leading-tight tracking-tight">
                  ResearchPilot
                </h1>
                <p className="text-[11px] text-[#52525B] uppercase tracking-wider">
                  Literature & Gap Workbench
                </p>
              </div>
            </div>
          </div>

          <nav className="p-3 space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
                    isActive
                      ? 'bg-[#18181B] text-[#FAF8F5] font-medium'
                      : 'text-[#3F3F46] hover:bg-[#EAE5DC] hover:text-[#18181B]'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="p-4 border-t border-[#E4E0D8] space-y-3 text-xs">
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-[#71717A] mb-1">
              Workspace Owner ID
            </label>
            <input
              type="text"
              value={userId}
              onChange={handleUserSwitch}
              className="w-full px-2.5 py-1.5 rounded border border-[#D6D1C7] bg-[#FAF8F5] font-mono-code text-xs focus:outline-none focus:border-[#18181B]"
              placeholder="demo-student-001"
            />
          </div>

          {health && (
            <div className="rounded border border-[#E4E0D8] bg-[#FAF8F5] p-2.5 space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[#52525B]">Gemini API</span>
                {health.gemini_configured ? (
                  <span className="inline-flex items-center gap-1 text-[#166534] font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Ready
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-[#9A3412] font-medium">
                    <AlertTriangle className="w-3.5 h-3.5" /> Key Missing
                  </span>
                )}
              </div>
              <div className="flex items-center justify-between text-[#52525B]">
                <span>Vector Store</span>
                <span className="font-mono-code text-[11px]">
                  {health.faiss_available ? 'FAISS' : 'NumPy'}
                </span>
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        {health && !health.gemini_configured && (
          <div className="bg-[#FEF3C7] border-b border-[#F59E0B]/40 px-6 py-2 text-xs text-[#92400E] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              <strong>GEMINI_API_KEY is not configured in .env.</strong> Discovery, PDF ingestion, FAISS/BM25 indexing, and rule-based feasibility scoring work normally, while LLM-synthesized RAG answers, comparisons, gap questions, and explanations require a valid key.
            </span>
          </div>
        )}
        <div className="max-w-7xl mx-auto px-6 py-7">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
