import { defineConfig, devices } from '@playwright/test'

const realApi = process.env.E2E_REAL_API === 'true'
const layoutURL = 'http://127.0.0.1:5174'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  retries: process.env.CI ? 2 : 0,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
    channel: process.env.E2E_BROWSER_CHANNEL || undefined,
  },
  // Layout tests supply their own API responses through Playwright routes.
  // Give them a Vite instance without MSW when the review suite uses mock data.
  webServer: realApi ? undefined : {
    command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5174 --strictPort',
    url: layoutURL,
    env: { VITE_USE_MOCK: 'false' },
  },
  projects: [
    {
      name: 'chromium',
      testIgnore: realApi
        ? ['**/ask-layout.spec.ts', '**/review-workflow.spec.ts']
        : ['**/ask-layout.spec.ts', '**/ask.spec.ts'],
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'chromium-layout',
      testMatch: '**/ask-layout.spec.ts',
      use: { ...devices['Desktop Chrome'], baseURL: realApi ? 'http://127.0.0.1:5173' : layoutURL },
    },
  ],
})
