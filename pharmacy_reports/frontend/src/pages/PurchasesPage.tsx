// Reports 4 + 5: purchases (GRN) and salt-wise sales.
import { useState } from 'react'
import clsx from 'clsx'
import type { Filters, PurchaseSaltReport } from '../lib/api'
import { money, monthLabel, num, pct } from '../lib/format'
import {
  BarList, Card, DataTable, Loading, LoadError, ReportShell, SimpleTable, Stat, Stats, sum, useReport, type Col,
} from '../components/report'
import { Notice } from '../components/ui'

export default function PurchasesPage() {
  return (
    <ReportShell title="Purchases and salt-wise sales" file={/^Report_4_5_/}
      description="Goods received (GRN) by city, month, item and manufacturer, and sales grouped by salt (generic name)."
      tabs={[
        { key: 'purchases', label: 'Purchases', sheets: ['Purchase_Summary', 'PA_CityMonth'] },
        { key: 'top', label: 'Top items & manufacturers', sheets: ['PA_TopItems', 'PA_Manufacturer'] },
        { key: 'salts', label: 'Salt-wise', sheets: ['Salt_Summary', 'Salt_Data', 'Salt_Top25_by_Pharmacy'] },
      ]}
      fields={['months', 'city', 'pharmacy']}
      filterNote="GRN data is by city only, so the pharmacy filter applies to the salt-wise sales. Top-100 item, top-50 manufacturer and salt tables are for the whole network and period.">
      {({ tab, runId, filters }) => tab === 'purchases' ? <Purchases runId={runId} filters={filters} />
        : tab === 'top' ? <Top runId={runId} /> : <Salts runId={runId} filters={filters} />}
    </ReportShell>
  )
}

function NoGrn() {
  return <Notice level="info">No GRN file was uploaded for this run, so the purchase analysis was skipped.</Notice>
}

