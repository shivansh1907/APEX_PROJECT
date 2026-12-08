import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { useQuery, keepPreviousData } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import {
  AlertTriangle, ArrowDownRight, ArrowLeftRight, ArrowUpRight, FileText, Lightbulb, Package, Pill, Sparkles, TrendingUp, UploadCloud,
} from 'lucide-react'
import { api, type Overview, type Filters } from '../lib/api'
import { money, moneyAxis, pct, signedPct, splitPharmacy } from '../lib/format'
import { useApp } from '../lib/state'
import Chart, { tooltipBase, type Tokens } from '../components/Chart'
import FilterBar from '../components/FilterBar'
import { Button, Card, EmptyState, InfoTip, Notice, Spinner, StatusIcon } from '../components/ui'

export default function OverviewPage() {
  const { runId, runs, runsLoading, filters } = useApp()
  const metaQ = useQuery({ queryKey: ['filters', runId], queryFn: () => api.filters(runId!), enabled: !!runId })
  const ovQ = useQuery({
    queryKey: ['overview', runId, filters], queryFn: () => api.overview(runId!, filters),
    enabled: !!runId, placeholderData: keepPreviousData,
  })
  const filesQ = useQuery({ queryKey: ['reports', runId], queryFn: () => api.reports(runId!), enabled: !!runId })
  const dataCheck = filesQ.data?.find((x) => x.name.startsWith('Data_Check_'))

  if (runsLoading) return <Loading />
  if (!runs.length) {
    return (
      <EmptyState icon={<UploadCloud size={40} />} title="No data yet">
        <p>Upload this month's sales, GRN and non-moving files to build the dashboard.</p>
        <Link to="/upload" className="mt-4 inline-block"><Button><UploadCloud size={16} /> Upload files</Button></Link>
      </EmptyState>
    )
  }
  if (metaQ.isError || ovQ.isError) return <Notice level="error">Could not load this data: {String(metaQ.error ?? ovQ.error)}</Notice>
  if (!metaQ.data || !ovQ.data) return <Loading error={metaQ.error ?? ovQ.error} />

  const ov = ovQ.data
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm text-ink-2">
          <span className="font-medium text-ink">{ov.label}</span> · {metaQ.data.pharmacies.length} pharmacies in {metaQ.data.cities.length} cities · stock as of {new Date(ov.asof).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}
        </p>
        <span className="flex items-center gap-3">
          {ovQ.isFetching && <span className="flex items-center gap-1.5 text-xs text-muted"><Spinner size={12} /> Updating</span>}
          {dataCheck && runId && (
            <a href={api.reportUrl(runId, dataCheck.name)} download className="inline-flex items-center gap-1 text-xs font-medium text-brand hover:underline">
              <FileText size={13} /> Data check (which files were used)
            </a>
          )}
        </span>
      </div>
      <FilterBar meta={metaQ.data} />
      <Kpis ov={ov} filters={filters} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <MonthlyCard ov={ov} />
        <Insights ov={ov} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <PharmacyBars ov={ov} metric="sales_value" title="Sales by pharmacy"
          subtitle="Net sale value in the selected period, highest first." empty="No sales for these filters." />
        <PharmacyBars ov={ov} metric="idle_value" title="Idle stock by pharmacy"
          subtitle="Value of non-moving stock today, at median sale rate." empty="No non-moving lists in this run." />
      </div>
      <CityTable ov={ov} />
    </div>
  )
}

function Loading({ error }: { error?: unknown }) {
  if (error) return <Notice level="error">Could not load this data: {String((error as Error).message ?? error)}</Notice>
  return <div className="flex justify-center p-20"><Spinner size={28} /></div>
}

// ------------------------------------------------------------------ KPI cards
function Kpi({ label, value, sub, tip, icon, delta }: {
  label: string; value: string; sub?: ReactNode; tip: string; icon: ReactNode; delta?: number | null
}) {
  return (
    <div className="flex min-w-0 flex-col rounded-xl border border-line bg-surface p-4 shadow-sm">
      <div className="flex items-start gap-1.5 text-[13px] leading-snug text-ink-2">
        <span className="mt-px text-muted">{icon}</span>
        <span className="min-w-0">{label}</span>
        <InfoTip text={tip} />
      </div>
      <div className="tabular mt-2 text-2xl font-semibold tracking-tight sm:text-[26px]">{value}</div>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-ink-2">
        {delta != null && (
          <span className={clsx('inline-flex items-center gap-0.5 font-medium', delta >= 0 ? 'text-good-text' : 'text-critical-text')}>
            {delta >= 0 ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}{signedPct(delta)}
          </span>
        )}
        {sub}
      </div>
    </div>
  )
}

