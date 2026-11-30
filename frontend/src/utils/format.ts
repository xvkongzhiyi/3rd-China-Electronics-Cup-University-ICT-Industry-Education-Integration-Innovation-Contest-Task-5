import type { Job } from '@/types/api'

export function formatFen(value: number | null, unit: 'yuan' | 'wan' = 'yuan'): string {
  if (value === null) return '—'
  const divisor = unit === 'wan' ? 1_000_000 : 100
  const suffix = unit === 'wan' ? ' 万元' : ' 元'
  return `${(value / divisor).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: unit === 'wan' ? 4 : 2 })}${suffix}`
}

export function displayNullable(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === '' ? '—' : String(value)
}

export function formatFileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 ** 2) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 ** 2).toFixed(1)} MB`
}

export function jobElapsedSeconds(job: Job, now = Date.now()): number | null {
  if (!job.import_completed_at) return null
  const start = Date.parse(job.import_completed_at)
  const end = job.finished_at ? Date.parse(job.finished_at) : now
  if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) return null
  return (end - start) / 1000
}

export function formatJobDuration(value: number): string {
  const seconds = Math.floor(value)
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const remaining = seconds % 60
  return hours ? `${hours}小时${minutes}分${remaining}秒` : minutes ? `${minutes}分${remaining}秒` : `${remaining}秒`
}
