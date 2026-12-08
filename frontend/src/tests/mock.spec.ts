import { describe, expect, it } from 'vitest'
import { shouldEnableMock } from '@/utils/mock'

describe('mock activation guard', () => {
  it('only enables mocks in development with explicit flag', () => {
    expect(shouldEnableMock({ DEV: true, VITE_USE_MOCK: 'true' })).toBe(true)
    expect(shouldEnableMock({ DEV: true })).toBe(true)
    expect(shouldEnableMock({ DEV: false, VITE_USE_MOCK: 'true' })).toBe(false)
    expect(shouldEnableMock({ DEV: true, VITE_USE_MOCK: 'false' })).toBe(false)
  })
})
