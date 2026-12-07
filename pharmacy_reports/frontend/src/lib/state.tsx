// App-wide state: which run is shown, the dashboard filters, and the colour theme.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, type Filters, type Run } from './api'

type Theme = 'light' | 'dark'

interface AppState {
  runs: Run[]
  runsLoading: boolean
  runId: string | null
  setRunId: (id: string | null) => void
  currentRun: Run | undefined
  filters: Filters
  setFilters: (f: Filters) => void
  theme: Theme
  toggleTheme: () => void
}

const Ctx = createContext<AppState | null>(null)

const isFinished = (r: Run) => r.status === 'done' || r.status === 'done_with_problems'

export function AppStateProvider({ children }: { children: ReactNode }) {
  const runsQ = useQuery({ queryKey: ['runs'], queryFn: api.runs })
  const runs = useMemo(() => (runsQ.data ?? []).filter(isFinished), [runsQ.data])
  const [runId, setRunIdRaw] = useState<string | null>(() => localStorage.getItem('runId'))
  const [filters, setFilters] = useState<Filters>({})
  const [theme, setThemeRaw] = useState<Theme>(() => {
    const saved = localStorage.getItem('theme') as Theme | null
    const t = saved ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
    document.documentElement.dataset.theme = t
    return t
  })
  // Apply the attribute before re-rendering, so charts read the new colour tokens.
  const setTheme = (fn: (t: Theme) => Theme) => setThemeRaw((t) => {
    const n = fn(t)
    document.documentElement.dataset.theme = n
    return n
  })

  // Fall back to the newest finished run when nothing (or a deleted run) is selected.
  useEffect(() => {
    if (runsQ.isSuccess && !runsQ.isFetching && runs.length && !runs.some((r) => r.id === runId)) setRunIdRaw(runs[0].id)
  }, [runsQ.isSuccess, runsQ.isFetching, runs, runId])

  useEffect(() => { localStorage.setItem('theme', theme) }, [theme])

  const setRunId = (id: string | null) => {
    setRunIdRaw(id)
    setFilters({}) // months / pharmacies differ between runs
    if (id) localStorage.setItem('runId', id)
    else localStorage.removeItem('runId')
  }

  const value: AppState = {
    runs,
    runsLoading: runsQ.isLoading,
    runId,
    setRunId,
    currentRun: runs.find((r) => r.id === runId),
    filters,
    setFilters,
    theme,
    toggleTheme: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')),
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useApp() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useApp outside provider')
  return v
}
