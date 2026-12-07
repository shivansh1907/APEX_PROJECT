// Small shared building blocks.
import { useState, type ReactNode } from 'react'
import clsx from 'clsx'
import { AlertTriangle, CheckCircle2, Info, XCircle } from 'lucide-react'

export function Card({ title, subtitle, action, children, className, bodyClass }: {
  title?: ReactNode; subtitle?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; bodyClass?: string
}) {
  return (
    <section className={clsx('rounded-xl border border-line bg-surface shadow-sm', className)}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 px-4 pt-4 sm:px-5">
          <div className="min-w-0">
            {title && <h2 className="text-[15px] font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-[13px] text-ink-2">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={clsx('px-4 pb-4 pt-3 sm:px-5', bodyClass)}>{children}</div>
    </section>
  )
}

/** ⓘ button that shows a short explanation (hover on desktop, tap on mobile). */
export function InfoTip({ text, align = 'center' }: { text: string; align?: 'center' | 'right' }) {
  const [open, setOpen] = useState(false)
  return (
    <span className="relative inline-flex" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-label="What does this mean?" onClick={() => setOpen((o) => !o)}
        className="rounded-full p-0.5 text-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
        <Info size={14} />
      </button>
      {open && (
        <span role="tooltip" className={clsx(
          'absolute top-6 z-30 w-64 rounded-lg border border-line bg-surface p-2.5 text-left text-xs font-normal leading-relaxed text-ink-2 shadow-lg',
          align === 'right' ? 'right-0' : 'left-1/2 -translate-x-1/2')}>
          {text}
        </span>
      )}
    </span>
  )
}

export function Button({ children, variant = 'primary', className, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }) {
  return (
    <button {...p} className={clsx(
      'inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand',
      variant === 'primary' && 'bg-[#1f3864] text-white hover:bg-[#2a4a80] dark:bg-[#3a5c99] dark:hover:bg-[#4a6dab]',
      variant === 'secondary' && 'border border-line bg-surface text-ink hover:bg-surface-2',
      variant === 'ghost' && 'text-ink-2 hover:bg-surface-2 hover:text-ink',
      variant === 'danger' && 'text-critical-text hover:bg-surface-2',
      className)}>
      {children}
    </button>
  )
}

const statusStyle = {
  good: { icon: CheckCircle2, color: 'text-good' },
  warning: { icon: AlertTriangle, color: 'text-[#b37400] dark:text-warning' },
  critical: { icon: XCircle, color: 'text-critical' },
  info: { icon: Info, color: 'text-brand' },
} as const

/** Status always shown as icon + text, never colour alone. */
export function StatusIcon({ status, size = 16 }: { status: keyof typeof statusStyle; size?: number }) {
  const s = statusStyle[status]
  const Icon = s.icon
  return <Icon size={size} className={clsx('shrink-0', s.color)} aria-hidden />
}

export function Notice({ level, children }: { level: 'error' | 'warning' | 'info' | 'good'; children: ReactNode }) {
  const st = level === 'error' ? 'critical' : level
  return (
    <div className="flex items-start gap-2 rounded-lg bg-surface-2 px-3 py-2 text-[13px] text-ink-2">
      <span className="mt-0.5"><StatusIcon status={st} /></span>
      <span className="sr-only">{level}:</span>
      <span className="min-w-0">{children}</span>
    </div>
  )
}

export function Spinner({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className="animate-spin text-brand" aria-hidden>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".2" strokeWidth="3" fill="none" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" fill="none" strokeLinecap="round" />
    </svg>
  )
}

export function ProgressBar({ pct }: { pct: number }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full rounded-full bg-[var(--series-1)] transition-[width] duration-500" style={{ width: `${Math.max(2, pct)}%` }} />
    </div>
  )
}

export function Select({ label, value, onChange, options, className }: {
  label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; className?: string
}) {
  return (
    <label className={clsx('flex min-w-0 flex-col gap-1', className)}>
      <span className="text-[11px] font-medium uppercase tracking-wide text-muted">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="h-9 min-w-0 rounded-lg border border-line bg-surface px-2.5 text-sm text-ink focus:outline-2 focus:outline-brand">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  )
}

export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-line bg-surface px-6 py-16 text-center">
      <div className="text-muted">{icon}</div>
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <div className="max-w-md text-sm text-ink-2">{children}</div>}
    </div>
  )
}
