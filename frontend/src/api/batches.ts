import { apiClient } from './client'
import type { BackendQualityStats, Batch, BatchUploadInput, BatchUploadResponse, Job, QualityStats } from '@/types/api'

const missingFieldLabels: Record<string, string> = {
  raw_name: '产品/服务名称',
  category: '品目',
  brand_raw: '品牌',
  model_raw: '规格型号',
  unit_price_fen: '单价',
  quantity_raw: '数量',
  total_price_fen: '总价',
}

const sourceLabels: Record<string, string> = {
  pdf: 'PDF', doc: 'DOC', docx: 'DOCX', xls: 'XLS', xlsx: 'XLSX',
  image: '图片', text: '文本', word_xml: 'Word XML', gzip: 'GZIP', zip: 'ZIP',
}

function sumCounts(counts: Record<string, number>): number {
  return Object.values(counts).reduce((total, value) => total + value, 0)
}

function isNormalizedQuality(value: QualityStats | BackendQualityStats): value is QualityStats {
  return 'notices' in value
}

export function normalizeQualityStats(value: QualityStats | BackendQualityStats): QualityStats {
  if (isNormalizedQuality(value)) return value
  const fileFormats = Object.entries(value.sources)
    .filter(([name]) => !['html', 'html_archive', 'attachment_archive'].includes(name))
    .map(([name, count]) => ({ name: sourceLabels[name] || name.toUpperCase(), count }))
  return {
    batch_id: value.batch_id,
    notices: sumCounts(value.announcements),
    attachments: fileFormats.reduce((total, item) => total + item.count, 0),
    parsed: value.parse_status.parsed || 0,
    failed: value.announcements.failed || 0,
    review_required: sumCounts(value.review_issues),
    line_items: value.line_items,
    // The current backend quality endpoint does not expose entity totals.
    // Keep them unknown instead of presenting invented zeroes.
    purchasers: null,
    suppliers: null,
    bidders: null,
    ocr_pages: value.ocr_pages,
    model_calls: value.model_calls,
    cache_hits: value.cache_hits,
    missing_fields: Object.entries(value.field_missing).map(([name, count]) => ({ name: missingFieldLabels[name] || name, count })),
    file_formats: fileFormats,
  }
}

export async function listBatches(includeHidden = false, signal?: AbortSignal): Promise<Batch[]> {
  return (await apiClient.get<Batch[]>('/batches', { params: includeHidden ? { include_hidden: true } : undefined, signal })).data
}
export async function setBatchVisibility(batchId: number, hidden: boolean): Promise<Batch> {
  return (await apiClient.patch<Batch>(`/batches/${batchId}/visibility`, { hidden })).data
}
export async function activateBatch(batchId: number): Promise<Batch> {
  return (await apiClient.post<Batch>(`/batches/${batchId}/activate`)).data
}
export async function uploadBatch(input: BatchUploadInput, onProgress?: (percent: number) => void): Promise<BatchUploadResponse> {
  const form = new FormData()
  form.append('name', input.name)
  form.append('batch_type', input.batch_type)
  form.append('html_zip', input.html_zip)
  if (input.attachment_zip) form.append('attachment_zip', input.attachment_zip)
  return (await apiClient.post<BatchUploadResponse>('/batches', form, {
    timeout: 0,
    onUploadProgress: (event) => event.total && onProgress?.(Math.round(event.loaded / event.total * 100)),
  })).data
}
export async function getJob(jobId: number, signal?: AbortSignal): Promise<Job> {
  return (await apiClient.get<Job>(`/jobs/${jobId}`, { signal })).data
}
export async function getLatestBatchJobId(batchId: number, signal?: AbortSignal): Promise<number> {
  const response = await apiClient.get<Pick<Job, 'id'>>(`/batches/${batchId}/progress`, { signal })
  return response.data.id
}
export async function getBatchQuality(batchId: number, signal?: AbortSignal): Promise<QualityStats> {
  const response = await apiClient.get<QualityStats | BackendQualityStats>(`/batches/${batchId}/quality`, { signal })
  return normalizeQualityStats(response.data)
}
export async function downloadBatchExport(batchId: number): Promise<Blob> {
  return (await apiClient.get<Blob>(`/batches/${batchId}/export.xlsx`, { responseType: 'blob', timeout: 60_000 })).data
}
