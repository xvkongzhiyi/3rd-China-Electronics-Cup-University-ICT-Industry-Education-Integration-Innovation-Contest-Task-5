import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './styles.css'
import App from './App.vue'
import { router } from './router'
import { shouldEnableMock } from './utils/mock'

async function bootstrap(): Promise<void> {
  if (import.meta.env.DEV && shouldEnableMock(import.meta.env)) {
    const { worker } = await import('./mocks/browser')
    await worker.start({ onUnhandledRequest: 'bypass', serviceWorker: { url: '/mockServiceWorker.js' } })
  }
  const app = createApp(App); const pinia = createPinia(); app.use(pinia); app.use(router); app.use(ElementPlus)
  await router.isReady()
  app.mount('#app')
}
void bootstrap()
