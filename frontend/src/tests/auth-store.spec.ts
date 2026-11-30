import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'

describe('reviewer auth store', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('restores, signs in and clears the reviewer session', async () => {
    const store = useAuthStore()
    expect(await store.ensureSession()).toBe(true)
    expect(store.username).toBe('reviewer')
    await store.signIn('reviewer', 'demo-password')
    expect(store.authenticated).toBe(true)
    await store.signOut()
    expect(store.authenticated).toBe(false)
    expect(store.username).toBe('')
  })
})
