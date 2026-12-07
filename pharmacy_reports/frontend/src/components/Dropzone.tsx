import { useRef, useState } from 'react'
import clsx from 'clsx'
import { FolderOpen, FileUp, UploadCloud } from 'lucide-react'

// Read every file inside dropped folders (Chrome/Edge/Firefox support webkitGetAsEntry).
async function filesFromDrop(dt: DataTransfer): Promise<File[]> {
  const entries = Array.from(dt.items ?? [])
    .map((it) => (it.kind === 'file' ? it.webkitGetAsEntry?.() : null))
    .filter(Boolean) as FileSystemEntry[]
  if (!entries.length) return Array.from(dt.files)
  const out: File[] = []
  const walk = async (e: FileSystemEntry): Promise<void> => {
    if (e.isFile) {
      out.push(await new Promise<File>((res, rej) => (e as FileSystemFileEntry).file(res, rej)))
    } else if (e.isDirectory) {
      const reader = (e as FileSystemDirectoryEntry).createReader()
      let batch: FileSystemEntry[]
      do { // readEntries returns at most ~100 per call
        batch = await new Promise<FileSystemEntry[]>((res, rej) => reader.readEntries(res, rej))
        for (const c of batch) await walk(c)
      } while (batch.length)
    }
  }
  for (const e of entries) await walk(e)
  return out
}

export const isExcel = (f: File) => /\.(xlsx|xls|xlsb)$/i.test(f.name) && !f.name.startsWith('~$')

export default function Dropzone({ onFiles, compact, title, hint, disabled }: {
  onFiles: (files: File[]) => void; compact?: boolean; title: string; hint: string; disabled?: boolean
}) {
  const [over, setOver] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const dirRef = useRef<HTMLInputElement>(null)
  const take = (files: File[]) => { if (files.length) onFiles(files) }

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={async (e) => { e.preventDefault(); setOver(false); if (!disabled) take(await filesFromDrop(e.dataTransfer)) }}
      className={clsx('flex flex-col items-center justify-center rounded-xl border-2 border-dashed text-center transition-colors',
        compact ? 'gap-2 px-4 py-5' : 'gap-3 px-6 py-10',
        over ? 'border-[var(--series-1)] bg-brand-soft' : 'border-line bg-surface-2/50',
        disabled && 'opacity-50')}>
      {!compact && <UploadCloud size={36} className="text-[var(--series-1)]" aria-hidden />}
      <div>
        <p className={clsx('font-semibold', compact ? 'text-sm' : 'text-base')}>{title}</p>
        <p className="mt-1 text-[13px] text-ink-2">{hint}</p>
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        <button type="button" disabled={disabled} onClick={() => fileRef.current?.click()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm hover:bg-surface-2 disabled:opacity-50">
          <FileUp size={15} /> Choose files
        </button>
        <button type="button" disabled={disabled} onClick={() => dirRef.current?.click()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm hover:bg-surface-2 disabled:opacity-50">
          <FolderOpen size={15} /> Choose folder
        </button>
      </div>
      <input ref={fileRef} type="file" multiple accept=".xlsx,.xls,.xlsb" hidden
        onChange={(e) => { take(Array.from(e.target.files ?? [])); e.target.value = '' }} />
      <input ref={dirRef} type="file" multiple hidden
        webkitdirectory=""
        onChange={(e) => { take(Array.from(e.target.files ?? [])); e.target.value = '' }} />
    </div>
  )
}
