// Indian number formatting: ₹1.45 Cr, ₹10.5 L, ₹12,345.

const inr = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

export function money(v: number | null | undefined, compact = true): string {
  if (v == null || Number.isNaN(v)) return '–'
  const a = Math.abs(v)
  const sign = v < 0 ? '−' : ''
  if (compact && a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(a >= 1e9 ? 0 : 2)} Cr`
  if (compact && a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(a >= 1e7 ? 0 : 1)} L`
  return `${sign}₹${inr.format(a)}`
}

/** Short axis labels: 1.2Cr, 45L, 12K */
export function moneyAxis(v: number): string {
  const a = Math.abs(v)
  if (a >= 1e7) return `${+(v / 1e7).toFixed(1)}Cr`
  if (a >= 1e5) return `${+(v / 1e5).toFixed(1)}L`
  if (a >= 1e3) return `${+(v / 1e3).toFixed(0)}K`
  return `${v}`
}

export function num(v: number | null | undefined): string {
  return v == null ? '–' : inr.format(v)
}

export function pct(v: number | null | undefined, digits = 1): string {
  return v == null || Number.isNaN(v) ? '–' : `${(v * 100).toFixed(digits)}%`
}

export function signedPct(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '–'
  return `${v >= 0 ? '+' : '−'}${Math.abs(v * 100).toFixed(1)}%`
}

export function monthLabel(m: string): string {
  const [y, mo] = m.split('-').map(Number)
  return new Date(y, mo - 1, 1).toLocaleString('en-GB', { month: 'short', year: '2-digit' }).replace(' ', '-')
}

export function bytes(n: number): string {
  if (n >= 1 << 20) return `${(n / (1 << 20)).toFixed(1)} MB`
  if (n >= 1 << 10) return `${(n / (1 << 10)).toFixed(0)} KB`
  return `${n} B`
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

/** "Bikaner | Good Hope" -> { city: "Bikaner", name: "Good Hope" } */
export function splitPharmacy(p: string) {
  const [city, name] = p.split(' | ')
  return { city, name: name ?? p }
}
