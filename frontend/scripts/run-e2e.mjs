import { spawn } from 'node:child_process'
import process from 'node:process'

const node = process.execPath
const server = spawn(node, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5173', '--strictPort'], {
  env: { ...process.env, VITE_USE_MOCK: process.env.E2E_REAL_API === 'true' ? 'false' : 'true' },
  stdio: 'inherit',
  windowsHide: true,
  detached: process.platform !== 'win32',
})

async function waitForServer() {
  const deadline = Date.now() + 120_000
  while (Date.now() < deadline) {
    if (server.exitCode !== null) throw new Error(`Vite exited before readiness (${server.exitCode})`)
    try {
      const response = await fetch('http://127.0.0.1:5173')
      if (response.ok) return
    } catch {
      // The server is still starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 250))
  }
  throw new Error('Timed out waiting for the E2E Vite server')
}

function stopServer() {
  if (server.exitCode !== null) return
  if (process.platform === 'win32') server.kill('SIGTERM')
  else if (server.pid) try { process.kill(-server.pid, 'SIGTERM') } catch { /* already stopped */ }
  server.unref()
}

let exitCode = 1
try {
  await waitForServer()
  exitCode = await new Promise((resolve) => {
    const tests = spawn(node, ['node_modules/@playwright/test/cli.js', 'test'], { stdio: 'inherit', windowsHide: true })
    tests.on('exit', (code) => resolve(code ?? 1))
    tests.on('error', () => resolve(1))
  })
} catch (error) {
  console.error(error instanceof Error ? error.message : error)
} finally {
  stopServer()
}
process.exit(exitCode)
