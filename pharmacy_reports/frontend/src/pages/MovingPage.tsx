// Report 1: ABC class (by value) and movement class (by how often items sell).
import { useState } from 'react'
import clsx from 'clsx'
import type { Filters, MovingReport } from '../lib/api'
import { money, num, pct } from '../lib/format'
import {
  Card, Chips, DataTable, Loading, ReportShell, SimpleTable, Stat, Stats, sum, useReport, type Col,
} from '../components/report'
import { Notice } from '../components/ui'

const ABC = ['A', 'B', 'C']
const MOVE = ['Fast', 'Medium', 'Slow', 'Non-moving']

export default function MovingPage() {
  return (
    <ReportShell title="ABC and fast / slow moving" file={/^Report_1_/}
      description="ABC class by sale value, movement class by how often each item sells, trends and declining items, per pharmacy and overall."
      tabs={[
        { key: 'summary', label: 'Summary', sheets: ['Summary', 'Sales_PharmacyMonth'] },
        { key: 'items', label: 'Items', sheets: ['Item_by_Pharmacy', 'Item_Overall'] },
        { key: 'declining', label: 'Declining items', sheets: ['Declining_Items'] },
      ]}
      fields={['city', 'pharmacy']}
      filterNote="Classes are worked out over the whole period, so month and IP/OP filters do not apply here.">
      {({ tab, runId, filters }) => tab === 'summary' ? <Summary runId={runId} filters={filters} />
        : tab === 'items' ? <Items runId={runId} filters={filters} />
          : <Declining runId={runId} />}
    </ReportShell>
  )
}

function useMoving(runId: string, filters: Filters) {
  return useReport<MovingReport>(runId, 'moving', filters)
}

function OldRun() {
  return <Notice level="warning">This run was processed before the ABC / movement update. Process the files again to see ABC class and movement by frequency.</Notice>
}

