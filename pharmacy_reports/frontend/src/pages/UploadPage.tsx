import { useEffect, useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { FileSpreadsheet, Play, RotateCcw, Trash2 } from 'lucide-react'
import { api, type FileCard, type Upload, type UploadSummary } from '../lib/api'
import { bytes, monthLabel, num, splitPharmacy } from '../lib/format'
import Dropzone, { isExcel } from '../components/Dropzone'
import RunProgress from '../components/RunProgress'
import { Button, Card, InfoTip, Notice, Spinner, StatusIcon } from '../components/ui'

type Role = 'main' | 'nm_prev'
interface Pending { key: string; name: string; role: Role }

const BATCH = 3      // files per request
const PARALLEL = 2   // requests at a time

async function getOrCreateUpload(): Promise<Upload> {
  const id = localStorage.getItem('uploadId')
  if (id) {
    try { return await api.getUpload(id) } catch { /* expired or deleted: start a new one */ }
  }
  const u = await api.newUpload()
  localStorage.setItem('uploadId', u.id)
  return u
}

const KIND_GROUPS: { kind: FileCard['kind']; title: string }[] = [
  { kind: 'sales', title: 'Sales' },
  { kind: 'grn', title: 'GRN (purchases)' },
  { kind: 'nm', title: 'Non-moving stock (this month)' },
  { kind: 'nm_prev', title: 'Non-moving stock (last month)' },
  { kind: null, title: 'Not recognised' },
]

export default function UploadPage() {
  const qc = useQueryClient()
  const uploadQ = useQuery({ queryKey: ['upload'], queryFn: getOrCreateUpload, staleTime: Infinity })
  const upload = uploadQ.data
  const [pending, setPending] = useState<Pending[]>([])
  const [skipped, setSkipped] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [months, setMonths] = useState<string[] | null>(null) // null = all
  const [asof, setAsof] = useState('')
  const [activeRun, setActiveRun] = useState<string | null>(() => localStorage.getItem('activeRun'))
  const [starting, setStarting] = useState(false)

  useEffect(() => {
    if (activeRun) localStorage.setItem('activeRun', activeRun)
    else localStorage.removeItem('activeRun')
  }, [activeRun])

  const setSummary = (summary: UploadSummary, added: FileCard[] = [], removed?: string) =>
    qc.setQueryData<Upload>(['upload'], (u) => {
      if (!u) return u
      const files = { ...u.files }
      added.forEach((c) => { files[c.id] = c })
      if (removed) delete files[removed]
      return { ...u, files, summary }
    })

  async function addFiles(all: File[], role: Role) {
    if (!upload) return
    setError(null)
    const files = all.filter(isExcel)
    const ignored = all.filter((f) => !isExcel(f)).map((f) => f.name)
    if (ignored.length) setSkipped((s) => [...s, ...ignored])
    const items = files.map((f) => ({ f, p: { key: `${role}/${f.name}/${Math.random()}`, name: f.name, role } }))
    setPending((p) => [...p, ...items.map((i) => i.p)])
    const batches: typeof items[] = []
    for (let i = 0; i < items.length; i += BATCH) batches.push(items.slice(i, i + BATCH))
    const worker = async () => {
      for (let b = batches.shift(); b; b = batches.shift()) {
        try {
          const r = await api.addFiles(upload.id, b.map((x) => x.f), role)
          setSummary(r.summary, r.added)
        } catch (e) {
          setError(`Upload failed for ${b.map((x) => x.f.name).join(', ')}: ${(e as Error).message}`)
        } finally {
          const keys = new Set(b.map((x) => x.p.key))
          setPending((p) => p.filter((x) => !keys.has(x.key)))
        }
      }
    }
    await Promise.all(Array.from({ length: PARALLEL }, worker))
  }

  async function remove(fid: string) {
    if (!upload) return
    const r = await api.removeFile(upload.id, fid)
    setSummary(r.summary, [], fid)
  }

  async function startOver() {
    localStorage.removeItem('uploadId')
    setMonths(null); setAsof(''); setSkipped([]); setError(null)
    await qc.resetQueries({ queryKey: ['upload'] })
  }

  async function process() {
    if (!upload) return
    setStarting(true)
    setError(null)
    try {
      const sel = months && months.length !== upload.summary.months.length ? months : undefined
      const r = await api.process(upload.id, { months: sel, asof: asof || undefined })
      setActiveRun(r.run_id)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setStarting(false)
    }
  }

  const files = useMemo(() => Object.values(upload?.files ?? {}).sort((a, b) => a.name.localeCompare(b.name)), [upload])
  const busy = pending.length > 0

  if (uploadQ.isLoading) return <div className="flex justify-center p-20"><Spinner size={28} /></div>
  if (uploadQ.isError || !upload) return <Notice level="error">Could not reach the server. Is it running? ({String(uploadQ.error)})</Notice>

  if (activeRun) {
    return (
      <Card title="Processing" subtitle="You can leave this page; the run continues on the server.">
        <RunProgress runId={activeRun} onClose={async () => { setActiveRun(null); await startOver() }} />
      </Card>
    )
  }

  const s = upload.summary
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="min-w-0 space-y-4">
        <Card title="1. Add this month's files"
          subtitle="Drop the sales files, the GRN file and the non-moving lists together - each file is recognised by its columns, so names and folders don't matter.">
          <div className="space-y-3">
            <Dropzone onFiles={(f) => addFiles(f, 'main')} title="Drag files or whole folders here"
              hint="Excel files (.xlsx, .xls, .xlsb). Other files are ignored." />
            <Dropzone compact onFiles={(f) => addFiles(f, 'nm_prev')} title="Optional: last month's non-moving lists"
              hint="Used to flag stock that has stayed idle for two months." />
            {error && <Notice level="error">{error}</Notice>}
            {skipped.length > 0 && (
              <Notice level="info">Ignored {skipped.length} non-Excel file(s): {skipped.slice(0, 4).join(', ')}{skipped.length > 4 ? '…' : ''}</Notice>
            )}
          </div>
        </Card>

        {(files.length > 0 || busy) && (
          <Card title={`Files (${files.length}${busy ? ` + ${pending.length} reading` : ''})`}
            action={<Button variant="ghost" onClick={startOver} disabled={busy}><RotateCcw size={14} /> Start over</Button>}>
            <div className="space-y-5">
              {pending.length > 0 && (
                <FileGroup title="Reading…">
                  {pending.map((p) => (
                    <li key={p.key} className="flex items-center gap-3 px-3 py-2.5">
                      <Spinner />
                      <span className="min-w-0 flex-1 truncate text-sm">{p.name}</span>
                      <span className="hidden text-xs text-muted sm:block">checking columns - large files take a little while</span>
                    </li>
                  ))}
                </FileGroup>
              )}
              {KIND_GROUPS.map(({ kind, title }) => {
                const g = files.filter((f) => f.kind === kind)
                return g.length ? (
                  <FileGroup key={title} title={`${title} · ${g.length}`}>
                    {g.map((f) => <FileRow key={f.id} f={f} onRemove={() => remove(f.id)} disabled={busy} />)}
                  </FileGroup>
                ) : null
              })}
            </div>
          </Card>
        )}
      </div>

      <div className="space-y-4">
        <Checklist s={s} />
        <Card title="2. Choose what to report" subtitle="Defaults work for a normal month.">
          <div className="space-y-4">
            <div>
              <div className="mb-1.5 flex items-center gap-1 text-[13px] font-medium">Months <InfoTip text="Every month found in the sales files is used. Untick months to leave them out, e.g. to report only the latest month." /></div>
              {s.months.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {s.months.map((m) => {
                    const on = !months || months.includes(m)
                    return (
                      <button key={m} aria-pressed={on}
                        onClick={() => {
                          const cur = months ?? s.months
                          const next = on ? cur.filter((x) => x !== m) : [...cur, m].sort()
                          setMonths(next.length === s.months.length ? null : next)
                        }}
                        className={clsx('rounded-full border px-2.5 py-1 text-xs', on ? 'border-transparent bg-brand-soft font-medium text-brand' : 'border-line text-muted line-through')}>
                        {monthLabel(m)}
                      </button>
                    )
                  })}
                </div>
              ) : <p className="text-[13px] text-muted">Appear once sales files are added.</p>}
            </div>
            <label className="block">
              <span className="mb-1.5 flex items-center gap-1 text-[13px] font-medium">As-of date <InfoTip text="Used to work out days to expiry. Leave empty to use the last sales date in the files." /></span>
              <input type="date" value={asof} onChange={(e) => setAsof(e.target.value)}
                className="h-9 w-full rounded-lg border border-line bg-surface px-2.5 text-sm" />
            </label>
            <Button className="w-full py-2.5" onClick={process} disabled={!s.ready || busy || starting || (months !== null && months.length === 0)}>
              {starting ? <Spinner /> : <Play size={16} />} Generate reports &amp; dashboard
            </Button>
            {!s.ready && <p className="text-center text-xs text-muted">Add at least one sales file to continue.</p>}
            {busy && <p className="text-center text-xs text-muted">Waiting for files to finish reading…</p>}
          </div>
        </Card>
      </div>
    </div>
  )
}

function FileGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">{title}</h3>
      <ul className="divide-y divide-[var(--border)] rounded-lg border border-line">{children}</ul>
    </div>
  )
}

function FileRow({ f, onRemove, disabled }: { f: FileCard; onRemove: () => void; disabled: boolean }) {
  const where = f.pharmacies.length ? f.pharmacies.map((p) => splitPharmacy(p).name + ', ' + splitPharmacy(p).city).join('; ')
    : f.locations.length ? `Cities: ${f.locations.join(', ')}` : f.stock_points.join(', ')
  const span = f.months.length ? (f.months.length === 1 ? monthLabel(f.months[0]) : `${monthLabel(f.months[0])} – ${monthLabel(f.months.at(-1)!)}`) : ''
  return (
    <li className="flex items-start gap-3 px-3 py-2.5">
      <span className="mt-0.5"><StatusIcon status={f.status === 'ok' ? 'good' : f.status === 'warning' ? 'warning' : 'critical'} /></span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <FileSpreadsheet size={14} className="shrink-0 text-muted" aria-hidden />
          <span className="truncate text-sm font-medium" title={f.name}>{f.name}</span>
        </div>
        <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-ink-2">
          {where && <span>{where}</span>}
          {f.kind && <span className="tabular">{num(f.rows)} rows</span>}
          {span && <span>{span}</span>}
          <span className="text-muted">{bytes(f.size)}</span>
        </div>
        {f.issues.map((i) => <p key={i} className="mt-1 text-xs text-[#9a6400] dark:text-warning">{i}</p>)}
      </div>
      <button onClick={onRemove} disabled={disabled} aria-label={`Remove ${f.name}`} className="rounded p-1 text-muted hover:bg-surface-2 hover:text-critical-text disabled:opacity-40">
        <Trash2 size={15} />
      </button>
    </li>
  )
}

