import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import BatchView from '@/views/BatchView.vue'
import { useJobStore } from '@/stores/job'
import type { Batch, Job, JobStatus } from '@/types/api'

const mocks = vi.hoisted(() => ({ listBatches: vi.fn(), getJob: vi.fn() }))
vi.mock('@/api/batches', () => ({
  ...mocks,
  getLatestBatchJobId: vi.fn(),
  uploadBatch: vi.fn(),
  activateBatch: vi.fn(),
  setBatchVisibility: vi.fn(),
  downloadBatchExport: vi.fn(),
}))

function batch(status: JobStatus): Batch {
  return { id: 1, name: '附件上传批次', batch_type: 'user', status, is_active: false, is_hidden: false }
}
function job(status: JobStatus): Job {
  return { id: 9, batch_id: 1, status, total: 10, processed: status === 'processing' ? 5 : 10,
    failed: status === 'failed' ? 10 : 0, current_stage: status, started_at: null, finished_at: null, error: null }
}

describe('batch management status refresh', () => {
  let wrapper: ReturnType<typeof mount> | undefined
  beforeEach(() => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    mocks.listBatches.mockReset()
    mocks.getJob.mockReset()
  })
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    useJobStore().stopPolling()
    vi.useRealTimers()
  })

  it.each([
    ['completed', '已完成', false],
    ['failed', '处理失败', true],
  ] as const)('refreshes the table and export button when polling reaches %s', async (status, label, disabled) => {
    mocks.listBatches.mockResolvedValueOnce([batch('processing')]).mockResolvedValue([batch(status)])
    mocks.getJob.mockResolvedValueOnce(job('processing')).mockResolvedValue(job(status))
    wrapper = mount(BatchView, { global: { plugins: [ElementPlus] } })
    await flushPromises()
    const row = () => wrapper!.find('.el-table__body-wrapper tbody tr')
    const download = () => row().findAll('button').find((button) => button.text().includes('下载 XLSX'))!
    expect(row().text()).toContain('处理中')
    expect(download().attributes('disabled')).toBeDefined()

    useJobStore().startPolling(9)
    await flushPromises()
    await vi.advanceTimersByTimeAsync(5_000)
    await flushPromises()

    expect(row().text()).toContain(label)
    expect(download().attributes('disabled') !== undefined).toBe(disabled)
    expect(mocks.listBatches).toHaveBeenCalledTimes(2)
    expect(mocks.listBatches).toHaveBeenLastCalledWith(true)
  })

  it('does not let a slow initial list overwrite the refreshed terminal status', async () => {
    let resolveInitial!: (batches: Batch[]) => void
    mocks.listBatches.mockImplementationOnce(() => new Promise<Batch[]>((resolve) => { resolveInitial = resolve }))
      .mockResolvedValue([batch('completed')])
    mocks.getJob.mockResolvedValue(job('completed'))
    wrapper = mount(BatchView, { global: { plugins: [ElementPlus] } })
    useJobStore().startPolling(9)
    await flushPromises()
    expect(wrapper.find('.el-table__body-wrapper tbody tr').text()).toContain('已完成')

    resolveInitial([batch('processing')])
    await flushPromises()
    expect(wrapper.find('.el-table__body-wrapper tbody tr').text()).toContain('已完成')
  })
})
