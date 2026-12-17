import React, { useEffect, useState } from 'react';
import { CheckCircle2, Sparkles } from 'lucide-react';
import { api, extractErrorMessage } from '../api/client';

const EMPTY_FORM = {
  full_name: '',
  education_level: '',
  academic_background: '',
  programming_skills: '',
  math_knowledge: '',
  ml_knowledge: '',
  research_interests: '',
  weekly_hours: 10,
  gpu_resources: '',
};

const CV_UNDERGRAD_PRESET = {
  full_name: 'Aarav Patel',
  education_level: '2nd Year Undergraduate (B.Tech Engineering)',
  academic_background: 'Data Structures & Algorithms, Calculus, Linear Algebra, Intro Python, Basic Neural Networks',
  programming_skills: 'Python, NumPy, PyTorch (Beginner), OpenCV',
  math_knowledge: 'Intermediate (Linear Algebra, Multivariable Calculus, Basic Probability)',
  ml_knowledge: 'Beginner-Intermediate (CNNs, Transfer Learning, Basic Training Loops)',
  research_interests: 'Computer Vision, Lightweight Object Detection, Edge AI, Surface Defect Inspection',
  weekly_hours: 10,
  gpu_resources: 'Google Colab Free (T4 16GB, 4-hr session limit)',
};

export default function ProfilePage() {
  const [form, setForm] = useState(EMPTY_FORM);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get('/api/profile')
      .then((res) => {
        const p = res.data.profile;
        setForm({
          ...p,
          programming_skills: (p.programming_skills || []).join(', '),
          research_interests: (p.research_interests || []).join(', '),
        });
      })
      .catch(() => {
        // Profile not yet created
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSavedMsg('');
    try {
      const payload = {
        full_name: form.full_name,
        education_level: form.education_level,
        academic_background: form.academic_background,
        programming_skills: form.programming_skills
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        math_knowledge: form.math_knowledge,
        ml_knowledge: form.ml_knowledge,
        research_interests: form.research_interests
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        weekly_hours: Number(form.weekly_hours),
        gpu_resources: form.gpu_resources,
      };
      await api.post('/api/profile', payload);
      setSavedMsg('Researcher profile saved. Paper discovery ranking and feasibility checks now use this profile.');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <header className="border-b border-[#E4E0D8] pb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-mono-code uppercase tracking-widest text-[#9A3412] mb-1">
            Module A • Researcher Context
          </p>
          <h2 className="font-editorial text-3xl font-semibold">Researcher Profile</h2>
          <p className="text-sm text-[#52525B] mt-1">
            Used to match prerequisite complexity during paper discovery and score research feasibility.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setForm(CV_UNDERGRAD_PRESET)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[#D6D1C7] bg-[#F4F1EA] hover:border-[#18181B] text-xs font-medium cursor-pointer"
        >
          <Sparkles className="w-3.5 h-3.5 text-[#9A3412]" />
          Load 2nd-Year CV Student Demo
        </button>
      </header>

      {loading ? (
        <div className="text-sm text-[#52525B]">Loading profile...</div>
      ) : (
        <form onSubmit={handleSubmit} className="rounded-lg border border-[#E4E0D8] bg-white p-6 space-y-5">
          {error && (
            <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-800">{error}</div>
          )}
          {savedMsg && (
            <div className="p-3 rounded border border-[#86EFAC] bg-[#DCFCE7] text-xs text-[#166534] flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" /> {savedMsg}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1">Full Name</label>
              <input
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="e.g., Aarav Patel"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Education Level</label>
              <input
                required
                value={form.education_level}
                onChange={(e) => setForm({ ...form, education_level: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="e.g., 2nd Year Undergraduate"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Academic Background</label>
            <textarea
              required
              rows={2}
              value={form.academic_background}
              onChange={(e) => setForm({ ...form, academic_background: e.target.value })}
              className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
              placeholder="Relevant coursework, labs, or prior projects"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1">
                Programming Skills (comma-separated)
              </label>
              <input
                value={form.programming_skills}
                onChange={(e) => setForm({ ...form, programming_skills: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="Python, PyTorch, OpenCV"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">
                Research Interests (comma-separated)
              </label>
              <input
                value={form.research_interests}
                onChange={(e) => setForm({ ...form, research_interests: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="Computer Vision, Object Detection"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1">Mathematics Knowledge</label>
              <input
                required
                value={form.math_knowledge}
                onChange={(e) => setForm({ ...form, math_knowledge: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="Intermediate (Linear Algebra, Calculus)"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Machine Learning Knowledge</label>
              <input
                required
                value={form.ml_knowledge}
                onChange={(e) => setForm({ ...form, ml_knowledge: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="Beginner-Intermediate (CNNs, Transfer Learning)"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1">Available Weekly Research Hours</label>
              <input
                type="number"
                min={1}
                max={100}
                required
                value={form.weekly_hours}
                onChange={(e) => setForm({ ...form, weekly_hours: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm font-mono-code focus:outline-none focus:border-[#18181B]"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">GPU & Computational Resources</label>
              <input
                required
                value={form.gpu_resources}
                onChange={(e) => setForm({ ...form, gpu_resources: e.target.value })}
                className="w-full px-3 py-2 rounded border border-[#D6D1C7] text-sm focus:outline-none focus:border-[#18181B]"
                placeholder="Google Colab Free (T4 16GB) / Local CPU"
              />
            </div>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2.5 rounded bg-[#18181B] text-[#FAF8F5] text-sm font-medium hover:bg-[#27272A] disabled:opacity-50 cursor-pointer"
            >
              {saving ? 'Saving Profile...' : 'Save Researcher Profile'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