function Checklist({ s }: { s: UploadSummary }) {
  const n = s.expected_pharmacies.length
  const rows: { label: string; value: string; status: 'good' | 'warning' | 'critical' | 'info'; tip: string }[] = [
    { label: 'Sales files', value: `${s.sales_pharmacies.length} of ${n} pharmacies`, tip: 'One sales export per pharmacy. Required.',
      status: !s.counts.sales ? 'critical' : s.sales_pharmacies.length >= n ? 'good' : 'warning' },
    { label: 'GRN file', value: s.counts.grn ? `${s.counts.grn} file · ${s.grn_locations.length} cities` : 'Missing', tip: 'Goods received (purchases), one file with a sheet per city. Needed for the purchase report.',
      status: s.counts.grn ? 'good' : 'warning' },
    { label: 'Non-moving lists', value: `${s.nm_pharmacies.length} of ${n} pharmacies`, tip: 'Idle stock per pharmacy. Needed for idle stock, transfers and near-expiry.',
      status: !s.counts.nm ? 'warning' : s.nm_pharmacies.length >= n ? 'good' : 'warning' },
    { label: "Last month's lists", value: s.counts.nm_prev ? `${s.counts.nm_prev} files` : 'Optional', tip: 'Optional. Flags stock that was idle last month too.',
      status: s.counts.nm_prev ? 'good' : 'info' },
    { label: 'Months found', value: s.months.length ? `${monthLabel(s.months[0])} – ${monthLabel(s.months.at(-1)!)} (${s.months.length})` : '–', tip: 'Months that have sales in the files.',
      status: s.months.length ? 'good' : 'info' },
  ]
  return (
    <Card title="Checklist" action={s.ready ? <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-medium text-brand">Ready to run</span> : undefined}>
      <ul className="space-y-2.5">
        {rows.map((r) => (
          <li key={r.label} className="flex items-center gap-2.5 text-sm">
            <StatusIcon status={r.status} />
            <span className="flex flex-1 items-center gap-1 text-ink-2">{r.label} <InfoTip text={r.tip} /></span>
            <span className="tabular text-right font-medium">{r.value}</span>
          </li>
        ))}
      </ul>
      {s.messages.length > 0 && (
        <div className="mt-4 space-y-2">
          {s.messages.map((m) => <Notice key={m.text} level={m.level}>{m.text}</Notice>)}
        </div>
      )}
    </Card>
  )
}
