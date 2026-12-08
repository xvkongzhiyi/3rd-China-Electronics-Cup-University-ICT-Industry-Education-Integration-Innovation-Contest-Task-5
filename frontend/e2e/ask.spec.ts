import { expect, test } from '@playwright/test'

test.describe('智能问数真实 API 联调', () => {
  test.skip(process.env.E2E_REAL_API !== 'true', '需要本地 API 和独立测试数据库')

  test('queries, follows up, confirms an organization, opens evidence and clears on batch switch', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('ict-active-batch-id', '1'))
    await page.goto('/ask')
    await expect(page.getByLabel('采购数据问题')).toBeVisible()
    await expect(page.getByText('演示数据', { exact: true })).toHaveCount(0)
    const input = page.getByLabel('采购数据问题')
    async function ask(question: string) {
      await input.fill(question)
      const reply = page.waitForResponse(response => response.url().endsWith('/api/v1/ask') && response.request().method() === 'POST')
      await page.getByRole('button', { name: '查询', exact: true }).click()
      if (process.env.E2E_REAL_MODEL === 'true') {
        const response = await reply
        expect(response.ok()).toBe(true)
        const body = await response.json()
        expect(['model', 'confirmed']).toContain(body.planner)
        if (body.planner === 'model') expect(body.model_name).toBe('deepseek-v4.1-flash-1017')
      } else await reply
    }
    await ask('当前批次有多少个项目？')
    await expect(page.getByText('符合条件的项目共 3 个。', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: '设备采购项目', exact: true }).click()
    await expect(page.getByRole('heading', { name: '来源证据' })).toBeVisible()
    await expect(page.getByText('设备采购公告', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Close this dialog' }).click()
    await ask('按月统计成交金额')
    const monthly = page.locator('.ask-turn').last()
    await expect(monthly.getByText('100.00 元', { exact: true })).toBeVisible()
    await expect(monthly.getByText('200.00 元', { exact: true })).toBeVisible()
    await expect(monthly.getByRole('img', { name: '统计柱状图' })).toBeVisible()
    await ask('只看 2026 年 6 月')
    await expect(page.locator('.ask-turn').last().getByText('2026-06', { exact: true })).toBeVisible()
    await expect(page.locator('.ask-turn').last().getByText('2026-07', { exact: true })).toHaveCount(0)
    await ask('“采购单位”的供应商按中标次数排行')
    await page.getByRole('button', { name: '采购单位P', exact: true }).click()
    await expect(page.locator('.ask-turn').last().getByText('供应商A', { exact: true })).toBeVisible()
    await ask('前 1 名')
    await expect(page.locator('.ask-turn').last().locator('.el-table__body-wrapper tbody tr')).toHaveCount(1)
    await page.screenshot({ path: 'test-results/ask-real-api.png', fullPage: true })
    await page.locator('.batch-selector .el-select').click()
    await page.locator('.el-select-dropdown__item').filter({ hasText: '评分' }).click()
    await expect(page.locator('.ask-turn')).toHaveCount(0)
    await ask('当前批次有多少个项目？')
    await expect(page.getByText('符合条件的项目共 1 个。', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: '新对话' }).click()
    await expect(page.locator('.ask-turn')).toHaveCount(0)
  })

  for (const width of [390, 1366]) {
    test(`问数页面在 ${width}px 宽度下没有横向溢出`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/ask')
      await expect(page.getByLabel('采购数据问题')).toBeVisible()
      const size = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }))
      expect(size.scroll).toBeLessThanOrEqual(size.client + 1)
    })
  }
})
