import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export function getActiveUserId() {
  return localStorage.getItem('rp_user_id') || 'demo-student-001';
}

export function setActiveUserId(uid) {
  localStorage.setItem('rp_user_id', uid.trim() || 'demo-student-001');
}

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 120000,
});

api.interceptors.request.use((config) => {
  config.headers['X-User-Id'] = getActiveUserId();
  return config;
});

export function extractErrorMessage(err) {
  const data = err?.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (typeof data?.detail?.detail === 'string') return data.detail.detail;
  if (typeof data?.message === 'string') return data.message;
  return err?.message || 'Unexpected API error occurred.';
}

export function paperFileUrl(paperId) {
  return `${API_BASE}/api/papers/${paperId}/file`;
}
