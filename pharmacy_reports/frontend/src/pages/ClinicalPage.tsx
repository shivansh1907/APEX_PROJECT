// Reports 6 + 14: antibiotic usage and generic vs branded utilisation.
import type { ClinicalReport, Filters } from '../lib/api'
import { money, num, pct } from '../lib/format'
import {
  BarList, Card, DataTable, Loading, ReportShell, SimpleTable, Stat, Stats, sum, useReport, type Col,
} from '../components/report'

export default function ClinicalPage() {
  return (
    <ReportShell title="Antibiotics and generic vs branded" file={/^Report_6_14_/}
      description="Antibiotic use per pharmacy and per inpatient admission, the top antibiotic items, generic share and the indicative saving from switching to generics."
      tabs={[
        { key: 'antibiotics', label: 'Antibiotic usage', sheets: ['Antibiotic_Summary', 'AB_Data', 'Totals_Data'] },
        { key: 'top', label: 'Top antibiotics', sheets: ['AB_TopItems'] },
        { key: 'generic', label: 'Generic vs branded', sheets: ['Generic_Branded_Summary', 'GB_Data', 'GB_Savings'] },
      ]}
      fields={['months', 'city', 'pharmacy', 'ip_op']}
      filterNote="Admission counts cover the whole period. The top-50 antibiotics and the savings list are for the whole network.">
      {({ tab, runId, filters }) => tab === 'antibiotics' ? <Antibiotics runId={runId} filters={filters} />
        : tab === 'top' ? <TopAntibiotics runId={runId} /> : <Generic runId={runId} filters={filters} />}
    </ReportShell>
  )
}

type P = ClinicalReport['by_pharmacy'][number]

function Antibiotics({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useReport<ClinicalReport>(runId, 'clinical', filters)
  if (!q.data) return <Loading error={q.error} />
  const { kpis: k, by_pharmacy: per, classes } = q.data
  const rows = per.map((r) => ({ ...r, ab_share: r.sales_value ? (r.antibiotic_value ?? 0) / r.sales_value : null }))
  const cols: Col<P & { ab_share: number | null }>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' },
    { key: 'sales_value', label: 'Sale value', fmt: 'money' },
    { key: 'antibiotic_value', label: 'Antibiotics', fmt: 'money' },
    { key: 'ab_share', label: 'Antibiotic share', fmt: 'pct' },
    { key: 'admissions', label: 'IP admissions', fmt: 'num' },
    { key: 'pct_with_antibiotic', label: 'Admissions with antibiotic', fmt: 'pct' },
    { key: 'value_per_admission', label: 'Antibiotic value / admission', fmt: 'money' },
  ]
  return (
    <div className="space-y-4">
      <Stats>
        <Stat label="Antibiotic sales" value={money(k.antibiotic_value)} sub={<>{pct(k.antibiotic_share)} of sale value</>}
          tip="Items whose class is on the antibiotic list in settings.json. A stewardship indicator: watch for rises." />
        <Stat label="Admissions given an antibiotic" value={pct(k.pct_with_antibiotic)} sub={<>{num(k.admissions_with_antibiotic)} of {num(k.admissions)} IP admissions</>}
          tip="Inpatient admissions with at least one antibiotic sale line, over the whole period." />
        <Stat label="Other anti-infectives" value={money(k.other_ai_value)} sub="antifungal, antiviral, antimalarial…" />
        <Stat label="Antibiotic classes" value={num(classes.filter((c) => c.anti_infective === 'Antibiotic').length)} />
      </Stats>
      <Card title="Anti-infective sales by class" subtitle="Top 10 classes for the selected filters.">
        <BarList ariaLabel="Anti-infective sale value by class, horizontal bars"
          rows={classes.slice(0, 10).map((c) => ({ label: c.class_name, value: c.value, sub: c.anti_infective }))} empty="No anti-infective sales for these filters." />
      </Card>
      <Card title="By pharmacy" bodyClass="px-0 sm:px-0">
        <SimpleTable rows={rows} cols={cols} minWidth={900} total={{
          pharmacy: 'Total', sales_value: money(k.sales_value), antibiotic_value: money(k.antibiotic_value), ab_share: pct(k.antibiotic_share),
          admissions: num(k.admissions), pct_with_antibiotic: pct(k.pct_with_antibiotic),
        }} />
      </Card>
    </div>
  )
}

