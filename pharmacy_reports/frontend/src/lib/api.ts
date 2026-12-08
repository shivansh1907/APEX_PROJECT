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

// ------------------------------------------------------------------ report tabs (one per Excel workbook)
export type ReportKey = 'moving' | 'idle' | 'purchase_salt' | 'clinical' | 'forecast'
type Num = number | null

export interface TableQuery { filters?: Filters; limit?: number; offset?: number; sort?: string; desc?: boolean; search?: string; eq?: string[] }
export interface TablePage { table: string; columns: string[]; total: number; limit: number; offset: number; rows: Record<string, unknown>[] }

export interface MovingReport {
  available: boolean
  v4?: boolean
  scope?: 'overall' | 'pharmacy'
  by_pharmacy?: { pharmacy: string; city: string; items: number; value: number; a: number; b: number; c: number; fast: number; medium: number; slow: number; non_moving: number; declining: number; rising: number; stopped: number }[]
  matrix?: { abc_class: string; movement_class: string; items: number; value: number }[]
  trend?: { trend_flag: string; items: number; value: number }[]
  period_days?: number
  fast_min?: number
  medium_min?: number
  declining?: number
}

export interface IdleReport {
  available: boolean
  near_expiry_days?: number
  kpis?: { idle_value: number; idle_lines: number; items: number; expired_value: number; near_expiry_value: number; near_expiry_lines: number; transfer_value?: number; transfer_lines?: number; same_city_value?: number }
  by_pharmacy?: { pharmacy: string; city: string; lines: number; value: number; expired_value: Num; near_expiry_value: Num; transferable_value: Num }[]
  buckets?: { bucket: string; lines: number; value: number }[]
  options?: { option: string; lines: number; value: number }[]
}

export interface PurchaseSaltReport {
  available: boolean
  have_grn: boolean
  kpis?: { value: Num; lines: number; grns: number; items: number; qty: Num; bonus_units: Num }
  by_city?: { city: string; value: number; grns: number; lines: number; bonus_units: number }[]
  by_month?: { month: string; value: number }[]
  by_group?: { group_name: string; value: number; lines: number }[]
  salt_kpis?: { salts: number; value: number; salts_80: number }
  top_salts: { salt: string; value: number; qty: number; items: number }[]
}

export interface ClinicalReport {
  available: boolean
  kpis: { sales_value: number; antibiotic_value: number; antibiotic_share: Num; other_ai_value: number; admissions: number; admissions_with_antibiotic: number; pct_with_antibiotic: Num; generic_value: number; branded_value: number; generic_share: Num; generic_savings?: number; savings_pairs?: number }
  by_pharmacy: { pharmacy: string; city: string; sales_value: Num; antibiotic_value: Num; other_ai_value: Num; generic_value: Num; branded_value: Num; admissions: Num; admissions_with_antibiotic: Num; pct_with_antibiotic: Num; value_per_admission: Num }[]
  classes: { class_name: string; anti_infective: string; value: number; qty: number }[]
}

export type AccuracySummary = { lines: number; forecast_value: Num; actual_value: Num; value_wape: Num; bias: Num; in_range: Num }

export interface ForecastReport {
  available: boolean
  info?: {
    target_month: string; champion: string; rule: string; bias_factor: number; backtest_months: string[]; coverage_goal: number
    history_months: number; notes: string[]; po_notes: string[]; seconds: number; stock_complete: boolean; horizon_days: number
    service_level: Record<'A' | 'B' | 'C', number>; lead_time_days: number; review_period_days: number
  }
  kpis?: {
    forecast_value: Num; avg_3m_value: Num; p10_value: Num; p90_value: Num; series: number; items: number
    po_lines?: number; po_value?: Num; po_units?: Num; po_items?: number; capped_lines?: number; discontinued_lines?: number
    transfer_lines?: number; transfer_value?: Num; transfer_units?: Num; transfer_same_city_value?: Num
  }
  by_pharmacy?: { pharmacy: string; city: string; forecast_value: Num; avg_3m_value: Num; last_month_value: Num; po_value?: Num; po_lines?: number }[]
  by_group?: { group_name: string; forecast_value: number; avg_3m_value: number }[]
  status?: { status: string; lines: number; value: Num }[]
  history?: { month: string; label: string; value: number }[]
  backtest?: { method: string; rule: string; value_wape: number; units_wape: number; bias: number; class_a_wape: Num; class_b_wape: Num; class_c_wape: Num; reaches_goal: boolean; setting: Num; stock_months: Num; ran_out: Num; champion: boolean }[]
  accuracy?: { month: string; model: string; overall: AccuracySummary; by_pharmacy: ({ pharmacy: string } & AccuracySummary)[] } | null
}

