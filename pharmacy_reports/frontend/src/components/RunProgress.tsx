import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import { Check, ChevronDown, LayoutDashboard } from 'lucide-react'
import { api, type RunEvent } from '../lib/api'
import { useApp } from '../lib/state'
import { Button, Notice, ProgressBar, Spinner } from './ui'

const STAGES = [
  { key: 'reading', label: 'Reading files' },
  { key: 'preparing', label: 'Cleaning data' },
  { key: 'reports', label: 'Building reports' },
  { key: 'storing', label: 'Preparing dashboard' },
  { key: 'done', label: 'Done' },
]

/** Follows a run through the server's live event stream until it finishes. */
export default function RunProgress({ runId, onClose }: { runId: string; onClose: () => void }) {
  const [ev, setEv] = useState<RunEvent | null>(null)
  const [log, setLog] = useState<string[]>([])
  const [showLog, setShowLog] = useState(false)
  const logRef = useRef<HTMLPreElement>(null)
  const qc = useQueryClient()
  const { setRunId } = useApp()

  useEffect(() => {
    setLog([])
    const es = new EventSource(api.eventsUrl(runId))
    es.onmessage = (m) => {
      const e = JSON.parse(m.data) as RunEvent
      setEv(e)
      if (e.log.length) setLog((l) => [...l, ...e.log].slice(-500))
      if (!['queued', 'running'].includes(e.status)) {
        es.close()
        // refresh the run list first, so the new run exists in it before we select it
        qc.invalidateQueries({ queryKey: ['runs'] }).then(() => {
          if (e.status === 'done' || e.status === 'done_with_problems') setRunId(runId)
        })
      }
    }
    es.onerror = () => { es.close(); api.run(runId).then((r) => setEv({ ...r, log: [] })).catch(() => {}) }
    return () => es.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId])

  useEffect(() => { logRef.current?.scrollTo(0, logRef.current.scrollHeight) }, [log, showLog])

  const status = ev?.status ?? 'queued'
  const running = status === 'queued' || status === 'running'
  const finished = status === 'done' || status === 'done_with_problems'
  const stageIdx = finished ? STAGES.length - 1 : Math.max(0, STAGES.findIndex((s) => s.key === ev?.stage))

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        {running ? <Spinner size={20} /> : null}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">{running ? ev?.message ?? 'Starting…' : finished ? 'Reports and dashboard are ready' : 'The run did not finish'}</p>
          <p className="text-xs text-muted">Run {runId}</p>
        </div>
        <span className="tabular text-2xl font-semibold">{ev?.pct ?? 0}%</span>
      </div>
      <ProgressBar pct={ev?.pct ?? 0} />
      <ol className="grid grid-cols-2 gap-2 text-[13px] sm:grid-cols-5">
        {STAGES.map((s, i) => {
          const done = i < stageIdx || finished
          const current = i === stageIdx && running
          return (
            <li key={s.key} className={clsx('flex items-center gap-1.5', done ? 'text-ink' : current ? 'font-medium text-ink' : 'text-muted')}>
              <span className={clsx('flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]',
                done ? 'bg-good text-white' : current ? 'bg-brand-soft text-brand' : 'bg-surface-2')}>
                {done ? <Check size={12} strokeWidth={3} /> : i + 1}
              </span>
              {s.label}
            </li>
          )
        })}
      </ol>
      {status === 'done_with_problems' && <Notice level="warning">{ev?.message}</Notice>}
      {(status === 'failed' || status === 'interrupted') && <Notice level="error">{ev?.error ?? ev?.message}</Notice>}
      {finished && (
        <div className="flex flex-wrap gap-2">
          <Link to="/"><Button><LayoutDashboard size={16} /> Open the dashboard</Button></Link>
          <Link to="/reports"><Button variant="secondary">Download Excel reports</Button></Link>
          <Button variant="ghost" onClick={onClose}>Process another month</Button>
        </div>
      )}
      {!running && !finished && <Button variant="secondary" onClick={onClose}>Back to files</Button>}
      <div>
        <button onClick={() => setShowLog((s) => !s)} className="flex items-center gap-1 text-[13px] text-ink-2 hover:text-ink" aria-expanded={showLog}>
          <ChevronDown size={14} className={clsx('transition-transform', showLog && 'rotate-180')} /> {showLog ? 'Hide' : 'Show'} technical log
        </button>
        {showLog && (
          <pre ref={logRef} className="mt-2 max-h-64 overflow-auto rounded-lg bg-surface-2 p-3 text-[11px] leading-relaxed text-ink-2">{log.join('\n') || 'Waiting for output…'}</pre>
        )}
      </div>
    </div>
  )
}
