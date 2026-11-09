import { ref } from 'vue'
import { defineStore } from 'pinia'
import { getJob, getLatestBatchJobId } from '@/api/batches'
import type { Job } from '@/types/api'

export const useJobStore = defineStore('job', () => {
  const currentJob = ref<Job | null>(null)
  const networkError = ref<string | null>(null)
  let timer: ReturnType<typeof setTimeout> | null = null
  let controller: AbortController | null = null
  let lookupController: AbortController | null = null
  let generation = 0
  let failures = 0
  const configuredPollInterval = Number(import.meta.env.VITE_POLL_INTERVAL_MS || 5000)
  const pollInterval = Number.isFinite(configuredPollInterval) ? Math.max(3000, configuredPollInterval) : 5000

  function stopPolling(): void {
    generation += 1
    if (timer) clearTimeout(timer)
    timer = null
    controller?.abort()
    controller = null
    lookupController?.abort()
    lookupController = null
  }

  async function poll(jobId: number, run: number): Promise<void> {
    const requestController = new AbortController()
    controller = requestController
    try {
      const job = await getJob(jobId, requestController.signal)
      if (requestController.signal.aborted || run !== generation) return
      currentJob.value = job
      failures = 0; networkError.value = null
      if (job.status === 'completed' || job.status === 'failed') { stopPolling(); return }
      timer = setTimeout(() => void poll(jobId, run), pollInterval)
    } catch {
      if (requestController.signal.aborted || run !== generation) return
      failures += 1; networkError.value = '任务状态暂时无法获取，正在重试'
      timer = setTimeout(() => void poll(jobId, run), Math.min(pollInterval * 2 ** failures, 30_000))
    }
  }

  function startPolling(jobId: number): void {
    stopPolling()
    currentJob.value = null
    networkError.value = null
    failures = 0
    void poll(jobId, generation)
  }

  async function followBatch(batchId: number | null): Promise<void> {
    stopPolling()
    currentJob.value = null
    networkError.value = null
    if (batchId === null) return
    const run = generation
    const requestController = new AbortController()
    lookupController = requestController
    try {
      const jobId = await getLatestBatchJobId(batchId, requestController.signal)
      if (requestController.signal.aborted || run !== generation) return
      lookupController = null
      void poll(jobId, run)
    } catch {
      if (requestController.signal.aborted || run !== generation) return
      networkError.value = '当前批次任务状态暂时无法获取'
    }
  }

  return { currentJob, networkError, startPolling, followBatch, stopPolling }
})
