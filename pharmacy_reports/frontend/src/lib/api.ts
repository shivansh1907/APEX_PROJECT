// Typed client for the Python API (api/main.py). All calls are same-origin: /api/...

export type FileKind = 'sales' | 'grn' | 'nm' | 'nm_prev' | null

export interface FileCard {
  id: string
  name: string
  role: 'main' | 'nm_prev'
  size: number
  kind: FileKind
  rows: number
  months: string[]
  stock_points: string[]
  pharmacies: string[]
  unmapped: string[]
  locations: string[]
  issues: string[]
  status: 'ok' | 'warning' | 'error'
}

export interface UploadSummary {
  expected_pharmacies: string[]
  counts: { sales: number; grn: number; nm: number; nm_prev: number; unrecognised: number }
  sales_pharmacies: string[]
  nm_pharmacies: string[]
  months: string[]
  grn_locations: string[]
  ready: boolean
  messages: { level: 'error' | 'warning'; text: string }[]
}

export interface Upload {
  id: string
  created: string
  files: Record<string, FileCard>
  summary: UploadSummary
}

export interface RunResult {
  reports: string[]
  failed: string[]
  data_check: string[]
  months: string[]
  label: string
  asof: string
  seconds: number
  warnings: { missing_pharmacies: string[]; unmapped_stock_points: string[]; problems: string[] }
}

export type RunStatus = 'queued' | 'running' | 'done' | 'done_with_problems' | 'failed' | 'interrupted'

export interface Run {
  id: string
  upload_id: string
  created: string
  finished: string | null
  status: RunStatus
  stage: string
  pct: number
  message: string
  error: string | null
  result: RunResult | null
  log?: string[]
}

export interface RunEvent {
  id: string
  status: RunStatus
  stage: string
  pct: number
  message: string
  error: string | null
  log: string[]
}

export interface RunFilters {
  months: string[]
  month_labels: string[]
  cities: string[]
  pharmacies: string[]
  pharmacy_city: Record<string, string>
  asof: string
  label: string
  tables: string[]
}

export interface Kpis {
  sales_value: number
  discount: number
  sales_lines: number
  items_sold: number
  antibiotic_share: number | null
  generic_share: number | null
  last_month_change: number | null
  idle_value?: number
  idle_lines?: number
  expired_value?: number
  expiring_90_value?: number
  near_expiry_value?: number
  transfer_value?: number
  transfer_lines?: number
  transfer_same_city_value?: number
  generic_savings?: number
}

export interface Overview {
  label: string
  asof: string
  kpis: Kpis
  monthly: { month: string; label: string; sales_value: number; ip_value: number | null; op_value: number | null; antibiotic_value: number | null }[]
  by_pharmacy: { pharmacy: string; city: string; sales_value?: number; idle_value?: number }[]
  by_city: { city: string; sales_value: number; idle_value: number }[]
}

export interface Filters {
  city?: string
  pharmacy?: string
  ip_op?: 'IP' | 'OP'
  month_from?: string
  month_to?: string
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init)
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try {
      const j = await r.json()
      if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* not JSON */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

function qs(f: Filters) {
  const p = new URLSearchParams()
  Object.entries(f).forEach(([k, v]) => { if (v) p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  newUpload: () => req<Upload>('/api/uploads', { method: 'POST' }),
  getUpload: (id: string) => req<Upload>(`/api/uploads/${id}`),
  addFiles: (id: string, files: File[], role: 'main' | 'nm_prev') => {
    const fd = new FormData()
    fd.append('role', role)
    files.forEach((f) => fd.append('files', f, f.name))
    return req<{ added: FileCard[]; skipped: { name: string; reason: string }[]; summary: UploadSummary }>(
      `/api/uploads/${id}/files`, { method: 'POST', body: fd })
  },
  removeFile: (id: string, fid: string) => req<{ summary: UploadSummary }>(`/api/uploads/${id}/files/${fid}`, { method: 'DELETE' }),
  process: (id: string, opts: { months?: string[]; asof?: string }) =>
    req<{ run_id: string }>(`/api/uploads/${id}/process`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(opts),
    }),
  runs: () => req<Run[]>('/api/runs'),
  run: (id: string) => req<Run>(`/api/runs/${id}`),
  filters: (id: string) => req<RunFilters>(`/api/runs/${id}/filters`),
  overview: (id: string, f: Filters) => req<Overview>(`/api/runs/${id}/overview${qs(f)}`),
  reports: (id: string) => req<{ name: string; size: number }[]>(`/api/runs/${id}/reports`),
  reportUrl: (id: string, name: string) => `/api/runs/${id}/reports/${encodeURIComponent(name)}`,
  eventsUrl: (id: string) => `/api/runs/${id}/events`,
}
