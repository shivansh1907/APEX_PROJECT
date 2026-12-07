import { useEffect, useMemo, useRef } from 'react'
import * as echarts from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsCoreOption } from 'echarts/core'
import { useApp } from '../lib/state'

echarts.use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

export interface Tokens {
  surface: string; ink: string; ink2: string; muted: string; grid: string; axis: string; border: string
  s1: string; s2: string
}

function readTokens(): Tokens {
  const cs = getComputedStyle(document.documentElement)
  const v = (n: string) => cs.getPropertyValue(n).trim()
  return {
    surface: v('--chart-surface'), ink: v('--text-primary'), ink2: v('--text-secondary'), muted: v('--text-muted'),
    grid: v('--grid'), axis: v('--axis'), border: v('--border'), s1: v('--series-1'), s2: v('--series-2'),
  }
}

/** Shared tooltip styling (surface card, primary ink). */
export const tooltipBase = (t: Tokens) => ({
  backgroundColor: t.surface, borderColor: t.border, borderWidth: 1, padding: [8, 10],
  textStyle: { color: t.ink, fontSize: 12, fontFamily: 'system-ui, -apple-system, "Segoe UI", sans-serif' },
  extraCssText: 'box-shadow:0 6px 20px rgba(0,0,0,.12);border-radius:8px;',
})

/** ECharts wrapper: rebuilds the option when data or theme change, resizes with its container. */
export default function Chart({ build, height, ariaLabel }: { build: (t: Tokens) => EChartsCoreOption; height: number; ariaLabel: string }) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const { theme } = useApp()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const tokens = useMemo(readTokens, [theme])

  useEffect(() => {
    if (!el.current) return
    chart.current = echarts.init(el.current)
    const ro = new ResizeObserver(() => chart.current?.resize())
    ro.observe(el.current)
    return () => { ro.disconnect(); chart.current?.dispose(); chart.current = null }
  }, [])

  useEffect(() => {
    chart.current?.setOption(build(tokens), true)
  }, [build, tokens])

  return <div ref={el} style={{ height }} role="img" aria-label={ariaLabel} className="w-full" />
}
