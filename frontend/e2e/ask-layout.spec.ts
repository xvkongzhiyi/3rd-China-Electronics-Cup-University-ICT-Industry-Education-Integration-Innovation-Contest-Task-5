import { expect, test } from '@playwright/test'

for (const width of [390, 1366]) {
  test(`chat keeps the composer visible and scrolls its history at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname
      if (path.endsWith('/auth/me')) return route.fulfill({ json: { username: 'reviewer', auth_enabled: false } })
      if (path.endsWith('/batches')) return route.fulfill({ json: [{ id: 1, name: '布局测试', batch_type: 'user', status: 'completed', is_active: true }] })
      if (path.endsWith('/progress')) return route.fulfill({ status: 404, json: { error: { message: '没有处理任务' } } })
      if (path.endsWith('/ask')) {
        const { question } = route.request().postDataJSON() as { question: string }
        return route.fulfill({ json: {
          batch_id: 1, status: 'answered', message: `已查询：${question}`, planner: 'rules', model_name: null,
          interpretation: '当前批次', elapsed_ms: 1, context: null, option_slot: null, options: [], suggestions: [],
          answer: { summary: '查询完成', metric_definition: '布局测试数据', tables: [], sources: [] },
        } })
      }
      return route.fulfill({ status: 404, json: {} })
    })
    await page.goto('/ask')
    const items = page.locator('.sidebar .el-menu-item')
    await expect(items.nth(4)).toHaveAttribute('aria-label', '运行质量')
    await expect(items.nth(5)).toHaveAttribute('aria-label', '智能问数')
    await expect(page.getByText('今天想了解哪些采购数据？')).toBeVisible()
    const input = page.getByLabel('采购数据问题')
    const history = page.getByRole('region', { name: '问数记录' })
    const composer = page.locator('.ask-composer')
    for (let index = 1; index <= 14; index++) {
      await input.fill(`第 ${index} 次提问`)
      await input.press('Enter')
      await expect(page.locator('.ask-turn').last().getByRole('status')).toHaveText(`已查询：第 ${index} 次提问`)
    }
    await expect(page.locator('.ask-turn')).toHaveCount(14)
    await expect(composer).toBeInViewport()
    await expect.poll(() => history.evaluate(el => el.scrollHeight - el.clientHeight - el.scrollTop)).toBeLessThan(5)
    const before = await composer.boundingBox()
    expect(await history.evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true)
    await history.evaluate(el => { el.scrollTop = 0; el.dispatchEvent(new Event('scroll')) })
    await expect(page.getByRole('button', { name: '回到最新消息 ↓' })).toBeVisible()
    await expect(page.locator('.ask-user-bubble').first()).toBeInViewport()
    await expect(composer).toBeInViewport()
    const after = await composer.boundingBox()
    expect(after?.y).toBe(before?.y)
    await page.getByRole('button', { name: '回到最新消息 ↓' }).click()
    await expect.poll(() => history.evaluate(el => el.scrollHeight - el.clientHeight - el.scrollTop)).toBeLessThan(5)
    await input.fill('多行问题')
    await input.press('Shift+Enter')
    await input.pressSequentially('补充条件')
    await expect(input).toHaveValue('多行问题\n补充条件')
    await expect(page.locator('.ask-turn')).toHaveCount(14)
    const dimensions = await page.evaluate(() => ({ width: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth, height: window.innerHeight, scrollHeight: document.documentElement.scrollHeight }))
    expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.width + 1)
    expect(dimensions.scrollHeight).toBeLessThanOrEqual(dimensions.height + 1)
    await page.screenshot({ path: `test-results/ask-chat-${width}.png` })
    await page.getByRole('button', { name: '新对话' }).click()
    await expect(page.locator('.ask-turn')).toHaveCount(0)
    await expect(input).toHaveValue('')
  })
}