// ------------------------------------------------------------------ summary
function Summary({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useMoving(runId, filters)
  const [measure, setMeasure] = useState<'items' | 'value'>('items')
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  if (!d.available) return <Notice level="info">No sales data in this run.</Notice>
  if (!d.v4) return <OldRun />
  const m = d.matrix ?? []
  const cell = (a: string | null, mv: string | null, k: 'items' | 'value') =>
    m.filter((x) => (a == null || x.abc_class === a) && (mv == null || x.movement_class === mv)).reduce((s, x) => s + x[k], 0)
  const totItems = cell(null, null, 'items')
  const totVal = cell(null, null, 'value')
  const scope = d.scope === 'overall' ? 'all pharmacies combined' : 'within each selected pharmacy'
  const fmt = (v: number) => (measure === 'items' ? num(v) : money(v))
  const per = d.by_pharmacy ?? []
  type P = NonNullable<MovingReport['by_pharmacy']>[number]
  const cols: Col<P>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' },
    { key: 'items', label: 'Items sold', fmt: 'num' },
    { key: 'value', label: 'Net sale value', fmt: 'money' },
    { key: 'a', label: 'A', fmt: 'num' }, { key: 'b', label: 'B', fmt: 'num' }, { key: 'c', label: 'C', fmt: 'num' },
    { key: 'fast', label: 'Fast', fmt: 'num' }, { key: 'medium', label: 'Medium', fmt: 'num' },
    { key: 'slow', label: 'Slow', fmt: 'num' }, { key: 'non_moving', label: 'Non-moving', fmt: 'num' },
    { key: 'declining', label: 'Declining', fmt: 'num' }, { key: 'rising', label: 'Rising', fmt: 'num' }, { key: 'stopped', label: 'Stopped', fmt: 'num' },
  ]
  const totals = Object.fromEntries(cols.slice(1).map((c) => [c.key, c.fmt === 'money' ? money(sum(per, c.key as keyof P)) : num(sum(per, c.key as keyof P))]))
  const trendN = (f: string) => d.trend?.find((t) => t.trend_flag === f)?.items ?? 0

  return (
    <div className="space-y-4">
      <Stats>
        <Stat label="A items (top 80% of value)" value={num(cell('A', null, 'items'))}
          sub={<>{pct(totVal ? cell('A', null, 'value') / totVal : null)} of sale value · {scope}</>}
          tip="ABC class by value: items sorted by sale value; A = the items that make up the first 80% of value, B = the next 15%, C = the rest and any item with no net sales." />
        <Stat label="Fast movers" value={num(cell(null, 'Fast', 'items'))}
          sub={<>sold on {pct(d.fast_min, 0)}+ of the {d.period_days} days</>}
          tip={`Movement by frequency: share of days in the period with at least one sale. Fast ≥ ${pct(d.fast_min, 0)}, Medium ≥ ${pct(d.medium_min, 0)}, otherwise Slow. Non-moving = no net sales. Thresholds are in settings.json and on the Excel Summary sheet.`} />
        <Stat label="Slow movers" value={num(cell(null, 'Slow', 'items'))}
          sub={<>{num(cell('A', 'Slow', 'items'))} of them are A items</>}
          tip="Slow = sold on fewer than the Medium share of days. Slow A items sell rarely but in large value: check they are not over-stocked." />
        <Stat label="Declining items" value={num(trendN('Declining'))}
          sub={<>{num(trendN('Stopped'))} stopped · {num(trendN('Rising'))} rising</>}
          tip="Later half of the months vs the earlier half: Declining = down 30% or more, Stopped = no sales in the later half. Needs at least 2 months of data." />
      </Stats>

      <Card title="ABC class against movement class" subtitle={`Items ${scope}. A-Fast are the core lines; A-Slow and C-Fast deserve a look.`}
        action={
          <div className="flex rounded-lg border border-line p-0.5 text-sm" role="group" aria-label="Measure">
            {(['items', 'value'] as const).map((k) => (
              <button key={k} onClick={() => setMeasure(k)} aria-pressed={measure === k}
                className={clsx('rounded-md px-2.5 py-1', measure === k ? 'bg-brand-soft font-medium text-brand' : 'text-ink-2 hover:bg-surface-2')}>
                {k === 'items' ? 'Items' : 'Sale value'}
              </button>
            ))}
          </div>
        } bodyClass="px-0 sm:px-0">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead>
              <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <th className="px-4 py-2 text-left font-medium sm:px-5">ABC \ Movement</th>
                {MOVE.map((mv) => <th key={mv} className="px-3 py-2 text-right font-medium">{mv}</th>)}
                <th className="px-4 py-2 text-right font-medium sm:px-5">Total</th>
              </tr>
            </thead>
            <tbody className="tabular">
              {ABC.map((a) => (
                <tr key={a} className="border-b border-line">
                  <td className="px-4 py-2.5 font-medium sm:px-5">{a}</td>
                  {MOVE.map((mv) => {
                    const v = cell(a, mv, measure)
                    const share = measure === 'items' ? (totItems ? v / totItems : 0) : (totVal ? v / totVal : 0)
                    return (
                      <td key={mv} className="px-3 py-2.5 text-right">
                        <span className="relative inline-block min-w-[72px] rounded px-1.5 py-0.5"
                          style={{ background: `color-mix(in srgb, var(--series-1) ${Math.round(Math.min(1, share * 2.5) * 38)}%, transparent)` }}>
                          {fmt(v)}
                        </span>
                      </td>
                    )
                  })}
                  <td className="px-4 py-2.5 text-right font-medium sm:px-5">{fmt(cell(a, null, measure))}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="tabular">
              <tr className="font-semibold">
                <td className="px-4 py-2.5 sm:px-5">Total</td>
                {MOVE.map((mv) => <td key={mv} className="px-3 py-2.5 text-right">{fmt(cell(null, mv, measure))}</td>)}
                <td className="px-4 py-2.5 text-right sm:px-5">{fmt(measure === 'items' ? totItems : totVal)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </Card>

      <Card title="By pharmacy" subtitle="Item counts per class within each pharmacy (the Summary sheet of the workbook)." bodyClass="px-0 sm:px-0">
        <SimpleTable rows={per} cols={cols} total={{ pharmacy: 'Total', ...totals }} minWidth={1050} />
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ items
function Items({ runId, filters }: { runId: string; filters: Filters }) {
  const [scope, setScope] = useState<'pharmacy' | 'overall'>('pharmacy')
  const [abc, setAbc] = useState('')
  const [mv, setMv] = useState('')
  const q = useMoving(runId, filters)
  if (q.data && q.data.available && !q.data.v4) return <OldRun />
  const overall = scope === 'overall'
  const eq = [abc && `abc_class:${abc}`, mv && `movement_class:${mv}`].filter(Boolean) as string[]
  const cols: Col<Record<string, unknown>>[] = [
    ...(overall ? [{ key: 'rank', label: '#', fmt: 'num' as const }] : [{ key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' as const }]),
    { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
    ...(overall ? [{ key: 'pharmacies', label: 'Pharmacies', fmt: 'num' as const }] : []),
    { key: 'total_qty', label: 'Net qty', fmt: 'num' }, { key: 'value', label: 'Sale value', fmt: 'money' },
    { key: 'abc_class', label: 'ABC', align: 'left' },
    { key: 'days_with_sales', label: 'Days sold', fmt: 'num' }, { key: 'day_share', label: 'Share of days', fmt: 'pct' },
    { key: 'avg_daily_units', label: 'Avg daily units', fmt: 'dec2' },
    { key: 'movement_class', label: 'Movement' }, { key: 'trend_flag', label: 'Trend' },
  ]
  return (
    <Card title={overall ? 'Items across all pharmacies' : 'Items by pharmacy'}
      subtitle={overall ? 'One row per item, network-wide (Item_Overall). City and pharmacy filters do not apply.' : 'One row per item per pharmacy (Item_by_Pharmacy).'}
      action={
        <div className="flex shrink-0 rounded-lg border border-line p-0.5 text-sm" role="group" aria-label="Rows">
          {(['pharmacy', 'overall'] as const).map((k) => (
            <button key={k} onClick={() => setScope(k)} aria-pressed={scope === k}
              className={clsx('rounded-md px-2.5 py-1', scope === k ? 'bg-brand-soft font-medium text-brand' : 'text-ink-2 hover:bg-surface-2')}>
              {k === 'pharmacy' ? 'By pharmacy' : 'All pharmacies'}
            </button>
          ))}
        </div>
      } bodyClass="px-0 sm:px-0">
      <DataTable key={scope} runId={runId} table={overall ? 'item_overall' : 'item_pharmacy'} cols={cols}
        filters={overall ? {} : filters} eq={eq} defaultSort={{ key: 'value', desc: true }}
        toolbar={
          <div className="flex flex-col gap-2">
            <Chips label="ABC" value={abc} onChange={setAbc} options={ABC.map((x) => ({ value: x, label: x }))} />
            <Chips label="Movement" value={mv} onChange={setMv} options={MOVE.map((x) => ({ value: x, label: x }))} />
          </div>
        } />
    </Card>
  )
}

// ------------------------------------------------------------------ declining
function Declining({ runId }: { runId: string }) {
  return (
    <Card title="Declining items" bodyClass="px-0 sm:px-0"
      subtitle="Items whose later-months quantity fell by the settings threshold or more, with sale value above the settings minimum. All pharmacies combined.">
      <DataTable runId={runId} table="declining" filters={{}} defaultSort={{ key: 'value', desc: true }} searchPlaceholder="Search item…"
        cols={[
          { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' }, { key: 'group_name', label: 'Group' },
          { key: 'class_name', label: 'Class' }, { key: 'earlier_qty', label: 'Earlier qty', fmt: 'num' },
          { key: 'later_qty', label: 'Later qty', fmt: 'num' }, { key: 'change', label: 'Change', fmt: 'signedPct' },
          { key: 'value', label: 'Sale value', fmt: 'money' },
        ]} />
    </Card>
  )
}