function Purchases({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useReport<PurchaseSaltReport>(runId, 'purchase_salt', filters)
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  if (!d.have_grn || !d.kpis) return <NoGrn />
  const k = d.kpis
  const cities = d.by_city ?? []
  type C = NonNullable<PurchaseSaltReport['by_city']>[number]
  const cols: Col<C>[] = [
    { key: 'city', label: 'City' }, { key: 'grns', label: 'GRNs', fmt: 'num' }, { key: 'lines', label: 'Lines', fmt: 'num' },
    { key: 'value', label: 'Value received', fmt: 'money' }, { key: 'bonus_units', label: 'Bonus units', fmt: 'num' },
    { key: 'share', label: 'Share', render: (r) => pct(k.value ? r.value / k.value : null) },
  ]
  return (
    <div className="space-y-4">
      <Stats>
        <Stat label="Value received" value={money(k.value)} sub={<>{num(k.grns)} GRNs · {num(k.lines)} lines</>}
          tip="Value of goods received, at sale rate (the GRN file has no purchase cost)." />
        <Stat label="Items received" value={num(k.items)} sub={<>{num(k.qty)} units</>} />
        <Stat label="Bonus (free) units" value={num(k.bonus_units)} sub={<>{pct(k.qty ? (k.bonus_units ?? 0) / k.qty : null)} of units received</>}
          tip="Free units from suppliers: bonus quantity × packing." />
        <Stat label="Largest city's share" value={cities[0] ? pct(k.value ? cities[0].value / k.value : null) : '–'}
          sub={cities[0] ? <>{cities[0].city} · {money(cities[0].value)}</> : undefined} />
      </Stats>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Value received by month">
          <BarList ariaLabel="Value received by month, horizontal bars" rows={(d.by_month ?? []).map((m) => ({ label: monthLabel(m.month), value: m.value }))} />
        </Card>
        <Card title="Value received by item group">
          <BarList ariaLabel="Value received by item group, horizontal bars" rows={(d.by_group ?? []).slice(0, 10).map((g) => ({ label: g.group_name, value: g.value, sub: `${num(g.lines)} lines` }))} />
        </Card>
      </div>
      <Card title="By city" subtitle="GRN location mapped to city (settings.json)." bodyClass="px-0 sm:px-0">
        <SimpleTable rows={cities} cols={cols} minWidth={560} total={{
          city: 'Total', grns: num(sum(cities, 'grns')), lines: num(sum(cities, 'lines')), value: money(sum(cities, 'value')),
          bonus_units: num(sum(cities, 'bonus_units')), share: '100%',
        }} />
      </Card>
    </div>
  )
}

function Top({ runId }: { runId: string }) {
  const [view, setView] = useState<'items' | 'mfr'>('items')
  const q = useReport<PurchaseSaltReport>(runId, 'purchase_salt', {})
  if (q.isError) return <LoadError error={q.error} />
  if (q.data && !q.data.have_grn) return <NoGrn />
  return (
    <Card title={view === 'items' ? 'Top 100 items by value received' : 'Top 50 manufacturers by value received'}
      subtitle={view === 'items' ? 'Rate change compares the later months with the earlier months.' : 'Bonus % = free units as a share of units received.'}
      action={
        <div className="flex shrink-0 rounded-lg border border-line p-0.5 text-sm" role="group" aria-label="Table">
          {([['items', 'Items'], ['mfr', 'Manufacturers']] as const).map(([k, lab]) => (
            <button key={k} onClick={() => setView(k)} aria-pressed={view === k}
              className={clsx('rounded-md px-2.5 py-1', view === k ? 'bg-brand-soft font-medium text-brand' : 'text-ink-2 hover:bg-surface-2')}>{lab}</button>
          ))}
        </div>
      } bodyClass="px-0 sm:px-0">
      {view === 'items' ? (
        <DataTable key="items" runId={runId} table="grn_top_items" filters={{}} defaultSort={{ key: 'value', desc: true }} searchPlaceholder="Search item…"
          cols={[
            { key: 'rank', label: '#', fmt: 'num' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
            { key: 'group_name', label: 'Group' }, { key: 'value', label: 'Value', fmt: 'money' }, { key: 'qty', label: 'Qty', fmt: 'num' },
            { key: 'bonus_units', label: 'Bonus', fmt: 'num' }, { key: 'months', label: 'Months', fmt: 'num' },
            { key: 'rate_change', label: 'Rate change', fmt: 'signedPct' },
          ]} />
      ) : (
        <DataTable key="mfr" runId={runId} table="grn_manufacturers" filters={{}} defaultSort={{ key: 'value', desc: true }} searchPlaceholder="Search manufacturer…"
          cols={[
            { key: 'rank', label: '#', fmt: 'num' }, { key: 'manufacturer', label: 'Manufacturer' }, { key: 'items', label: 'Items', fmt: 'num' },
            { key: 'lines', label: 'Lines', fmt: 'num' }, { key: 'value', label: 'Value', fmt: 'money' }, { key: 'share', label: 'Share', fmt: 'pct' },
            { key: 'bonus_pct', label: 'Bonus %', fmt: 'pct' },
          ]} />
      )}
    </Card>
  )
}

function Salts({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useReport<PurchaseSaltReport>(runId, 'purchase_salt', filters)
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  const sk = d.salt_kpis
  return (
    <div className="space-y-4">
      {sk && (
        <Stats>
          <Stat label="Salts sold" value={num(sk.salts)} sub="whole network and period" />
          <Stat label="Salts making up 80% of value" value={num(sk.salts_80)} sub={<>{pct(sk.salts ? sk.salts_80 / sk.salts : null)} of all salts</>}
            tip="Like ABC: a small number of salts carries most of the sale value. These are the ones to negotiate on." />
          <Stat label="Sale value" value={money(sk.value)} />
        </Stats>
      )}
      <Card title="Top 15 salts by sale value" subtitle="For the selected filters.">
        <BarList ariaLabel="Top salts by sale value, horizontal bars" rows={d.top_salts.map((s) => ({ label: s.salt, value: s.value, sub: `${num(s.items)} items` }))} />
      </Card>
      <Card title="All salts" subtitle="Salt-wise sales across the network (Salt_Summary). Trend compares later months with earlier months." bodyClass="px-0 sm:px-0">
        <DataTable runId={runId} table="salt_summary" filters={{}} defaultSort={{ key: 'value', desc: true }} searchPlaceholder="Search salt…"
          cols={[
            { key: 'rank', label: '#', fmt: 'num' }, { key: 'salt', label: 'Salt' }, { key: 'form', label: 'Form' },
            { key: 'items', label: 'Items', fmt: 'num' }, { key: 'pharmacies', label: 'Pharmacies', fmt: 'num' },
            { key: 'qty', label: 'Qty', fmt: 'num' }, { key: 'value', label: 'Value', fmt: 'money' }, { key: 'share', label: 'Share', fmt: 'pct' },
            { key: 'ip_value', label: 'IP value', fmt: 'money' }, { key: 'op_value', label: 'OP value', fmt: 'money' },
            { key: 'trend', label: 'Trend', fmt: 'signedPct' },
          ]} />
      </Card>
    </div>
  )
}
