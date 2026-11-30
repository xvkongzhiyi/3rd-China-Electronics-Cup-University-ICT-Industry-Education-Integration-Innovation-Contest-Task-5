import { apiClient } from './client'

export interface AuthSession {
  username: string
  expires_at?: number
  auth_enabled: boolean
}

export async function getSession(): Promise<AuthSession> {
  const { data } = await apiClient.get<AuthSession>('/auth/me')
  return data
}

export async function login(username: string, password: string): Promise<AuthSession> {
  const { data } = await apiClient.post<AuthSession>('/auth/login', { username, password })
  return { ...data, auth_enabled: true }
}

export async function logout(): Promise<void> {
  await apiClient.post('/auth/logout')
}