function Kpis({ ov, filters }: { ov: Overview; filters: Filters }) {
  const k = ov.kpis
  const last = ov.monthly.at(-1)
  const prev = ov.monthly.at(-2)
  const hasNm = k.idle_value != null
  const stockNote = filters.ip_op || filters.month_from || filters.month_to ? ' Month and IP/OP filters do not apply: this is stock on hand today.' : ''
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Kpi label="Net sales" value={money(k.sales_value)} icon={<TrendingUp size={15} />} delta={k.last_month_change}
        sub={last && prev ? <span>{last.label} vs {prev.label}</span> : `${k.items_sold.toLocaleString('en-IN')} items sold`}
        tip="Sale value of all bills in the period, with returns subtracted. Before discount. The arrow compares the last month with the month before." />
      <Kpi label="Idle stock" value={hasNm ? money(k.idle_value) : '–'} icon={<Package size={15} />}
        sub={hasNm ? `${(k.idle_lines ?? 0).toLocaleString('en-IN')} batches` : 'No non-moving lists'}
        tip={'Stock on the non-moving lists, valued at each item’s median sale rate. Money sitting on the shelf.' + stockNote} />
      <Kpi label="Expiring in 90 days" value={hasNm ? money(k.expiring_90_value) : '–'} icon={<AlertTriangle size={15} />}
        sub={hasNm ? <span>+ {money(k.expired_value)} already expired</span> : undefined}
        tip={'Idle stock that expires within 90 days of the as-of date. Act on these first: transfer, return or use.' + stockNote} />
      <Kpi label="Can be transferred" value={hasNm ? money(k.transfer_value) : '–'} icon={<ArrowLeftRight size={15} />}
        sub={hasNm ? <span>{money(k.transfer_same_city_value)} within the same city</span> : undefined}
        tip="Idle stock that another pharmacy sells regularly. The suggested plan moves up to 3 months of the receiver's demand, earliest expiry first." />
      <Kpi label="Antibiotic share" value={pct(k.antibiotic_share)} icon={<Pill size={15} />} sub="of sale value"
        tip="Share of sale value from items whose class is on the antibiotic list in settings. A stewardship indicator - watch for rises." />
      <Kpi label="Generic share" value={pct(k.generic_share)} icon={<Sparkles size={15} />}
        sub={k.generic_savings ? <span>{money(k.generic_savings)} possible saving</span> : 'of generic + branded'}
        tip="Generic drugs as a share of generic + branded drug sales. The saving is an indicative, network-wide figure if branded items moved to the cheaper generic with the same salt and form." />
    </div>
  )
}

// ------------------------------------------------------------------ monthly chart
function MonthlyCard({ ov }: { ov: Overview }) {
  const data = ov.monthly
  const hasIP = data.some((d) => d.ip_value)
  const hasOP = data.some((d) => d.op_value)
  const build = useCallback((t: Tokens) => {
    const series = [
      hasIP && { name: 'Inpatient (IP)', key: 'ip_value' as const, color: t.s1 },
      hasOP && { name: 'Outpatient (OP)', key: 'op_value' as const, color: t.s2 },
    ].filter(Boolean) as { name: string; key: 'ip_value' | 'op_value'; color: string }[]
    return {
      animationDuration: 300,
      grid: { left: 8, right: 8, top: 36, bottom: 4, containLabel: true },
      legend: series.length > 1 ? { top: 0, left: 0, icon: 'roundRect', itemWidth: 10, itemHeight: 10, textStyle: { color: t.ink2, fontSize: 12 } } : undefined,
      tooltip: {
        ...tooltipBase(t), trigger: 'axis', axisPointer: { type: 'shadow', shadowStyle: { color: t.grid, opacity: 0.35 } },
        formatter: (ps: { axisValueLabel: string; seriesName: string; value: number; marker: string }[]) => {
          const tot = ps.reduce((a, p) => a + (p.value || 0), 0)
          return `<div style="font-weight:600;margin-bottom:4px">${ps[0]?.axisValueLabel}</div>` +
            ps.map((p) => `<div style="display:flex;gap:12px;justify-content:space-between">${p.marker}<span style="flex:1">${p.seriesName}</span><b>${money(p.value)}</b></div>`).join('') +
            (ps.length > 1 ? `<div style="display:flex;justify-content:space-between;border-top:1px solid ${t.grid};margin-top:4px;padding-top:4px"><span>Total</span><b>${money(tot)}</b></div>` : '')
        },
      },
      xAxis: {
        type: 'category', data: data.map((d) => d.label),
        axisLine: { lineStyle: { color: t.axis } }, axisTick: { show: false }, axisLabel: { color: t.muted, fontSize: 11 },
      },
      yAxis: {
        type: 'value', splitNumber: 4, axisLabel: { color: t.muted, fontSize: 11, formatter: moneyAxis },
        splitLine: { lineStyle: { color: t.grid, width: 1 } },
      },
      series: series.map((s, i) => ({
        name: s.name, type: 'bar', stack: 'sales', barMaxWidth: 28,
        data: data.map((d) => d[s.key] ?? 0),
        itemStyle: { color: s.color, borderColor: t.surface, borderWidth: 1, borderRadius: i === series.length - 1 ? [4, 4, 0, 0] : 0 },
        emphasis: { focus: 'series' },
      })),
    }
  }, [data, hasIP, hasOP])

  const best = [...data].sort((a, b) => b.sales_value - a.sales_value)[0]
  const avg = data.reduce((a, d) => a + d.sales_value, 0) / Math.max(1, data.length)
  const only = hasIP && !hasOP ? ' · inpatient only' : hasOP && !hasIP ? ' · outpatient only' : ''
  return (
    <Card title={`Monthly sales${only}`} subtitle={data.length > 1 && best ? `Average ${money(avg)} a month. Highest: ${best.label} (${money(best.sales_value)}).` : 'Net sale value by month.'}>
      {data.length ? <Chart build={build} height={300} ariaLabel="Monthly sales, inpatient and outpatient, stacked columns" />
        : <p className="py-16 text-center text-sm text-muted">No sales for these filters.</p>}
    </Card>
  )
}

