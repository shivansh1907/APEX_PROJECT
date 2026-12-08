// Building blocks shared by the four report tabs (one tab per Excel workbook).
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import clsx from 'clsx'
import { ChevronLeft, ChevronRight, ChevronDown, ChevronUp, Download, FileSpreadsheet, Search, UploadCloud } from 'lucide-react'
import { api, type Filters, type RunFilters } from '../lib/api'
import { bytes, money, moneyAxis, num, pct, splitPharmacy } from '../lib/format'
import { useApp } from '../lib/state'
import Chart, { tooltipBase, type Tokens } from './Chart'
import FilterBar, { pickFilters, type FilterField } from './FilterBar'
import { Button, Card, EmptyState, InfoTip, Notice, Spinner } from './ui'

// ------------------------------------------------------------------ page shell
export interface SheetTab { key: string; label: string; sheets: string[] }

/** Header (what the workbook is + download), sheet sub-tabs, filters. Children get the active tab and the
 *  filters that apply on this page. */
export function ReportShell({ title, description, file, tabs, fields, filterNote, children }: {
  title: string; description: string; file: RegExp; tabs: SheetTab[]; fields: FilterField[]; filterNote?: string
  children: (ctx: { tab: string; runId: string; meta: RunFilters; filters: Filters }) => ReactNode
}) {
  const { runId, runs, runsLoading, filters } = useApp()
  const [sp, setSp] = useSearchParams()
  const tab = tabs.some((t) => t.key === sp.get('tab')) ? sp.get('tab')! : tabs[0].key
  const metaQ = useQuery({ queryKey: ['filters', runId], queryFn: () => api.filters(runId!), enabled: !!runId })
  const filesQ = useQuery({ queryKey: ['reports', runId], queryFn: () => api.reports(runId!), enabled: !!runId })

  if (runsLoading) return <Loading />
  if (!runs.length) {
    return (
      <EmptyState icon={<UploadCloud size={40} />} title="No data yet">
        <p>Upload this month's files to see this report.</p>
        <Link to="/upload" className="mt-4 inline-block"><Button><UploadCloud size={16} /> Upload files</Button></Link>
      </EmptyState>
    )
  }
  if (metaQ.isError) return <Notice level="error">Could not load this data: {String(metaQ.error)}</Notice>
  if (!metaQ.data || !runId) return <Loading />
  const wb = filesQ.data?.find((x) => file.test(x.name))
  const active = tabs.find((t) => t.key === tab)!

  return (
    <div className="space-y-4">
      <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 shadow-sm sm:flex-row sm:items-center sm:px-5">
        <FileSpreadsheet className="hidden shrink-0 text-good sm:block" size={28} aria-hidden />
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-semibold">{title} <span className="font-normal text-ink-2">· {metaQ.data.label}</span></h2>
          <p className="text-[13px] text-ink-2">{description}</p>
          {wb && <p className="mt-0.5 truncate text-xs text-muted">{wb.name} · {bytes(wb.size)}</p>}
        </div>
        {wb ? (
          <a href={api.reportUrl(runId, wb.name)} download className="shrink-0">
            <Button className="w-full sm:w-auto"><Download size={15} /> Download Excel</Button>
          </a>
        ) : filesQ.isSuccess ? <span className="text-xs text-muted">Workbook not made in this run</span> : null}
      </section>

      <div role="tablist" aria-label={`${title} sheets`} className="flex gap-1 overflow-x-auto overflow-y-hidden shadow-[inset_0_-1px_0_var(--border)] [scrollbar-width:none]">
        {tabs.map((t) => (
          <button key={t.key} role="tab" aria-selected={t.key === tab}
            onClick={() => setSp(t.key === tabs[0].key ? {} : { tab: t.key }, { replace: true })}
            className={clsx('shrink-0 border-b-2 px-3.5 py-2 text-sm transition-colors',
              t.key === tab ? 'border-brand font-medium text-ink' : 'border-transparent text-ink-2 hover:text-ink')}>
            {t.label}
          </button>
        ))}
      </div>
      <p className="-mt-2 text-xs text-muted">Excel sheets: {active.sheets.join(', ')}</p>

      <FilterBar meta={metaQ.data} fields={fields} note={filterNote} />
      <div role="tabpanel">{children({ tab, runId, meta: metaQ.data, filters: pickFilters(filters, fields) })}</div>
    </div>
  )
}

