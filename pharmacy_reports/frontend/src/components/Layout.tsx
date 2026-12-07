import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import clsx from 'clsx'
import {
  ArrowLeftRight, BarChart3, Download, FlaskConical, LayoutDashboard, Menu, Moon, Pill, Settings,
  ShoppingCart, Sun, UploadCloud, X,
} from 'lucide-react'
import { useApp } from '../lib/state'
import { dateTime } from '../lib/format'

const NAV = [
  { to: '/upload', label: 'Upload & Process', icon: UploadCloud },
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/sales', label: 'Sales & Movement', icon: BarChart3, soon: true },
  { to: '/idle', label: 'Idle Stock & Transfers', icon: ArrowLeftRight, soon: true },
  { to: '/purchases', label: 'Purchases', icon: ShoppingCart, soon: true },
  { to: '/salts', label: 'Salt Analysis', icon: FlaskConical, soon: true },
  { to: '/clinical', label: 'Clinical', icon: Pill, soon: true },
  { to: '/reports', label: 'Excel Reports', icon: Download },
  { to: '/settings', label: 'Settings', icon: Settings, soon: true },
]

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex h-full flex-col bg-[#14254a] text-white" aria-label="Main">
      <div className="flex items-center gap-2.5 px-5 py-5">
        <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-md ring-1 ring-white/20" />
        <div className="leading-tight">
          <div className="text-[15px] font-semibold">Apex Pharmacy</div>
          <div className="text-[11px] text-white/60">Monthly dashboard</div>
        </div>
      </div>
      <ul className="flex-1 space-y-0.5 px-3">
        {NAV.map(({ to, label, icon: Icon, soon }) => (
          <li key={to}>
            {soon ? (
              <span className="flex cursor-not-allowed items-center gap-3 rounded-lg px-3 py-2 text-sm text-white/40" title="Coming in Phase 3">
                <Icon size={18} />
                <span className="flex-1">{label}</span>
                <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] uppercase tracking-wide">Soon</span>
              </span>
            ) : (
              <NavLink to={to} end onClick={onNavigate}
                className={({ isActive }) => clsx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                  isActive ? 'bg-white/15 font-medium text-white' : 'text-white/75 hover:bg-white/10 hover:text-white')}>
                <Icon size={18} />
                <span>{label}</span>
              </NavLink>
            )}
          </li>
        ))}
      </ul>
      <p className="px-5 py-4 text-[11px] leading-relaxed text-white/50">Runs on this computer only. Your data never leaves it.</p>
    </nav>
  )
}

function RunPicker() {
  const { runs, runId, setRunId } = useApp()
  if (!runs.length) return null
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm">
      <span className="hidden text-muted md:inline">Data:</span>
      <select value={runId ?? ''} onChange={(e) => setRunId(e.target.value)} aria-label="Choose which processed data to show"
        className="h-9 min-w-0 max-w-[230px] truncate rounded-lg border border-line bg-surface px-2 text-sm text-ink sm:max-w-xs">
        {runs.map((r) => (
          <option key={r.id} value={r.id}>{r.result?.label ?? r.id} · run {dateTime(r.created)}</option>
        ))}
      </select>
    </label>
  )
}

const TITLES: Record<string, string> = { '/': 'Overview', '/upload': 'Upload & Process', '/reports': 'Excel Reports' }

export default function Layout() {
  const [open, setOpen] = useState(false)
  const { theme, toggleTheme } = useApp()
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])

  return (
    <div className="flex h-full">
      {/* desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block"><div className="fixed inset-y-0 w-64"><Sidebar /></div></aside>
      {/* mobile drawer */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 shadow-xl">
            <button onClick={() => setOpen(false)} aria-label="Close menu" className="absolute right-3 top-5 z-10 rounded p-1 text-white/80 hover:bg-white/10"><X size={20} /></button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-line bg-surface/90 px-3 backdrop-blur sm:px-5">
          <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-lg p-2 text-ink-2 hover:bg-surface-2 lg:hidden"><Menu size={20} /></button>
          <h1 className="hidden truncate text-base font-semibold sm:block sm:text-lg">{TITLES[loc.pathname] ?? ''}</h1>
          <div className="ml-auto flex min-w-0 items-center gap-1.5">
            <RunPicker />
            <button onClick={toggleTheme} aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              className="rounded-lg p-2 text-ink-2 hover:bg-surface-2">
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-3 sm:p-5">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