// ------------------------------------------------------------------ pharmacy bars
function PharmacyBars({ ov, metric, title, subtitle, empty }: {
  ov: Overview; metric: 'sales_value' | 'idle_value'; title: string; subtitle: string; empty: string
}) {
  const rows = useMemo(() => ov.by_pharmacy.filter((r) => (r[metric] ?? 0) > 0).sort((a, b) => (b[metric] ?? 0) - (a[metric] ?? 0)), [ov, metric])
  const total = rows.reduce((a, r) => a + (r[metric] ?? 0), 0)
  const build = useCallback((t: Tokens) => ({
    animationDuration: 300,
    grid: { left: 4, right: 16, top: 4, bottom: 4, containLabel: true },
    tooltip: {
      ...tooltipBase(t), trigger: 'item',
      formatter: (p: { dataIndex: number; value: number }) => {
        const r = rows[p.dataIndex]
        const { city, name } = splitPharmacy(r.pharmacy)
        return `<div style="font-weight:600">${name}</div><div style="color:${t.ink2}">${city}</div><div style="margin-top:4px"><b>${money(p.value)}</b> · ${pct(p.value / total)} of total</div>`
      },
    },
    xAxis: { type: 'value', splitNumber: 3, axisLabel: { color: t.muted, fontSize: 11, formatter: moneyAxis }, splitLine: { lineStyle: { color: t.grid } } },
    yAxis: {
      type: 'category', inverse: true, data: rows.map((r) => { const { city, name } = splitPharmacy(r.pharmacy); return `${name} · ${city.replace('Jaipur - ', '').replace('Sawai Madhopur', 'S. Madhopur')}` }),
      axisLine: { lineStyle: { color: t.axis } }, axisTick: { show: false },
      axisLabel: { color: t.ink2, fontSize: 11, width: 175, overflow: 'truncate' },
    },
    series: [{
      type: 'bar', data: rows.map((r) => r[metric] ?? 0), barMaxWidth: 16, barCategoryGap: '35%',
      itemStyle: { color: t.s1, borderRadius: [0, 4, 4, 0] },
      emphasis: { itemStyle: { color: t.s1, opacity: 0.85 } },
    }],
  }), [rows, metric, total])

  const top = rows[0]
  return (
    <Card title={title} subtitle={top ? <>{subtitle} <span className="text-ink">{splitPharmacy(top.pharmacy).name} ({splitPharmacy(top.pharmacy).city})</span> leads with {pct((top[metric] ?? 0) / total)}.</> : subtitle}>
      {rows.length ? <Chart build={build} height={Math.max(160, rows.length * 30 + 30)} ariaLabel={`${title}, horizontal bars`} />
        : <p className="py-16 text-center text-sm text-muted">{empty}</p>}
    </Card>
  )
}

// ------------------------------------------------------------------ insights (rule-based for now; AI in Phase 5)
interface Insight { status: 'warning' | 'critical' | 'good' | 'info'; text: ReactNode }

