// Reports 2 + 3: non-moving (idle) stock, the inter-unit transfer plan and near-expiry stock.
import { useState } from 'react'
import type { Filters, IdleReport } from '../lib/api'
import { money, num, pct, splitPharmacy } from '../lib/format'
import {
  BarList, Card, Chips, DataTable, Loading, LoadError, ReportShell, SimpleTable, Stat, Stats, sum, useReport, type Col,
} from '../components/report'
import { Notice } from '../components/ui'

const BUCKETS = ['1 Expired', '2 Within 90 days', '3 91-180 days', '4 181-365 days', '5 Over 365 days']
const OPTIONS = ['Same city', 'Other city', 'Already moved in latest month', 'No demand elsewhere', 'Expired']

export default function IdlePage() {
  return (
    <ReportShell title="Idle stock, transfers and near-expiry" file={/^Report_2_3_/}
      description="Every non-moving batch with its value and expiry, where it could be sold instead, and the suggested inter-unit transfer plan."
      tabs={[
        { key: 'summary', label: 'Summary', sheets: ['Summary'] },
        { key: 'stock', label: 'Idle stock & near-expiry', sheets: ['NM_Detail', 'Near_Expiry'] },
        { key: 'transfers', label: 'Transfer plan', sheets: ['Transfer_Plan'] },
      ]}
      fields={['city', 'pharmacy']}
      filterNote="This is stock on hand today, so month and IP/OP filters do not apply. In the transfer plan, a pharmacy matches as sender or receiver.">
      {({ tab, runId, filters }) => tab === 'summary' ? <Summary runId={runId} filters={filters} />
        : tab === 'stock' ? <Stock runId={runId} filters={filters} /> : <Transfers runId={runId} filters={filters} />}
    </ReportShell>
  )
}

const bucketLabel = (b: string) => b.replace(/^\d /, '')

function Summary({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useReport<IdleReport>(runId, 'idle', filters)
  if (!q.data) return <Loading error={q.error} />
  const d = q.data
  if (!d.available || !d.kpis) return <Notice level="info">No non-moving lists were uploaded for this run, so this report was not made.</Notice>
  const k = d.kpis
  const per = d.by_pharmacy ?? []
  type P = NonNullable<IdleReport['by_pharmacy']>[number]
  const cols: Col<P>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' },
    { key: 'lines', label: 'Batches', fmt: 'num' },
    { key: 'value', label: 'Idle value', fmt: 'money' },
    { key: 'expired_value', label: 'Expired', fmt: 'money' },
    { key: 'near_expiry_value', label: `Expiring ≤ ${d.near_expiry_days} days`, fmt: 'money' },
    { key: 'transferable_value', label: 'Wanted elsewhere', fmt: 'money', tip: 'Idle stock another pharmacy (same or other city) sells.' },
  ]
  return (
    <div className="space-y-4">
      <Stats>
        <Stat label="Idle stock" value={money(k.idle_value)} sub={<>{num(k.idle_lines)} batches · {num(k.items)} items</>}
          tip="Stock on the non-moving lists, valued at each item's median sale rate (GRN rate if it never sold)." />
        <Stat label={`Expiring within ${d.near_expiry_days} days`} value={money(k.near_expiry_value)}
          sub={<>{num(k.near_expiry_lines)} batches · + {money(k.expired_value)} already expired</>}
          tip="Idle batches that expire between the as-of date and the near-expiry limit in settings. Transfer, return or use these first." />
        <Stat label="Suggested transfers" value={money(k.transfer_value ?? 0)} sub={<>{num(k.transfer_lines ?? 0)} moves · {money(k.same_city_value ?? 0)} within the same city</>}
          tip="The plan moves up to 3 months of the receiving pharmacy's demand, earliest expiry first, preferring the same city." />
        <Stat label="Share wanted elsewhere" value={pct(k.idle_value ? sum(per, 'transferable_value') / k.idle_value : null)}
          sub="of idle value sells in another pharmacy" />
      </Stats>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Idle value by expiry" subtitle="How soon the idle stock expires.">
          <BarList ariaLabel="Idle value by time to expiry, horizontal bars"
            rows={BUCKETS.map((b) => ({ label: bucketLabel(b), value: d.buckets?.find((x) => x.bucket === b)?.value ?? 0 })).filter((r) => r.value > 0)} />
        </Card>
        <Card title="What can be done" subtitle="Each batch's transfer option.">
          <BarList ariaLabel="Idle value by transfer option, horizontal bars"
            rows={(d.options ?? []).map((o) => ({ label: o.option, value: o.value ?? 0, sub: `${num(o.lines)} batches` }))} />
        </Card>
      </div>
      <Card title="By pharmacy" subtitle="Idle stock held by each pharmacy." bodyClass="px-0 sm:px-0">
        <SimpleTable rows={per} cols={cols} total={{
          pharmacy: 'Total', lines: num(sum(per, 'lines')), value: money(sum(per, 'value')), expired_value: money(sum(per, 'expired_value')),
          near_expiry_value: money(sum(per, 'near_expiry_value')), transferable_value: money(sum(per, 'transferable_value')),
        }} />
      </Card>
    </div>
  )
}