/** Spinner while loading; if the request failed, the error itself (never an endless spinner). */
export function Loading({ error }: { error?: unknown }) {
  if (error) return <LoadError error={error} />
  return <div className="flex justify-center p-20"><Spinner size={28} /></div>
}

export function LoadError({ error }: { error: unknown }) {
  const e = error as { message?: string; status?: number; path?: string }
  return (
    <div className="p-4">
      <Notice level="error">
        <div className="font-medium text-ink">Could not load this section.</div>
        <div className="mt-1 break-words">{e?.message ?? String(error)}</div>
        {e?.path && <div className="mt-1 font-mono text-xs text-muted">{e.status ? `${e.status} · ` : ''}{e.path}</div>}
      </Notice>
    </div>
  )
}

/** Fetches a report tab's summary numbers. */
export function useReport<T>(runId: string, key: Parameters<typeof api.reportSummary>[1], filters: Filters) {
  return useQuery({
    queryKey: ['report', runId, key, filters], queryFn: () => api.reportSummary<T>(runId, key, filters),
    placeholderData: keepPreviousData,
  })
}

// ------------------------------------------------------------------ stat tiles
export function Stat({ label, value, sub, tip }: { label: string; value: string; sub?: ReactNode; tip?: string }) {
  return (
    <div className="flex min-w-0 flex-col rounded-xl border border-line bg-surface p-4 shadow-sm">
      <div className="flex items-start gap-1.5 text-[13px] leading-snug text-ink-2">
        <span className="min-w-0">{label}</span>
        {tip && <InfoTip text={tip} />}
      </div>
      <div className="tabular mt-2 text-2xl font-semibold tracking-tight">{value}</div>
      {sub && <div className="mt-1 text-xs text-ink-2">{sub}</div>}
    </div>
  )
}

export function Stats({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">{children}</div>
}

// ------------------------------------------------------------------ chip filters (class / bucket / type)
export function Chips({ label, options, value, onChange }: {
  label: string; options: { value: string; label: string }[]; value: string; onChange: (v: string) => void
}) {
  return (
    <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={label}>
      <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-muted">{label}</span>
      {[{ value: '', label: 'All' }, ...options].map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)} aria-pressed={value === o.value}
          className={clsx('rounded-full border px-2.5 py-1 text-xs',
            value === o.value ? 'border-transparent bg-brand-soft font-medium text-brand' : 'border-line text-ink-2 hover:bg-surface-2')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

// ------------------------------------------------------------------ horizontal bars (single series)
export function BarList({ rows, height, ariaLabel, format = 'money', empty = 'Nothing to show.' }: {
  rows: { label: string; value: number; sub?: string }[]; height?: number; ariaLabel: string; format?: 'money' | 'num'; empty?: string
}) {
  const total = rows.reduce((a, r) => a + r.value, 0)
  const fmt = format === 'money' ? money : num
  const build = useCallback((t: Tokens) => ({
    animationDuration: 300,
    grid: { left: 4, right: 16, top: 4, bottom: 4, containLabel: true },
    tooltip: {
      ...tooltipBase(t), trigger: 'item',
      formatter: (p: { dataIndex: number; value: number }) => {
        const r = rows[p.dataIndex]
        return `<div style="font-weight:600">${r.label}</div>${r.sub ? `<div style="color:${t.ink2}">${r.sub}</div>` : ''}<div style="margin-top:4px"><b>${fmt(p.value)}</b> · ${pct(total ? p.value / total : null)} of total</div>`
      },
    },
    xAxis: { type: 'value', splitNumber: 3, axisLabel: { color: t.muted, fontSize: 11, formatter: format === 'money' ? moneyAxis : undefined }, splitLine: { lineStyle: { color: t.grid } } },
    yAxis: {
      type: 'category', inverse: true, data: rows.map((r) => r.label),
      axisLine: { lineStyle: { color: t.axis } }, axisTick: { show: false },
      axisLabel: { color: t.ink2, fontSize: 11, width: 170, overflow: 'truncate' },
    },
    series: [{
      type: 'bar', data: rows.map((r) => r.value), barMaxWidth: 16, barCategoryGap: '35%',
      itemStyle: { color: t.s1, borderRadius: [0, 4, 4, 0] }, emphasis: { itemStyle: { color: t.s1, opacity: 0.85 } },
    }],
  }), [rows, total, fmt, format])
  if (!rows.length) return <p className="py-12 text-center text-sm text-muted">{empty}</p>
  return <Chart build={build} height={height ?? Math.max(140, rows.length * 28 + 30)} ariaLabel={ariaLabel} />
}

// ------------------------------------------------------------------ small static table
export interface Col<R> { key: string; label: string; fmt?: Fmt; align?: 'left' | 'right'; render?: (r: R) => ReactNode; tip?: string }
export type Fmt = 'money' | 'num' | 'pct' | 'pct0' | 'signedPct' | 'date' | 'text' | 'dec1' | 'dec2' | 'pharmacy'

export function fmtValue(v: unknown, f: Fmt = 'text'): ReactNode {
  if (v == null || v === '') return <span className="text-muted">–</span>
  switch (f) {
    case 'money': return money(Number(v))
    case 'num': return num(Math.round(Number(v)))
    case 'pct': return pct(Number(v))
    case 'pct0': return pct(Number(v), 0)
    case 'signedPct': { const x = Number(v); return `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(0)}%` }
    case 'dec1': return Number(v).toLocaleString('en-IN', { maximumFractionDigits: 1, minimumFractionDigits: 1 })
    case 'dec2': return Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 2 })
    case 'date': return new Date(String(v)).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: '2-digit' })
    case 'pharmacy': { const s = splitPharmacy(String(v)); return <span><span className="font-medium">{s.name}</span> <span className="text-muted">· {s.city}</span></span> }
    default: return String(v)
  }
}

