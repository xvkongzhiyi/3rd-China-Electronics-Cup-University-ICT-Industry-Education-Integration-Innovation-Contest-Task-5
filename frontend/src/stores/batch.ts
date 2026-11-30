import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { activateBatch as activateBatchApi, listBatches } from '@/api/batches'
import type { Batch } from '@/types/api'
import { getErrorMessage } from '@/api/client'

const STORAGE_KEY = 'ict-active-batch-id'

export const useBatchStore = defineStore('batch', () => {
  const batches = ref<Batch[]>([])
  const activeBatchId = ref<number | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const activeBatch = computed(() => batches.value.find((batch) => batch.id === activeBatchId.value) ?? null)

  async function loadBatches(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      batches.value = await listBatches()
      const saved = Number(localStorage.getItem(STORAGE_KEY))
      const validSaved = batches.value.some((batch) => batch.id === saved)
      activeBatchId.value = validSaved ? saved : (batches.value.find((batch) => batch.is_active)?.id ?? null)
      if (activeBatchId.value === null) localStorage.removeItem(STORAGE_KEY)
      else localStorage.setItem(STORAGE_KEY, String(activeBatchId.value))
    } catch (reason) {
      batches.value = []
      activeBatchId.value = null
      localStorage.removeItem(STORAGE_KEY)
      error.value = getErrorMessage(reason)
    } finally { loading.value = false }
  }

  async function activateBatch(batchId: number): Promise<void> {
    const active = await activateBatchApi(batchId)
    batches.value = batches.value.map((batch) => ({ ...batch, is_active: batch.id === active.id }))
    activeBatchId.value = active.id
    localStorage.setItem(STORAGE_KEY, String(active.id))
  }

  return { batches, activeBatchId, activeBatch, loading, error, loadBatches, activateBatch }
})
