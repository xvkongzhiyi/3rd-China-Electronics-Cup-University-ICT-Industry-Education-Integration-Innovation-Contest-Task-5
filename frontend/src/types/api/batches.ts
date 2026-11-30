export type BatchType = 'baseline' | 'evaluation' | 'user'
export type JobStatus = 'created' | 'queued' | 'processing' | 'completed' | 'failed'

export interface Batch {
  id: number
  name: string
  batch_type: BatchType
  status: JobStatus
  is_active: boolean
  is_hidden: boolean
}

export interface BatchUploadResponse {
  batch_id: number
  job_id: number
  status: JobStatus
  html_count: number
  attachment_count: number
  missing_attachment_count: number
}

export interface Job {
  id: number
  batch_id: number
  status: JobStatus
  total: number
  processed: number
  failed: number
  current_stage: string | null
  import_completed_at?: string | null
  started_at: string | null
  finished_at: string | null
  error: string | null
}

export interface QualityStats {
  batch_id: number
  notices: number
  attachments: number
  parsed: number
  failed: number
  review_required: number
  line_items: number
  purchasers: number | null
  suppliers: number | null
  bidders: number | null
  ocr_pages: number
  model_calls: number
  cache_hits: number
  missing_fields: Array<{ name: string; count: number }>
  file_formats: Array<{ name: string; count: number }>
}

export interface BackendQualityStats {
  batch_id: number
  announcements: Record<string, number>
  sources: Record<string, number>
  parse_status: Record<string, number>
  projects: number
  line_items: number
  actual_items: number
  field_missing: Record<string, number>
  review_issues: Record<string, number>
  ocr_pages: number
  model_calls: number
  vision_images: number
  cache_hits: number
}

export interface BatchUploadInput {
  name: string
  batch_type: BatchType
  html_zip: File
  attachment_zip?: File
}
