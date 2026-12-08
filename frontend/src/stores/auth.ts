import { defineStore } from 'pinia'
import { getSession, login, logout } from '@/api/auth'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    username: '',
    authenticated: false,
    checked: false,
  }),
  actions: {
    async ensureSession(force = false): Promise<boolean> {
      if (this.checked && !force) return this.authenticated
      try {
        const session = await getSession()
        this.username = session.username
        this.authenticated = true
      } catch {
        this.username = ''
        this.authenticated = false
      } finally {
        this.checked = true
      }
      return this.authenticated
    },
    async signIn(username: string, password: string): Promise<void> {
      const session = await login(username, password)
      this.username = session.username
      this.authenticated = true
      this.checked = true
    },
    async signOut(): Promise<void> {
      try {
        await logout()
      } finally {
        this.$reset()
        this.checked = true
      }
    },
  },
})