const isNum = (f?: Fmt) => !!f && !['text', 'date', 'pharmacy'].includes(f)

export function SimpleTable<R extends Record<string, unknown>>({ rows, cols, total, minWidth = 640 }: {
  rows: R[]; cols: Col<R>[]; total?: Partial<Record<string, ReactNode>>; minWidth?: number
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" style={{ minWidth }}>
        <thead>
          <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted">
            {cols.map((c, i) => (
              <th key={c.key} className={clsx('whitespace-nowrap px-3 py-2 font-medium', i === 0 && 'pl-4 sm:pl-5', i === cols.length - 1 && 'pr-4 sm:pr-5',
                (c.align ?? (isNum(c.fmt) ? 'right' : 'left')) === 'right' && 'text-right')}>
                <span className="inline-flex items-center gap-1">{c.label}{c.tip && <InfoTip text={c.tip} align="right" />}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular">
          {rows.map((r, j) => (
            <tr key={j} className="border-b border-line last:border-0 hover:bg-surface-2/60">
              {cols.map((c, i) => (
                <td key={c.key} className={clsx('whitespace-nowrap px-3 py-2', i === 0 && 'pl-4 sm:pl-5', i === cols.length - 1 && 'pr-4 sm:pr-5',
                  (c.align ?? (isNum(c.fmt) ? 'right' : 'left')) === 'right' && 'text-right')}>
                  {c.render ? c.render(r) : fmtValue(r[c.key], c.fmt)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {total && (
          <tfoot className="tabular">
            <tr className="border-t border-line font-semibold">
              {cols.map((c, i) => (
                <td key={c.key} className={clsx('whitespace-nowrap px-3 py-2', i === 0 && 'pl-4 sm:pl-5', i === cols.length - 1 && 'pr-4 sm:pr-5',
                  (c.align ?? (isNum(c.fmt) ? 'right' : 'left')) === 'right' && 'text-right')}>
                  {i === 0 ? (total[c.key] ?? 'Total') : total[c.key] ?? ''}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}

/** Sum a numeric column for a totals row. */
export const sum = <R,>(rows: R[], k: keyof R) => rows.reduce((a, r) => a + (Number(r[k]) || 0), 0)

// ------------------------------------------------------------------ server-side table (paged, sortable, searchable)
export function DataTable({ runId, table, cols, filters, eq = [], defaultSort, searchPlaceholder = 'Search item, salt, pharmacy…', toolbar, pageSize = 25 }: {
  runId: string; table: string; cols: Col<Record<string, unknown>>[]; filters: Filters; eq?: string[]
  defaultSort?: { key: string; desc: boolean }; searchPlaceholder?: string; toolbar?: ReactNode; pageSize?: number
}) {
  const [sort, setSort] = useState(defaultSort)
  const [page, setPage] = useState(0)
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')
  useEffect(() => { const t = setTimeout(() => setSearch(text.trim()), 300); return () => clearTimeout(t) }, [text])
  const key = JSON.stringify([filters, eq, search, sort])
  useEffect(() => setPage(0), [key])
  const q = useQuery({
    queryKey: ['table', runId, table, key, page, pageSize],
    queryFn: () => api.table(runId, table, { filters, eq, search: search || undefined, sort: sort?.key, desc: sort?.desc, limit: pageSize, offset: page * pageSize }),
    placeholderData: keepPreviousData,
  })
  const total = q.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const rows = useMemo(() => q.data?.rows ?? [], [q.data])
  const align = (c: Col<Record<string, unknown>>) => c.align ?? (isNum(c.fmt) ? 'right' : 'left')

  return (
    <div>
      <div className="flex flex-col gap-3 px-4 pb-3 sm:px-5 lg:flex-row lg:items-center">
        <div className="min-w-0 flex-1">{toolbar}</div>
        <label className="relative flex w-full items-center lg:w-72">
          <Search size={15} className="pointer-events-none absolute left-2.5 text-muted" aria-hidden />
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder={searchPlaceholder} aria-label="Search this table"
            className="h-9 w-full rounded-lg border border-line bg-surface pl-8 pr-2.5 text-sm text-ink placeholder:text-muted focus:outline-2 focus:outline-brand" />
        </label>
      </div>
      {q.isError ? <div className="px-4 pb-4 sm:px-5"><Notice level="error">{String(q.error)}</Notice></div> : (
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-y border-line text-left text-xs uppercase tracking-wide text-muted">
                {cols.map((c, i) => {
                  const on = sort?.key === c.key
                  return (
                    <th key={c.key} aria-sort={on ? (sort!.desc ? 'descending' : 'ascending') : undefined}
                      className={clsx('whitespace-nowrap px-3 py-2 font-medium', i === 0 && 'pl-4 sm:pl-5', i === cols.length - 1 && 'pr-4 sm:pr-5', align(c) === 'right' && 'text-right')}>
                      <button onClick={() => setSort({ key: c.key, desc: on ? !sort!.desc : isNum(c.fmt) })}
                        className={clsx('inline-flex items-center gap-0.5 uppercase hover:text-ink', on && 'text-ink')}>
                        {c.label}
                        {on ? (sort!.desc ? <ChevronDown size={13} /> : <ChevronUp size={13} />) : null}
                      </button>
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody className={clsx('tabular', q.isFetching && 'opacity-60')}>
              {rows.map((r, j) => (
                <tr key={j} className="border-b border-line last:border-0 hover:bg-surface-2/60">
                  {cols.map((c, i) => (
                    <td key={c.key} className={clsx('whitespace-nowrap px-3 py-2', i === 0 && 'pl-4 sm:pl-5', i === cols.length - 1 && 'pr-4 sm:pr-5', align(c) === 'right' && 'text-right',
                      c.key === 'item_name' && 'max-w-[260px] truncate')} title={c.key === 'item_name' ? String(r[c.key] ?? '') : undefined}>
                      {c.render ? c.render(r) : fmtValue(r[c.key], c.fmt)}
                    </td>
                  ))}
                </tr>
              ))}
              {!rows.length && !q.isLoading && (
                <tr><td colSpan={cols.length} className="py-12 text-center text-sm text-muted">No rows match.</td></tr>
              )}
            </tbody>
          </table>
          {q.isLoading && <div className="flex justify-center py-12"><Spinner /></div>}
        </div>
      )}
      <div className="flex items-center justify-between gap-2 px-4 pt-3 text-xs text-ink-2 sm:px-5">
        <span className="tabular">{total ? `${num(page * pageSize + 1)}–${num(Math.min(total, (page + 1) * pageSize))} of ${num(total)} rows` : ''}</span>
        <div className="flex items-center gap-1">
          <button onClick={() => setPage((p) => p - 1)} disabled={page === 0} aria-label="Previous page"
            className="rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronLeft size={16} /></button>
          <span className="tabular">Page {page + 1} of {num(pages)}</span>
          <button onClick={() => setPage((p) => p + 1)} disabled={page + 1 >= pages} aria-label="Next page"
            className="rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronRight size={16} /></button>
        </div>
      </div>
    </div>
  )
}

export { Card }
