export function shouldEnableMock(env: { DEV?: boolean; VITE_USE_MOCK?: string }): boolean {
  return env.DEV === true && env.VITE_USE_MOCK !== 'false'
}