export interface PoLine {
  line_id: number; pharmacy: string; city: string; item_cd: string; item_name: string; group_name: string; class_name: string; abc_class: string
  forecast_qty: number; p10_qty: number; p90_qty: number; horizon_demand: number; service_level: number; safety_stock: number; target_stock: number
  on_hand: number; on_order: number; transfer_in: number; net_need: number; pack_size: number; moq: number; shelf_life_months: number
  cap_qty: number; suggested_qty: number; rate: number; order_value: number; status: string
}

/** An API call that failed: keeps the address and status so the page and console can show them. */
export class ApiError extends Error {
  status: number
  path: string
  constructor(path: string, status: number, msg: string) {
    super(msg)
    this.name = 'ApiError'
    this.status = status
    this.path = path
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const method = init?.method ?? 'GET'
  let r: Response
  try {
    r = await fetch(path, init)
  } catch (e) {
    const err = new ApiError(path, 0, `Could not reach the dashboard server (${String(e)}). Is Start_Dashboard.bat still running?`)
    console.error(`[api] ${method} ${path} failed:`, err.message)
    throw err
  }
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try {
      const j = await r.json()
      if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* not JSON */ }
    const err = new ApiError(path, r.status, msg)
    console.error(`[api] ${method} ${path} -> ${r.status}:`, msg)
    throw err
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
  health: () => req<{ ok: boolean; code_changed?: boolean }>('/api/health'),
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
  reportSummary: <T,>(id: string, key: ReportKey, f: Filters) => req<T>(`/api/runs/${id}/report/${key}${qs(f)}`),
  table: (id: string, name: string, o: TableQuery) => {
    const p = new URLSearchParams(qs(o.filters ?? {}).slice(1))
    p.set('limit', String(o.limit ?? 25))
    p.set('offset', String(o.offset ?? 0))
    if (o.sort) { p.set('sort', o.sort); p.set('desc', String(o.desc ?? true)) }
    if (o.search) p.set('search', o.search)
    ;(o.eq ?? []).forEach((e) => p.append('eq', e))
    return req<TablePage>(`/api/runs/${id}/tables/${name}?${p}`)
  },
  forecastPo: (id: string, f: Filters) => req<{ rows: PoLine[]; total: number }>(`/api/runs/${id}/forecast/po${qs({ city: f.city, pharmacy: f.pharmacy })}`),
  exportPo: async (id: string, body: { format: 'xlsx' | 'csv'; edits: Record<string, number>; city?: string[]; pharmacy?: string[] }) => {
    const path = `/api/runs/${id}/forecast/po/export`
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    if (!r.ok) throw new ApiError(path, r.status, `${r.status} ${r.statusText}`)
    const name = /filename="([^"]+)"/.exec(r.headers.get('content-disposition') ?? '')?.[1] ?? `Purchase_Order.${body.format}`
    return { blob: await r.blob(), name }
  },
  reports: (id: string) => req<{ name: string; size: number }[]>(`/api/runs/${id}/reports`),
  reportUrl: (id: string, name: string) => `/api/runs/${id}/reports/${encodeURIComponent(name)}`,
  eventsUrl: (id: string) => `/api/runs/${id}/events`,
}
