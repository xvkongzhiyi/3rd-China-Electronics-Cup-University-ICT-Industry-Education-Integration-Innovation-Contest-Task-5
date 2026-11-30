import { describe, expect, it } from 'vitest'
import { items, itemDetails } from '@/mocks/fixtures/data'

describe('seven-field item contract', () => {
  it('keeps all seven display fields and evidence link', () => {
    const item = items[0]!
    expect(item).toMatchObject({ product_service_name: expect.any(String), category: null, brand: null, model: null, unit_price_fen: 0, quantity: '12.75㎡', total_price_fen: null })
    expect(itemDetails[item.id]!.evidence_id).toBeTypeOf('number')
  })
})
