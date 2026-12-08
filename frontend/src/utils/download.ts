import { downloadBatchExport } from '@/api/batches'

export async function downloadXlsx(batchId: number): Promise<void> {
  const blob = await downloadBatchExport(batchId)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `batch-${batchId}-result.xlsx`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
