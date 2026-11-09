export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    details: Record<string, unknown>
    request_id: string | null
  }
}

export interface PageResult<T> {
  batch_id: number
  page: number
  size: number
  total: number
  items: T[]
}

export interface AnalyticsResponse<T> {
  batch_id: number
  metric_definition: string
  query_ms: number
  data: T
}

export interface QueryState {
  loading: boolean
  error: string | null
}
