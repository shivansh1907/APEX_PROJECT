import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Download, FileSpreadsheet, FileText, UploadCloud } from 'lucide-react'
import { api } from '../lib/api'
import { bytes } from '../lib/format'
import { useApp } from '../lib/state'
import { Button, Card, EmptyState, Notice, Spinner } from '../components/ui'

const DESCRIPTIONS: [RegExp, string, string][] = [
  [/^Report_1_/, 'ABC and fast / slow moving', 'ABC class by value, movement class by how often items sell (Fast / Medium / Slow / Non-moving), trends and declining items, per pharmacy and overall.'],
  [/^Report_2_3_/, 'Non-moving stock, transfers and near-expiry', 'Every idle batch, the suggested inter-unit transfer plan and stock close to expiry.'],
  [/^Report_4_5_/, 'Purchases and salt-wise sales', 'GRN by city, month, item and manufacturer; sales by salt.'],
  [/^Report_6_14_/, 'Antibiotics and generic vs branded', 'Antibiotic use per pharmacy and admission; generic share and savings.'],
  [/^Data_Check_/, 'Data check', 'Which files were used, months, row counts and warnings. Read this first.'],
]

export default function ReportsPage() {
  const { runId, currentRun, runs, runsLoading } = useApp()
  const q = useQuery({ queryKey: ['reports', runId], queryFn: () => api.reports(runId!), enabled: !!runId })
  if (runsLoading) return <div className="flex justify-center p-20"><Spinner size={28} /></div>
  if (!runs.length) {
    return (
      <EmptyState icon={<UploadCloud size={40} />} title="No reports yet">
        <Link to="/upload"><Button className="mt-2"><UploadCloud size={16} /> Upload files</Button></Link>
      </EmptyState>
    )
  }
  const files = q.data ?? []
  const order = (n: string) => DESCRIPTIONS.findIndex(([re]) => re.test(n))
  const sorted = [...files].sort((a, b) => order(a.name) - order(b.name))
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <p className="text-sm text-ink-2">The same Excel workbooks as the offline tool, with live formulas and charts, for <b className="text-ink">{currentRun?.result?.label}</b>.</p>
      {currentRun?.result?.failed?.length ? <Notice level="warning">Some parts failed: {currentRun.result.failed.join(', ')}</Notice> : null}
      {q.isLoading ? <Spinner /> : (
        <Card bodyClass="p-0 sm:p-0">
          <ul className="divide-y divide-[var(--border)]">
            {sorted.map((f) => {
              const d = DESCRIPTIONS.find(([re]) => re.test(f.name))
              const isTxt = f.name.endsWith('.txt')
              return (
                <li key={f.name} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:px-5">
                  <div className="flex min-w-0 flex-1 gap-3">
                    {isTxt ? <FileText className="mt-0.5 shrink-0 text-muted" size={22} /> : <FileSpreadsheet className="mt-0.5 shrink-0 text-good" size={22} />}
                    <div className="min-w-0">
                      <p className="font-medium">{d?.[1] ?? f.name}</p>
                      <p className="text-[13px] text-ink-2">{d?.[2]}</p>
                      <p className="mt-0.5 truncate text-xs text-muted">{f.name} · {bytes(f.size)}</p>
                    </div>
                  </div>
                  <a href={api.reportUrl(runId!, f.name)} download className="shrink-0">
                    <Button variant={isTxt ? 'secondary' : 'primary'} className="w-full sm:w-auto"><Download size={15} /> Download</Button>
                  </a>
                </li>
              )
            })}
          </ul>
        </Card>
      )}
    </div>
  )
}