function TopAntibiotics({ runId }: { runId: string }) {
  return (
    <Card title="Top 50 antibiotic items by sale value" subtitle="All pharmacies combined, whole period." bodyClass="px-0 sm:px-0">
      <DataTable runId={runId} table="antibiotic_top" filters={{}} defaultSort={{ key: 'value', desc: true }} searchPlaceholder="Search item or salt…"
        cols={[
          { key: 'rank', label: '#', fmt: 'num' }, { key: 'item_cd', label: 'Item' }, { key: 'item_name', label: 'Name' },
          { key: 'class_name', label: 'Class' }, { key: 'form', label: 'Form' }, { key: 'salt', label: 'Salt' },
          { key: 'pharmacies', label: 'Pharmacies', fmt: 'num' }, { key: 'qty', label: 'Qty', fmt: 'num' }, { key: 'value', label: 'Value', fmt: 'money' },
        ]} />
    </Card>
  )
}

function Generic({ runId, filters }: { runId: string; filters: Filters }) {
  const q = useReport<ClinicalReport>(runId, 'clinical', filters)
  if (!q.data) return <Loading error={q.error} />
  const { kpis: k, by_pharmacy: per } = q.data
  const rows = per.map((r) => {
    const gb = (r.generic_value ?? 0) + (r.branded_value ?? 0)
    return { ...r, generic_share: gb ? (r.generic_value ?? 0) / gb : null }
  })
  const cols: Col<P & { generic_share: number | null }>[] = [
    { key: 'pharmacy', label: 'Pharmacy', fmt: 'pharmacy' },
    { key: 'generic_value', label: 'Generic drugs', fmt: 'money' },
    { key: 'branded_value', label: 'Branded drugs', fmt: 'money' },
    { key: 'generic_share', label: 'Generic share', fmt: 'pct' },
  ]
  return (
    <div className="space-y-4">
      <Stats>
        <Stat label="Generic share" value={pct(k.generic_share)} sub="of generic + branded drug sales"
          tip="Groups are mapped to Generic / Branded in settings.json (group_category)." />
        <Stat label="Generic drug sales" value={money(k.generic_value)} />
        <Stat label="Branded drug sales" value={money(k.branded_value)} />
        <Stat label="Possible saving" value={money(k.generic_savings ?? 0)} sub={<>{num(k.savings_pairs ?? 0)} salt + form pairs · indicative</>}
          tip="If branded units moved to the cheaper generic with the same salt and form, network-wide. Pairs with a rate gap above the settings cap are not counted." />
      </Stats>
      <Card title="Generic share by pharmacy" bodyClass="px-0 sm:px-0">
        <SimpleTable rows={rows} cols={cols} minWidth={560} total={{
          pharmacy: 'Total', generic_value: money(sum(rows, 'generic_value')), branded_value: money(sum(rows, 'branded_value')), generic_share: pct(k.generic_share),
        }} />
      </Card>
      <Card title="Generic substitution: savings opportunity" subtitle="Salt + form pairs sold both as branded and generic, network-wide (GB_Savings). Indicative only."
        bodyClass="px-0 sm:px-0">
        <DataTable runId={runId} table="generic_savings" filters={{}} defaultSort={{ key: 'saving', desc: true }} searchPlaceholder="Search salt…"
          cols={[
            { key: 'salt', label: 'Salt' }, { key: 'form', label: 'Form' },
            { key: 'branded_qty', label: 'Branded qty', fmt: 'num' }, { key: 'branded_rate', label: 'Branded rate', fmt: 'dec2' },
            { key: 'generic_qty', label: 'Generic qty', fmt: 'num' }, { key: 'generic_rate', label: 'Generic rate', fmt: 'dec2' },
            { key: 'rate_gap', label: 'Rate gap', fmt: 'pct0' },
            { key: 'counted', label: 'Counted', render: (r) => (r.counted === true || r.counted === 'True' ? 'Yes' : 'No (gap above cap)') },
            { key: 'saving', label: 'Saving', fmt: 'money' },
          ]} />
      </Card>
    </div>
  )
}
