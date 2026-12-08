import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { describe, expect, it } from 'vitest'
import StatusTag from '@/components/StatusTag.vue'
import { batchTypeLabel, formatStage, jobStatusLabel } from '@/utils/status'

describe('localized status presentation', () => {
  it('renders Chinese labels without changing API enum values', () => {
    const raw = { status: 'processing' as const, batch_type: 'evaluation' as const }
    expect(mount(StatusTag, { props: { status: raw.status }, global: { plugins: [ElementPlus] } }).text()).toBe('处理中')
    expect(jobStatusLabel[raw.status]).toBe('处理中')
    expect(batchTypeLabel[raw.batch_type]).toBe('评测批次')
    expect(raw).toEqual({ status: 'processing', batch_type: 'evaluation' })
  })

  it('uses a readable fallback for unknown backend stages', () => {
    expect(formatStage('entity_linking')).toBe('entity linking')
    expect(formatStage('模型抽取')).toBe('实体抽取')
  })
})
