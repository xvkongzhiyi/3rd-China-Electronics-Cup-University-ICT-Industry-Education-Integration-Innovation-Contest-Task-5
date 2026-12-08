import axios, { AxiosError } from 'axios'
import type { ApiErrorEnvelope } from '@/types/api'

export class AppApiError extends Error {
  constructor(
    message: string,
    public readonly status: number | null,
    public readonly code: string,
    public readonly requestId: string | null = null,
  ) { super(message); this.name = 'AppApiError' }
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 15_000,
  withCredentials: true,
  headers: { Accept: 'application/json' },
})

const statusMessages: Record<number, string> = {
  401: '登录状态已失效，请重新登录',
  403: '当前账号无权执行此操作',
  404: '请求的数据不存在或已被删除',
  422: '提交的数据不符合要求，请检查后重试',
  500: '服务暂时不可用，请稍后重试',
}

function safeMessage(value: unknown, fallback: string): string {
  if (typeof value !== 'string' || !value.trim()) return fallback
  const unsafe = /<[^>]+>|(?:[A-Za-z]:\\|\/(?:home|var|etc|srv)\/)|traceback|stack trace/i
  return unsafe.test(value) ? fallback : value.slice(0, 300)
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorEnvelope>) => {
    const status = error.response?.status ?? null
    const envelope = error.response?.data?.error
    const fallback = status ? (statusMessages[status] || `请求失败（${status}）`) : (error.code === 'ECONNABORTED' ? '请求超时，请重试' : '网络连接失败，请检查服务状态')
    throw new AppApiError(safeMessage(envelope?.message, fallback), status, envelope?.code || error.code || 'UNKNOWN_ERROR', envelope?.request_id || null)
  },
)

export function getErrorMessage(error: unknown): string {
  return error instanceof AppApiError ? error.message : '发生未知错误，请重试'
}
