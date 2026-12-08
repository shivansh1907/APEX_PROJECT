// Phase 2: next month's demand forecast, the suggested purchase order (editable), transfers to make before
// buying, and how accurate the forecasts have been.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { ChevronLeft, ChevronRight, Download, RotateCcw, Search } from 'lucide-react'
import { api, type Filters, type ForecastReport, type PoLine } from '../lib/api'
import { money, moneyAxis, monthLabel, num, pct, signedPct } from '../lib/format'
import Chart, { tooltipBase, type Tokens } from '../components/Chart'
import {
  BarList, Card, Chips, DataTable, Loading, LoadError, ReportShell, SimpleTable, Stat, Stats, sum, useReport, type Col,
} from '../components/report'
import { Button, Notice, Spinner } from '../components/ui'

const ABC = [{ value: 'A', label: 'A' }, { value: 'B', label: 'B' }, { value: 'C', label: 'C' }]

export default function ForecastPage() {
  return (
    <ReportShell title="Demand forecast and purchase order" file={/^Report_Forecast_PO_/}
      description="Next month's demand per item and pharmacy (with a range), the suggested purchase order, transfers to make before buying, and how accurate past forecasts were."
      tabs={[
        { key: 'summary', label: 'Summary', sheets: ['Summary'] },
        { key: 'forecast', label: 'Demand forecast', sheets: ['Forecast'] },
        { key: 'po', label: 'Purchase order', sheets: ['PO_Suggested', 'PO_By_Item'] },
        { key: 'transfers', label: 'Transfers before buying', sheets: ['Transfer_First'] },
        { key: 'accuracy', label: 'Accuracy', sheets: ['Accuracy'] },
      ]}
      fields={['city', 'pharmacy']}
      filterNote="The forecast is for next month and uses every month in the data, so month and IP/OP filters do not apply. For transfers, a pharmacy matches as sender or receiver.">
      {({ tab, runId, filters }) => tab === 'summary' ? <Summary runId={runId} filters={filters} />
        : tab === 'forecast' ? <ForecastTable runId={runId} filters={filters} />
        : tab === 'po' ? <PurchaseOrder runId={runId} filters={filters} />
        : tab === 'transfers' ? <Transfers runId={runId} filters={filters} />
        : <Accuracy runId={runId} filters={filters} />}
    </ReportShell>
  )
}

function useForecast(runId: string, filters: Filters) {
  return useReport<ForecastReport>(runId, 'forecast', filters)
}

function NotMade() {
  return <Notice level="info">This run has no forecast. Runs made before Phase 2, runs with fewer than 2 months of sales, or runs with
    <code className="mx-1">forecast.enabled</code> off in settings.json have none. Upload the files again to make one.</Notice>
}

function Checks({ info }: { info: NonNullable<ForecastReport['info']> }) {
  const lines = [...(info.notes ?? []), ...(info.po_notes ?? [])]
  if (!lines.length) return null
  return (
    <Notice level="warning">
      <div className="font-medium text-ink">Check before using the purchase order</div>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">{lines.map((l) => <li key={l}>{l}</li>)}</ul>
    </Notice>
  )
}

