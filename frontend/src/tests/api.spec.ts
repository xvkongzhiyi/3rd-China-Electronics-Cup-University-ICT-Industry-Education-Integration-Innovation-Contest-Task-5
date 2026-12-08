import { describe, expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { server } from '@/mocks/server'
import { listItems } from '@/api/resources'
import { getBatchQuality, listBatches, setBatchVisibility } from '@/api/batches'
import { AppApiError } from '@/api/client'
import { getCommonPurchasers } from '@/api/analytics'

describe('API contracts', () => {
  it('hides a batch from the default list while keeping it recoverable', async () => {
    const before = await listBatches()
    const target = before.find((batch) => !batch.is_active)
    expect(target).toBeDefined()
    await setBatchVisibility(target!.id, true)
    expect((await listBatches()).some((batch) => batch.id === target!.id)).toBe(false)
    expect((await listBatches(true)).some((batch) => batch.id === target!.id)).toBe(true)
    await setBatchVisibility(target!.id, false)
    expect((await listBatches()).some((batch) => batch.id === target!.id)).toBe(true)
  })
  it('parses the frozen error envelope without exposing unsafe paths', async () => {
    server.use(http.get('/api/v1/items', () => HttpResponse.json({ error: { code: 'BROKEN', message: 'Traceback at C:\\secret\\server.py', details: {}, request_id: 'r1' } }, { status: 500 })))
    const error = await listItems({ batch_id: 1 }).catch((value: unknown) => value)
    expect(error).toBeInstanceOf(AppApiError)
    expect((error as AppApiError).message).toBe('服务暂时不可用，请稍后重试')
    expect((error as AppApiError).requestId).toBe('r1')
  })
  it('returns an empty analytics result as data, not an error', async () => {
    server.use(http.post('/api/v1/analytics/common-purchasers', () => HttpResponse.json({ batch_id: 1, metric_definition: '后端口径', query_ms: 1, data: [] })))
    const response = await getCommonPurchasers({ batch_id: 1, supplier_ids: [201, 202] })
    expect(response.data).toEqual([])
  })
  it('adapts the real backend quality response without inventing entity totals', async () => {
    server.use(http.get('/api/v1/batches/9/quality', () => HttpResponse.json({
      batch_id: 9,
      announcements: { completed: 7, failed: 1 },
      sources: { html_archive: 1, attachment_archive: 1, html: 8, pdf: 3, docx: 2 },
      parse_status: { parsed: 13, failed: 1 },
      projects: 7,
      line_items: 21,
      actual_items: 18,
      field_missing: { brand_raw: 4, unit_price_fen: 2 },
      review_issues: { LOW_CONFIDENCE: 3, PARSE_FAILED: 1 },
      ocr_pages: 5,
      model_calls: 7,
      vision_images: 0,
      cache_hits: 2,
    })))
    const quality = await getBatchQuality(9)
    expect(quality).toMatchObject({ notices: 8, attachments: 5, parsed: 13, failed: 1, review_required: 4, purchasers: null })
    expect(quality.missing_fields).toContainEqual({ name: '品牌', count: 4 })
    expect(quality.file_formats).toContainEqual({ name: 'PDF', count: 3 })
  })
})
