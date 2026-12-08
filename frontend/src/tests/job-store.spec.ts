import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import BatchView from '@/views/BatchView.vue'

const mocks = vi.hoisted(() => ({ getJob: vi.fn(), getLatestBatchJobId: vi.fn() }))
vi.mock('@/api/batches', () => ({
  getJob: mocks.getJob,
  getLatestBatchJobId: mocks.getLatestBatchJobId,
  uploadBatch: vi.fn(),
  listBatches: vi.fn(async () => []),
  activateBatch: vi.fn(),
  downloadBatchExport: vi.fn(),
}))

import { useJobStore } from '@/stores/job'

const completed = { id: 9, batch_id: 1, status: 'completed', total: 100, processed: 100, failed: 0, current_stage: '完成', started_at: null, finished_at: null, error: null }

describe('job polling lifecycle', () => {
  beforeEach(() => { setActivePinia(createPinia()); mocks.getJob.mockReset(); mocks.getLatestBatchJobId.mockReset(); vi.useFakeTimers() })
  afterEach(() => vi.useRealTimers())

  it('stops scheduling requests after a terminal status', async () => {
    mocks.getJob.mockResolvedValue(completed)
    const store = useJobStore(); store.startPolling(9)
    await Promise.resolve(); await Promise.resolve()
    await vi.advanceTimersByTimeAsync(20_000)
    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    expect(store.currentJob?.status).toBe('completed')
  })

  it('keeps polling when the upload page unmounts', () => {
    mocks.getJob.mockImplementation((_id: number, signal: AbortSignal) => new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))))
    const pinia = createPinia(); setActivePinia(pinia)
    const store = useJobStore(); const stop = vi.spyOn(store, 'stopPolling')
    store.startPolling(9)
    const wrapper = mount(BatchView, { global: { plugins: [pinia, ElementPlus] } })
    wrapper.unmount()
    expect(stop).not.toHaveBeenCalled()
    store.stopPolling()
  })

  it('resumes the latest job for an active batch and polls every five seconds', async () => {
    mocks.getLatestBatchJobId.mockResolvedValue(9)
    mocks.getJob.mockResolvedValueOnce({ ...completed, status: 'processing', processed: 50, finished_at: null }).mockResolvedValueOnce(completed)
    const store = useJobStore()
    await store.followBatch(1)
    await Promise.resolve(); await Promise.resolve()
    expect(mocks.getLatestBatchJobId).toHaveBeenCalledWith(1, expect.any(AbortSignal))
    expect(store.currentJob?.processed).toBe(50)
    await vi.advanceTimersByTimeAsync(5_000)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    expect(store.currentJob?.status).toBe('completed')
  })
})