// ------------------------------------------------------------------ summary
function Summary({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useForecast(runId, filters)
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  if (!d.available || !d.info || !d.kpis) return <NotMade />
  const { info, kpis: k } = d
  const target = monthLabel(info.target_month)
  const change = k.avg_3m_value ? (k.forecast_value ?? 0) / k.avg_3m_value - 1 : null
  const per = d.by_pharmacy ?? []
  type P = NonNullable<ForecastReport['by_pharmacy']>[number]
  const cols: Col<P>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' },
    { key: 'avg_3m_value', label: 'Avg last 3 months', fmt: 'money' },
    { key: 'forecast_value', label: `Forecast ${target}`, fmt: 'money' },
    { key: 'change', label: 'Change', render: (r) => <span>{r.avg_3m_value ? signedPct((r.forecast_value ?? 0) / r.avg_3m_value - 1) : '–'}</span>, align: 'right' },
    { key: 'po_value', label: 'Suggested order', fmt: 'money', tip: 'Value of the suggested purchase order at sale rate.' },
    { key: 'po_lines', label: 'Order lines', fmt: 'num' },
  ]
  return (
    <div className="space-y-4">
      <Checks info={info} />
      <Stats>
        <Stat label={`Forecast demand, ${target}`} value={money(k.forecast_value)}
          sub={<>{signedPct(change)} vs last 3 months · range {money(k.p10_value)}–{money(k.p90_value)}</>}
          tip="Sum of the item x pharmacy forecasts, valued at each item's median sale rate. The range combines every line's 10th-90th percentile spread, assuming lines vary independently." />
        <Stat label="Suggested purchase order" value={money(k.po_value ?? 0)}
          sub={<>{num(k.po_lines ?? 0)} lines · {num(k.po_items ?? 0)} items · {num(info.horizon_days)} days of stock + safety</>}
          tip="Target stock (forecast over lead time + review period, plus safety stock) minus stock on hand, on order and transfers in; rounded to packs and capped by shelf life. At sale rate." />
        <Stat label="Transfers before buying" value={money(k.transfer_value ?? 0)}
          sub={<>{num(k.transfer_lines ?? 0)} moves · {money(k.transfer_same_city_value ?? 0)} within the same city</>}
          tip="Stock a pharmacy holds beyond its own target, moved to pharmacies that need it instead of buying." />
        {d.accuracy ? (
          <Stat label={`Last forecast (${monthLabel(d.accuracy.month)}) error`} value={pct(d.accuracy.overall.value_wape, 0)}
            sub={<>bias {signedPct(d.accuracy.overall.bias)} · {pct(d.accuracy.overall.in_range, 0)} of lines inside the range</>}
            tip="WAPE: total absolute error / total actual, weighted by value (lower is better). Bias: + means the forecast was too high." />
        ) : (
          <Stat label="Model used this month" value={info.champion.replace(' + bias correction', '')}
            sub={<>{info.rule}{info.bias_factor !== 1 ? ` · bias factor ${info.bias_factor.toFixed(2)}` : ''}</>}
            tip="Every month the latest months are re-forecast and the model + safety-stock rule needing the least stock for the target coverage is used." />
        )}
      </Stats>
      <div className="grid gap-4 lg:grid-cols-5">
        <Card title="Monthly demand and next month's forecast" subtitle="Units sold x median sale rate, so history and forecast compare. The bar shows the forecast range." className="lg:col-span-3">
          <HistoryChart rows={d.history ?? []} target={target} f={k.forecast_value ?? 0} lo={k.p10_value ?? 0} hi={k.p90_value ?? 0} />
        </Card>
        <Card title="Forecast by group" subtitle={`Forecast value for ${target}.`} className="lg:col-span-2">
          <BarList ariaLabel="Forecast value by item group, horizontal bars"
            rows={(d.by_group ?? []).map((g) => ({ label: g.group_name, value: g.forecast_value ?? 0, sub: `3-month average ${money(g.avg_3m_value)}` }))} />
        </Card>
      </div>
      <Card title="By pharmacy" bodyClass="px-0 sm:px-0">
        <SimpleTable rows={per} cols={cols} total={{
          pharmacy: 'Total', avg_3m_value: money(sum(per, 'avg_3m_value')), forecast_value: money(sum(per, 'forecast_value')),
          change: signedPct(sum(per, 'avg_3m_value') ? sum(per, 'forecast_value') / sum(per, 'avg_3m_value') - 1 : null),
          po_value: money(sum(per, 'po_value')), po_lines: num(sum(per, 'po_lines')),
        }} />
      </Card>
      <Card title="How the forecast is made" subtitle={`Model: ${info.champion} · safety-stock rule: ${info.rule}`}>
        <ul className="list-disc space-y-1 pl-5 text-sm text-ink-2">
          <li>Every run re-forecasts {info.backtest_months.map(monthLabel).join(', ') || 'the latest months'} from the months before them, with random forest, XGBoost (bias-corrected) and the 3-month moving average.
            The combination needing the least stock to cover {pct(info.coverage_goal, 0)} of demand is used (see the Accuracy tab).</li>
          <li>Target stock = forecast over {info.lead_time_days} days lead time + {info.review_period_days} days review period, plus safety stock so that
            A / B / C items would have had {pct(info.service_level.A, 0)} / {pct(info.service_level.B, 0)} / {pct(info.service_level.C, 0)} of demand value served.</li>
          <li>Items a pharmacy never sold are forecast 0 there; the item-level view (Purchase order → by item) and transfers cover them.</li>
          <li>Values are at sale rate: the data has no purchase cost. Settings: <code>settings.json → forecast</code>.</li>
        </ul>
      </Card>
    </div>
  )
}

