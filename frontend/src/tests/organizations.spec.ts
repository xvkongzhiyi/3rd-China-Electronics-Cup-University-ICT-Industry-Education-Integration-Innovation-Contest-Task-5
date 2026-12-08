import { describe, expect, it } from 'vitest'
import { addUniqueOrganization, hasValidOrganizationSet } from '@/utils/organizations'

const first = { id: 1, name: '甲公司', type: 'supplier' }
const second = { id: 2, name: '乙公司', type: 'supplier' }
describe('multi-organization selection', () => {
  it('deduplicates by backend id', () => expect(addUniqueOrganization([first], first)).toEqual([first]))
  it('requires at least two distinct ids', () => {
    expect(hasValidOrganizationSet([first, first])).toBe(false)
    expect(hasValidOrganizationSet([first, second])).toBe(true)
  })
})
