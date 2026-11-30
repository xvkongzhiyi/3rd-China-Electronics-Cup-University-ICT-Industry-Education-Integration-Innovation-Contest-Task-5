import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useBatchStore } from '@/stores/batch'

vi.mock('@/api/batches', () => ({
  listBatches: vi.fn(async () => [
    { id: 1, name: '旧批次', batch_type: 'baseline', status: 'completed', is_active: true },
    { id: 2, name: '新批次', batch_type: 'evaluation', status: 'completed', is_active: false },
  ]),
  activateBatch: vi.fn(async (id: number) => ({ id, name: '新批次', batch_type: 'evaluation', status: 'completed', is_active: true })),
}))

describe('batch store', () => {
  beforeEach(() => { setActivePinia(createPinia()); localStorage.clear() })
  it('validates persisted id and switches using backend id', async () => {
    localStorage.setItem('ict-active-batch-id', '999')
    const store = useBatchStore(); await store.loadBatches()
    expect(store.activeBatchId).toBe(1)
    await store.activateBatch(2)
    expect(store.activeBatchId).toBe(2)
    expect(localStorage.getItem('ict-active-batch-id')).toBe('2')
  })
})