function HistoryChart({ rows, target, f, lo, hi }: { rows: { label: string; value: number }[]; target: string; f: number; lo: number; hi: number }) {
  const build = useCallback((t: Tokens) => {
    const cats = [...rows.map((r) => r.label), target]
    const hist = [...rows.map((r) => r.value), null]
    const fc = [...rows.map((_, i) => (i === rows.length - 1 ? rows[i].value : null)), f]
    return {
      animationDuration: 300,
      grid: { left: 8, right: 16, top: 24, bottom: 8, containLabel: true },
      legend: { top: 0, right: 0, textStyle: { color: t.ink2, fontSize: 11 }, itemWidth: 14, itemHeight: 8 },
      tooltip: { ...tooltipBase(t), trigger: 'axis', valueFormatter: (v: number | null) => (v == null ? '–' : money(v)) },
      xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: t.axis } }, axisTick: { show: false }, axisLabel: { color: t.ink2, fontSize: 11 } },
      yAxis: { type: 'value', splitNumber: 4, axisLabel: { color: t.muted, fontSize: 11, formatter: moneyAxis }, splitLine: { lineStyle: { color: t.grid } } },
      series: [
        { name: 'Actual', type: 'line', data: hist, symbolSize: 5, lineStyle: { width: 2, color: t.s1 }, itemStyle: { color: t.s1 } },
        { name: 'Forecast', type: 'line', data: fc, symbolSize: 7, lineStyle: { width: 2, type: 'dashed', color: t.s2 }, itemStyle: { color: t.s2 }, z: 3 },
        {
          name: 'Range (P10–P90)', type: 'bar', stack: 'range', data: [...rows.map(() => null), lo], barWidth: 14,
          itemStyle: { color: 'transparent' }, tooltip: { show: false }, emphasis: { disabled: true },
        },
        {
          name: 'Range (P10–P90)', type: 'bar', stack: 'range', data: [...rows.map(() => null), hi - lo], barWidth: 14,
          itemStyle: { color: t.s2, opacity: 0.18, borderRadius: 3 }, tooltip: { show: false }, emphasis: { disabled: true },
        },
      ],
    }
  }, [rows, target, f, lo, hi])
  if (!rows.length) return <p className="py-16 text-center text-sm text-muted">No sales for these filters.</p>
  return <Chart build={build} height={280} ariaLabel={`Monthly demand value with the forecast for ${target} and its range`} />
}

