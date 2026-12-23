/**
 * Centralized API client for the AI Attendance backend.
 * Base URL: http://localhost:8000 (proxied via vite.config.ts in dev)
 */

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  })
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`)
  return res.json() as Promise<T>
}

// ── Session ────────────────────────────────────────────────────────
export const api = {
  session: {
    current:   () => apiFetch('/api/session/current'),
    start:     () => apiFetch('/api/session/start',   { method: 'POST' }),
    end:       () => apiFetch('/api/session/end',     { method: 'POST' }),
    history:   () => apiFetch('/api/session/history'),
  },

  students: {
    list:      () => apiFetch('/api/students'),
    get:       (name: string) => apiFetch(`/api/students/${encodeURIComponent(name)}`),
    enroll:    (payload: unknown) => apiFetch('/api/students/enroll', { method: 'POST', body: JSON.stringify(payload) }),
    delete:    (name: string) => apiFetch(`/api/students/${encodeURIComponent(name)}`, { method: 'DELETE' }),
  },

  attendance: {
    get:       (date?: string) => apiFetch(`/api/attendance${date ? `?date=${date}` : ''}`),
    exportCsv: (date?: string) => `${API_BASE}/api/attendance/export/csv${date ? `?date=${date}` : ''}`,
    exportJson:(date?: string) => `${API_BASE}/api/attendance/export/json${date ? `?date=${date}` : ''}`,
  },

  seats: {
    current:   () => apiFetch('/api/seats'),
    getLayout: () => apiFetch('/api/seats/layout'),
    saveLayout:(layout: unknown) => apiFetch('/api/seats/layout', { method: 'POST', body: JSON.stringify(layout) }),
  },

  settings: {
    get:        () => apiFetch('/api/settings'),
    update:     (s: unknown) => apiFetch('/api/settings', { method: 'POST', body: JSON.stringify(s) }),
    setOverlay: (mode: string) => apiFetch('/api/settings/overlay', { method: 'POST', body: JSON.stringify({ mode }) }),
    setMode:    (mode: string) => apiFetch('/api/settings/mode',    { method: 'POST', body: JSON.stringify({ mode }) }),
  },

  cameras: {
    list:   () => apiFetch('/api/cameras'),
    switch: (payload: { source_type?: string; device_id?: number; stream_url?: string }) =>
      apiFetch('/api/cameras/switch', { method: 'POST', body: JSON.stringify(payload) }),
  },

  health: () => apiFetch('/api/health'),
}

export { API_BASE }
