import { describe, expect, it } from 'vitest'
import { displayNullable, formatFen, formatJobDuration, jobElapsedSeconds } from '@/utils/format'

describe('formatFen', () => {
  it('distinguishes null from zero', () => {
    expect(formatFen(null)).toBe('—')
    expect(formatFen(0)).toBe('0.00 元')
  })
  it('keeps decimal quantity text and original unit untouched', () => {
    expect(displayNullable('12.75㎡')).toBe('12.75㎡')
    expect(displayNullable('1批')).toBe('1批')
  })
  it('formats fen in yuan and ten-thousand yuan', () => {
    expect(formatFen(123456)).toBe('1,234.56 元')
    expect(formatFen(123456, 'wan')).toBe('0.1235 万元')
  })
})

describe('job processing clock', () => {
  it('measures from import completion, not worker start or browser upload', () => {
    const job = {
      id: 1, batch_id: 1, status: 'completed' as const, total: 10, processed: 10, failed: 0,
      current_stage: 'completed', import_completed_at: '2026-10-18T00:00:00Z',
      started_at: '2026-10-18T00:00:10Z', finished_at: '2026-10-18T01:01:05Z', error: null,
    }
    expect(jobElapsedSeconds(job)).toBe(3665)
    expect(formatJobDuration(3665)).toBe('1小时1分5秒')
    expect(jobElapsedSeconds({ ...job, import_completed_at: null })).toBeNull()
  })
})