// ------------------------------------------------------------------ demand forecast table
function ForecastTable({ runId, filters }: { runId: string; filters: Filters }) {
  const [abc, setAbc] = useState('')
  const q = useForecast(runId, filters)
  if (q.isError) return <LoadError error={q.error} />
  if (q.data && !q.data.available) return <NotMade />
  const target = q.data?.info ? monthLabel(q.data.info.target_month) : 'next month'
  return (
    <Card title={`Demand forecast for ${target}`} bodyClass="px-0 sm:px-0"
      subtitle="One row per item and pharmacy. Low / high = 10th / 90th percentile: about 8 in 10 months should land between them.">
      <DataTable runId={runId} table="forecast" filters={filters} eq={abc ? [`abc_class:${abc}`] : []} defaultSort={{ key: 'forecast_value', desc: true }}
        toolbar={<Chips label="ABC" value={abc} onChange={setAbc} options={ABC} />}
        cols={[
          { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
          { key: 'abc_class', label: 'ABC' }, { key: 'avg_3m_qty', label: 'Avg 3 months', fmt: 'dec1' },
          { key: 'last_month_qty', label: 'Last month', fmt: 'num' },
          { key: 'forecast_qty', label: 'Forecast', fmt: 'dec1' },
          { key: 'p10_qty', label: 'Range', render: (r) => <span className="text-ink-2">{fmt1(r.p10_qty)}–{fmt1(r.p90_qty)}</span>, align: 'right' },
          { key: 'change_vs_3m', label: 'Change', fmt: 'signedPct' },
          { key: 'forecast_value', label: 'Value', fmt: 'money' },
        ]} />
    </Card>
  )
}

const fmt1 = (v: unknown) => (v == null ? '–' : Number(v).toLocaleString('en-IN', { maximumFractionDigits: 1 }))

// ------------------------------------------------------------------ purchase order (editable)
const PAGE = 25

function PurchaseOrder({ runId, filters }: { runId: string; filters: Filters }) {
  const [view, setView] = useState<'pharmacy' | 'item'>('pharmacy')
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Chips label="View" value={view === 'item' ? 'item' : ''} onChange={(v) => setView(v === 'item' ? 'item' : 'pharmacy')}
          options={[{ value: 'item', label: 'By item (central buying)' }]} />
        <span className="text-xs text-muted">"All" = one line per pharmacy, with quantities you can change.</span>
      </div>
      {view === 'item' ? (
        <Card title="Purchase order by item" subtitle="All pharmacies together: order centrally, then split by pharmacy. Built from the suggested pharmacy lines (your edits are not included)." bodyClass="px-0 sm:px-0">
          <DataTable runId={runId} table="po_by_item" filters={{}} defaultSort={{ key: 'order_value', desc: true }}
            cols={[
              { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' }, { key: 'group_name', label: 'Group' },
              { key: 'pharmacies', label: 'Pharmacies', fmt: 'num' }, { key: 'forecast_qty', label: 'Forecast / month', fmt: 'dec1' },
              { key: 'transfer_in', label: 'Transfer in', fmt: 'num' }, { key: 'suggested_qty', label: 'Order qty', fmt: 'num' },
              { key: 'order_value', label: 'Value', fmt: 'money' },
            ]} />
        </Card>
      ) : <PoEditor runId={runId} filters={filters} />}
    </div>
  )
}

function useEdits(runId: string) {
  const key = `po-edits:${runId}`
  const [edits, setEdits] = useState<Record<string, number>>(() => {
    try { return JSON.parse(localStorage.getItem(key) ?? '{}') } catch { return {} }
  })
  useEffect(() => { localStorage.setItem(key, JSON.stringify(edits)) }, [key, edits])
  return [edits, setEdits] as const
}

function PoEditor({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useQuery({ queryKey: ['po', runId, filters], queryFn: () => api.forecastPo(runId, filters) })
  const fq = useForecast(runId, filters)
  const [edits, setEdits] = useEdits(runId)
  const [text, setText] = useState('')
  const [abc, setAbc] = useState('')
  const [page, setPage] = useState(0)
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => setPage(0), [text, abc, filters])

  const rows = useMemo(() => {
    const s = text.trim().toLowerCase()
    return (q.data?.rows ?? []).filter((r) => (!abc || r.abc_class === abc) &&
      (!s || [r.item_cd, r.item_name, r.pharmacy, r.group_name].some((x) => String(x ?? '').toLowerCase().includes(s))))
  }, [q.data, text, abc])
  if (q.isError) return <LoadError error={q.error} />
  if (fq.data && !fq.data.available) return <NotMade />
  if (!q.data) return <Loading />

  const qtyOf = (r: PoLine) => edits[r.line_id] ?? r.suggested_qty
  const all = q.data.rows
  const total = all.reduce((a, r) => a + qtyOf(r) * r.rate, 0)
  const suggested = all.reduce((a, r) => a + r.order_value, 0)
  const nEdited = all.filter((r) => edits[r.line_id] != null && edits[r.line_id] !== r.suggested_qty).length
  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const shown = rows.slice(page * PAGE, (page + 1) * PAGE)
  const setQty = (r: PoLine, v: string) => {
    const n = Math.max(0, Math.round(Number(v) || 0))
    setEdits((e) => {
      const next = { ...e }
      if (n === r.suggested_qty) delete next[r.line_id]
      else next[r.line_id] = n
      return next
    })
  }
  const download = async (format: 'xlsx' | 'csv') => {
    setBusy(format); setErr(null)
    try {
      const { blob, name } = await api.exportPo(runId, {
        format, edits, city: filters.city ? [filters.city] : undefined, pharmacy: filters.pharmacy ? [filters.pharmacy] : undefined,
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = name; a.click()
      URL.revokeObjectURL(url)
    } catch (e) { setErr(String((e as Error).message ?? e)) } finally { setBusy(null) }
  }

  return (
    <div className="space-y-3">
      {fq.data?.info && <Checks info={fq.data.info} />}
      <Stats>
        <Stat label="Order value (with your changes)" value={money(total)} sub={<>suggested {money(suggested)} · at sale rate</>} />
        <Stat label="Order lines" value={num(all.filter((r) => qtyOf(r) > 0).length)} sub={<>{num(nEdited)} changed by you</>} />
      </Stats>
      <Card title="Suggested purchase order" bodyClass="px-0 sm:px-0"
        subtitle="Change any order quantity; changes are kept in this browser for this run and go into the export."
        action={
          <div className="flex flex-wrap gap-2">
            {nEdited > 0 && <Button variant="ghost" onClick={() => setEdits({})}><RotateCcw size={14} /> Undo changes</Button>}
            <Button variant="secondary" onClick={() => download('csv')} disabled={!!busy}>{busy === 'csv' ? <Spinner /> : <Download size={14} />} CSV</Button>
            <Button onClick={() => download('xlsx')} disabled={!!busy}>{busy === 'xlsx' ? <Spinner /> : <Download size={14} />} Excel for supplier</Button>
          </div>
        }>
        {err && <div className="px-4 pb-3 sm:px-5"><Notice level="error">Export failed: {err}</Notice></div>}
        <div className="flex flex-col gap-3 px-4 pb-3 sm:px-5 lg:flex-row lg:items-center">
          <div className="min-w-0 flex-1"><Chips label="ABC" value={abc} onChange={setAbc} options={ABC} /></div>
          <label className="relative flex w-full items-center lg:w-72">
            <Search size={15} className="pointer-events-none absolute left-2.5 text-muted" aria-hidden />
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Search item, pharmacy…" aria-label="Search the purchase order"
              className="h-9 w-full rounded-lg border border-line bg-surface pl-8 pr-2.5 text-sm text-ink placeholder:text-muted focus:outline-2 focus:outline-brand" />
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-sm">
            <thead>
              <tr className="border-y border-line text-left text-xs uppercase tracking-wide text-muted">
                {['Pharmacy', 'Item', 'Name', 'ABC', 'Forecast / mo', 'Target stock', 'On hand', 'Transfer in', 'Suggested', 'Order qty', 'Value', 'Status'].map((h, i) => (
                  <th key={h} className={clsx('whitespace-nowrap px-3 py-2 font-medium', i === 0 && 'pl-4 sm:pl-5', i >= 4 && i <= 10 && 'text-right')}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="tabular">
              {shown.map((r) => {
                const v = qtyOf(r)
                const changed = edits[r.line_id] != null && edits[r.line_id] !== r.suggested_qty
                return (
                  <tr key={r.line_id} className="border-b border-line last:border-0 hover:bg-surface-2/60">
                    <td className="whitespace-nowrap px-3 py-1.5 pl-4 sm:pl-5">{r.pharmacy.split(' | ')[1] ?? r.pharmacy} <span className="text-muted">· {r.city}</span></td>
                    <td className="whitespace-nowrap px-3 py-1.5">{r.item_cd}</td>
                    <td className="max-w-[220px] truncate px-3 py-1.5" title={r.item_name}>{r.item_name}</td>
                    <td className="px-3 py-1.5">{r.abc_class}</td>
                    <td className="px-3 py-1.5 text-right">{fmt1(r.forecast_qty)}</td>
                    <td className="px-3 py-1.5 text-right" title={`Demand over horizon ${fmt1(r.horizon_demand)} + safety ${fmt1(r.safety_stock)}`}>{fmt1(r.target_stock)}</td>
                    <td className="px-3 py-1.5 text-right">{num(r.on_hand)}</td>
                    <td className="px-3 py-1.5 text-right">{num(r.transfer_in)}</td>
                    <td className="px-3 py-1.5 text-right text-ink-2">{num(r.suggested_qty)}</td>
                    <td className="px-3 py-1 text-right">
                      <input type="number" min={0} step={r.pack_size || 1} value={v} onChange={(e) => setQty(r, e.target.value)}
                        aria-label={`Order quantity for ${r.item_cd} at ${r.pharmacy}`}
                        className={clsx('h-8 w-20 rounded-md border bg-surface px-2 text-right text-sm', changed ? 'border-brand font-semibold text-brand' : 'border-line')} />
                    </td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-right">{money(v * r.rate)}</td>
                    <td className="whitespace-nowrap px-3 py-1.5 pr-4 text-xs text-ink-2 sm:pr-5">{r.status}</td>
                  </tr>
                )
              })}
              {!shown.length && <tr><td colSpan={12} className="py-12 text-center text-sm text-muted">No order lines match.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between gap-2 px-4 pt-3 text-xs text-ink-2 sm:px-5">
          <span className="tabular">{rows.length ? `${num(page * PAGE + 1)}–${num(Math.min(rows.length, (page + 1) * PAGE))} of ${num(rows.length)} lines` : ''}</span>
          <div className="flex items-center gap-1">
            <button onClick={() => setPage((p) => p - 1)} disabled={page === 0} aria-label="Previous page" className="rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronLeft size={16} /></button>
            <span className="tabular">Page {page + 1} of {num(pages)}</span>
            <button onClick={() => setPage((p) => p + 1)} disabled={page + 1 >= pages} aria-label="Next page" className="rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronRight size={16} /></button>
          </div>
        </div>
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ transfers before buying
function Transfers({ runId, filters }: { runId: string; filters: Filters }) {
  const [type, setType] = useState('')
  const q = useForecast(runId, filters)
  if (q.data && !q.data.available) return <NotMade />
  return (
    <Card title="Transfers before buying" bodyClass="px-0 sm:px-0"
      subtitle="Stock a pharmacy holds beyond its own target stock, sent where the forecast needs it: same city first, earliest expiry first. These units are taken off the purchase order.">
      <DataTable runId={runId} table="transfer_first" filters={filters} eq={type ? [`type:${type}`] : []} defaultSort={{ key: 'value', desc: true }}
        toolbar={<Chips label="Type" value={type} onChange={setType} options={[{ value: 'Same city', label: 'Same city' }, { value: 'Inter-city', label: 'Inter-city' }]} />}
        cols={[
          { key: 'from_pharmacy', label: 'From', fmt: 'pharmacy' }, { key: 'to_pharmacy', label: 'To', fmt: 'pharmacy' },
          { key: 'type', label: 'Type' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
          { key: 'batch', label: 'Batch' }, { key: 'expiry', label: 'Expiry', fmt: 'date' },
          { key: 'qty', label: 'Qty to move', fmt: 'num' }, { key: 'receiver_forecast', label: 'Receiver forecast / mo', fmt: 'dec1' },
          { key: 'value', label: 'Value', fmt: 'money' },
        ]} />
    </Card>
  )
}

// ------------------------------------------------------------------ accuracy
function Accuracy({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useForecast(runId, filters)
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  if (!d.available || !d.info) return <NotMade />
  const a = d.accuracy
  type B = NonNullable<ForecastReport['backtest']>[number]
  const bcols: Col<B>[] = [
    { key: 'method', label: 'Method', render: (r) => <span className={clsx(r.champion && 'font-semibold')}>{r.method}{r.champion && <span className="ml-1.5 rounded bg-brand-soft px-1.5 py-0.5 text-[10px] font-medium uppercase text-brand">used</span>}</span> },
    { key: 'rule', label: 'Safety-stock rule' },
    { key: 'value_wape', label: 'Error (value WAPE)', fmt: 'pct0' },
    { key: 'bias', label: 'Bias', fmt: 'signedPct' },
    { key: 'class_a_wape', label: 'Error, A items', fmt: 'pct0' },
    { key: 'stock_months', label: `Stock for ${pct(d.info.coverage_goal, 0)} cover (months)`, fmt: 'dec2', tip: 'Average stock held, in months of demand, in a month-by-month simulation that orders up to the forecast plus the rule\'s buffer. Lower = cheaper for the same service.' },
    { key: 'ran_out', label: 'Ran out', fmt: 'pct0', tip: 'Share of item-months with demand where stock ran out.' },
  ]
  type P = NonNullable<NonNullable<ForecastReport['accuracy']>['by_pharmacy']>[number]
  const pcols: Col<P>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' }, { key: 'lines', label: 'Lines', fmt: 'num' },
    { key: 'forecast_value', label: 'Forecast', fmt: 'money' }, { key: 'actual_value', label: 'Actual', fmt: 'money' },
    { key: 'value_wape', label: 'Error (WAPE)', fmt: 'pct0' }, { key: 'bias', label: 'Bias', fmt: 'signedPct' },
    { key: 'in_range', label: 'Inside range', fmt: 'pct0' },
  ]
  return (
    <div className="space-y-4">
      {a ? (
        <>
          <Stats>
            <Stat label={`Forecast for ${monthLabel(a.month)}: error`} value={pct(a.overall.value_wape, 0)} sub={<>value WAPE · model {a.model}</>}
              tip="Total absolute error / total actual, weighted by value. Item x pharmacy level, so month-to-month chance is included." />
            <Stat label="Bias" value={signedPct(a.overall.bias)} sub="+ = forecast too high" />
            <Stat label="Inside the forecast range" value={pct(a.overall.in_range, 0)} sub="of item x pharmacy lines (aim: about 80%)" />
            <Stat label="Forecast vs actual" value={money(a.overall.actual_value)} sub={<>actual · forecast {money(a.overall.forecast_value)}</>} />
          </Stats>
          <Card title={`Last forecast against actual sales, by pharmacy (${monthLabel(a.month)})`} bodyClass="px-0 sm:px-0">
            <SimpleTable rows={a.by_pharmacy} cols={pcols} />
          </Card>
          <Card title="Largest misses" subtitle="Item x pharmacy lines with the biggest error by value." bodyClass="px-0 sm:px-0">
            <DataTable runId={runId} table="forecast_accuracy" filters={filters} defaultSort={{ key: 'abs_error_value', desc: true }}
              cols={[
                { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
                { key: 'abc_class', label: 'ABC' }, { key: 'forecast_qty', label: 'Forecast', fmt: 'dec1' },
                { key: 'actual_qty', label: 'Actual', fmt: 'num' }, { key: 'in_range', label: 'In range', render: (r) => <span>{r.in_range ? 'Yes' : 'No'}</span> },
                { key: 'abs_error_value', label: 'Error value', fmt: 'money' },
              ]} />
          </Card>
        </>
      ) : (
        <Notice level="info">No earlier forecast covers a month in this data yet. Each run keeps its forecast; the next upload with {monthLabel(d.info.target_month)} sales scores it here.</Notice>
      )}
      <Card title={`Champion / challenger backtest (${d.info.backtest_months.map(monthLabel).join(', ')})`} bodyClass="px-0 sm:px-0"
        subtitle={`Each month re-forecast from the months before it. The combination needing the least stock to cover ${pct(d.info.coverage_goal, 0)} of demand is used. Network-wide (filters do not apply).`}>
        {d.backtest?.length ? <SimpleTable rows={d.backtest} cols={bcols} minWidth={820} /> : <p className="px-5 py-6 text-sm text-muted">Too few months for a backtest.</p>}
      </Card>
    </div>
  )
}
