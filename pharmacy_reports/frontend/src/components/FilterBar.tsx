import { useState } from 'react'
import clsx from 'clsx'
import { RotateCcw, SlidersHorizontal } from 'lucide-react'
import type { RunFilters } from '../lib/api'
import { useApp } from '../lib/state'
import { Select } from './ui'

/** One row of filters above the charts. On phones it folds behind a "Filters" button. */
export default function FilterBar({ meta }: { meta: RunFilters }) {
  const { filters: f, setFilters } = useApp()
  const [open, setOpen] = useState(false)
  const months = meta.months.map((m, i) => ({ value: m, label: meta.month_labels[i] }))
  const pharmacies = meta.pharmacies.filter((p) => !f.city || meta.pharmacy_city[p] === f.city)
  const active = [f.city, f.pharmacy, f.ip_op, f.month_from, f.month_to].filter(Boolean).length
  const set = (patch: Partial<typeof f>) => setFilters({ ...f, ...patch })

  return (
    <div className="rounded-xl border border-line bg-surface p-3 shadow-sm">
      <div className="flex items-center gap-2 md:hidden">
        <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="flex flex-1 items-center gap-2 rounded-lg px-1 py-1 text-sm font-medium">
          <SlidersHorizontal size={16} /> Filters
          {active > 0 && <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs text-brand">{active} on</span>}
        </button>
      </div>
      <div className={clsx('grid gap-3 md:grid md:grid-cols-[repeat(5,minmax(0,1fr))_auto] md:items-end', open ? 'mt-3 grid grid-cols-2' : 'hidden')}>
        <Select label="From" value={f.month_from ?? ''} onChange={(v) => set({ month_from: v || undefined })}
          options={[{ value: '', label: months[0]?.label ?? 'Start' }, ...months.slice(1)]} />
        <Select label="To" value={f.month_to ?? ''} onChange={(v) => set({ month_to: v || undefined })}
          options={[{ value: '', label: months.at(-1)?.label ?? 'End' }, ...months.slice(0, -1)]} />
        <Select label="City" value={f.city ?? ''} onChange={(v) => set({ city: v || undefined, pharmacy: undefined })}
          options={[{ value: '', label: 'All cities' }, ...meta.cities.map((c) => ({ value: c, label: c }))]} />
        <Select label="Pharmacy" value={f.pharmacy ?? ''} onChange={(v) => set({ pharmacy: v || undefined })}
          options={[{ value: '', label: 'All pharmacies' }, ...pharmacies.map((p) => ({ value: p, label: f.city ? p.split(' | ')[1] : p }))]} />
        <div className="col-span-2 flex flex-col gap-1 md:col-span-1">
          <span className="text-[11px] font-medium uppercase tracking-wide text-muted">Patients</span>
          <div className="flex h-9 rounded-lg border border-line p-0.5" role="group" aria-label="Inpatient or outpatient">
            {([['', 'All'], ['IP', 'IP'], ['OP', 'OP']] as const).map(([v, lab]) => (
              <button key={lab} onClick={() => set({ ip_op: (v || undefined) as 'IP' | 'OP' | undefined })} aria-pressed={(f.ip_op ?? '') === v}
                className={clsx('flex-1 rounded-md text-sm', (f.ip_op ?? '') === v ? 'bg-brand-soft font-medium text-brand' : 'text-ink-2 hover:bg-surface-2')}>
                {lab}
              </button>
            ))}
          </div>
        </div>
        <button onClick={() => setFilters({})} disabled={!active}
          className="col-span-2 flex h-9 items-center justify-center gap-1.5 rounded-lg px-3 text-sm text-ink-2 hover:bg-surface-2 disabled:opacity-40 md:col-span-1">
          <RotateCcw size={14} /> Reset
        </button>
      </div>
    </div>
  )
}