function Stock({ runId, filters }: { runId: string; filters: Filters }) {
  const [bucket, setBucket] = useState('near')
  const [opt, setOpt] = useState('')
  const q = useReport<IdleReport>(runId, 'idle', filters)
  if (q.isError) return <LoadError error={q.error} />
  if (q.data && !q.data.available) return <Notice level="info">No non-moving lists were uploaded for this run.</Notice>
  const near = q.data?.near_expiry_days ?? 180
  const eq = [
    ...(bucket === 'near' ? ['1 Expired', '2 Within 90 days', ...(near >= 180 ? ['3 91-180 days'] : [])] : bucket ? [bucket] : []).map((b) => `expiry_bucket:${b}`),
    ...(opt ? [`transfer_option:${opt}`] : []),
  ]
  return (
    <Card title="Idle batches" subtitle="One row per non-moving batch (NM_Detail). 'Near expiry' shows expired batches and those expiring within the near-expiry limit (Near_Expiry)."
      bodyClass="px-0 sm:px-0">
      <DataTable runId={runId} table="nm_detail" filters={filters} eq={eq} defaultSort={{ key: 'days_to_expiry', desc: false }}
        toolbar={
          <div className="flex flex-col gap-2">
            <Chips label="Expiry" value={bucket} onChange={setBucket}
              options={[{ value: 'near', label: `Near expiry (≤ ${near} days)` }, ...BUCKETS.map((b) => ({ value: b, label: bucketLabel(b) }))]} />
            <Chips label="Option" value={opt} onChange={setOpt} options={OPTIONS.map((o) => ({ value: o, label: o }))} />
          </div>
        }
        cols={[
          { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
          { key: 'batch', label: 'Batch' }, { key: 'expiry', label: 'Expiry', fmt: 'date' },
          { key: 'days_to_expiry', label: 'Days left', fmt: 'num' }, { key: 'qty', label: 'Qty', fmt: 'num' },
          { key: 'value', label: 'Value', fmt: 'money' }, { key: 'transfer_option', label: 'Option' },
          { key: 'same_city_pharmacy', label: 'Best taker', render: (r) => {
            const p = (r.same_city_pharmacy ?? r.other_city_pharmacy) as string | null
            if (!p) return <span className="text-muted">–</span>
            const s = splitPharmacy(p)
            return <span>{s.name} <span className="text-muted">· {s.city}</span></span>
          } },
        ]} />
    </Card>
  )
}

function Transfers({ runId, filters }: { runId: string; filters: Filters }) {
  const [type, setType] = useState('')
  return (
    <Card title="Suggested transfer plan" bodyClass="px-0 sm:px-0"
      subtitle="Which batch to move where, and how much. Earliest expiry first; up to 3 months of the receiver's demand.">
      <DataTable runId={runId} table="transfer_plan" filters={filters} eq={type ? [`type:${type}`] : []} defaultSort={{ key: 'value', desc: true }}
        toolbar={<Chips label="Type" value={type} onChange={setType} options={[{ value: 'Same city', label: 'Same city' }, { value: 'Inter-city', label: 'Inter-city' }]} />}
        cols={[
          { key: 'from_pharmacy', label: 'From', fmt: 'pharmacy' }, { key: 'to_pharmacy', label: 'To', fmt: 'pharmacy' },
          { key: 'type', label: 'Type' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
          { key: 'batch', label: 'Batch' }, { key: 'expiry', label: 'Expiry', fmt: 'date' },
          { key: 'qty', label: 'Qty to move', fmt: 'num' }, { key: 'receiver_monthly_demand', label: 'Receiver / month', fmt: 'dec1' },
          { key: 'value', label: 'Value', fmt: 'money' },
        ]} />
    </Card>
  )
}