function buildInsights(ov: Overview): Insight[] {
  const k = ov.kpis
  const out: Insight[] = []
  const name = (p: string) => { const s = splitPharmacy(p); return `${s.name} (${s.city})` }
  if (k.idle_value) {
    const top = [...ov.by_pharmacy].sort((a, b) => (b.idle_value ?? 0) - (a.idle_value ?? 0))[0]
    if (top?.idle_value) out.push({ status: 'warning', text: <><b>{name(top.pharmacy)}</b> holds the most idle stock: {money(top.idle_value)}, {pct(top.idle_value / k.idle_value)} of the network total.</> })
  }
  if (k.expiring_90_value || k.expired_value) {
    out.push({ status: 'critical', text: <><b>{money(k.expiring_90_value)}</b> of idle stock expires within 90 days{k.expired_value ? <>, and {money(k.expired_value)} has already expired</> : ''}. Transfer or return these first.</> })
  }
  if (k.transfer_value) {
    out.push({ status: 'good', text: <><b>{money(k.transfer_value)}</b> of idle stock could move to pharmacies that sell it{k.transfer_same_city_value ? <> - {money(k.transfer_same_city_value)} without leaving the city</> : ''}.</> })
  }
  if (k.last_month_change != null && ov.monthly.length >= 2) {
    const c = k.last_month_change
    const [a, b] = [ov.monthly.at(-1)!, ov.monthly.at(-2)!]
    out.push({ status: Math.abs(c) < 0.05 ? 'info' : c > 0 ? 'good' : 'warning',
      text: <>Sales in {a.label} were <b>{c >= 0 ? 'up' : 'down'} {pct(Math.abs(c))}</b> on {b.label} ({money(a.sales_value)}).</> })
  }
  if (k.generic_share != null) {
    out.push({ status: 'info', text: <>Generics are <b>{pct(k.generic_share)}</b> of drug sales{k.generic_savings ? <>. Switching branded items to the cheaper generic could save about <b>{money(k.generic_savings)}</b> (indicative)</> : ''}.</> })
  }
  return out
}

function Insights({ ov }: { ov: Overview }) {
  const items = buildInsights(ov)
  const [all, setAll] = useState(false)
  const shown = all ? items : items.slice(0, 4)
  return (
    <Card title={<span className="flex items-center gap-1.5"><Lightbulb size={16} className="text-[#b37400] dark:text-warning" /> Key insights</span>}
      subtitle="What stands out for the selected filters.">
      {items.length ? (
        <ul className="space-y-3">
          {shown.map((it, i) => (
            <li key={i} className="flex gap-2.5 text-[13px] leading-relaxed text-ink-2">
              <span className="mt-0.5"><StatusIcon status={it.status} /></span>
              <span>{it.text}</span>
            </li>
          ))}
          {items.length > 4 && (
            <li><button onClick={() => setAll((a) => !a)} className="text-[13px] font-medium text-brand hover:underline">{all ? 'Show fewer' : `Show ${items.length - 4} more`}</button></li>
          )}
        </ul>
      ) : <p className="text-sm text-muted">Nothing stands out for these filters.</p>}
    </Card>
  )
}

// ------------------------------------------------------------------ city table (also the accessible table view of the charts)
function CityTable({ ov }: { ov: Overview }) {
  const totS = ov.by_city.reduce((a, c) => a + c.sales_value, 0)
  const totI = ov.by_city.reduce((a, c) => a + c.idle_value, 0)
  const rows = [...ov.by_city].sort((a, b) => b.sales_value - a.sales_value)
  return (
    <Card title="By city" subtitle="Sales in the period and idle stock today, per city." bodyClass="px-0 sm:px-0">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted">
              <th className="px-4 py-2 font-medium sm:px-5">City</th>
              <th className="px-3 py-2 text-right font-medium">Pharmacies</th>
              <th className="px-3 py-2 text-right font-medium">Sales</th>
              <th className="px-3 py-2 text-right font-medium">Share of sales</th>
              <th className="px-4 py-2 text-right font-medium sm:px-5">Idle stock</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {rows.map((c) => (
              <tr key={c.city} className="border-b border-line last:border-0 hover:bg-surface-2/60">
                <td className="px-4 py-2.5 font-medium sm:px-5">{c.city}</td>
                <td className="px-3 py-2.5 text-right text-ink-2">{ov.by_pharmacy.filter((p) => p.city === c.city).length}</td>
                <td className="px-3 py-2.5 text-right">{money(c.sales_value)}</td>
                <td className="px-3 py-2.5 text-right text-ink-2">{pct(totS ? c.sales_value / totS : null)}</td>
                <td className="px-4 py-2.5 text-right sm:px-5">{money(c.idle_value)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="tabular">
            <tr className="border-t border-line font-semibold">
              <td className="px-4 py-2.5 sm:px-5">Total</td>
              <td className="px-3 py-2.5 text-right">{ov.by_pharmacy.length}</td>
              <td className="px-3 py-2.5 text-right">{money(totS)}</td>
              <td className="px-3 py-2.5 text-right">100%</td>
              <td className="px-4 py-2.5 text-right sm:px-5">{money(totI)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </Card>
  )
}
