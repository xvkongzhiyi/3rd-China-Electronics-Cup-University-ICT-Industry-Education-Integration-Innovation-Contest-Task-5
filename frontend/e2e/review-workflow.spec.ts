import { expect, test, type Page } from '@playwright/test'

async function chooseRemote(page: Page, query: string): Promise<void> {
  const select = page.locator('.main-content .el-select').last()
  await expect(select).toBeVisible()
  await select.click()
  const input = select.getByRole('combobox')
  await input.fill(query)
  await expect(page.locator('.el-select-dropdown__item').filter({ hasText: query })).toBeVisible()
  await page.locator('.el-select-dropdown__item').filter({ hasText: query }).click()
}

test('selects a batch and opens the seven-field item list and evidence', async ({ page }) => {
  await page.goto('/items')
  await expect(page.getByText('计算设备与服务 1', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '查看详情' }).first().click()
  await expect(page.getByText('标的详情')).toBeVisible()
  await page.getByRole('button', { name: '查看来源证据' }).click()
  await expect(page.getByRole('heading', { name: '来源证据' })).toBeVisible()
  await expect(page.getByText(/品牌：长江/)).toBeVisible()
})

test('uploads two zip files, observes completion, and downloads XLSX', async ({ page }) => {
  await page.goto('/batches')
  await page.getByLabel('批次名称').fill('E2E 上传批次')
  const inputs = page.locator('input[type=file]')
  await inputs.nth(0).setInputFiles({ name: 'html.zip', mimeType: 'application/zip', buffer: Buffer.from('PK mock html') })
  await inputs.nth(1).setInputFiles({ name: 'attachments.zip', mimeType: 'application/zip', buffer: Buffer.from('PK mock attachments') })
  await page.getByRole('button', { name: '上传并开始处理' }).click()
  const taskCard = page.locator('.section-card').filter({ hasText: '处理任务 #' })
  await expect(taskCard.getByText('已完成', { exact: true })).toBeVisible({ timeout: 12_000 })
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '下载 XLSX' }).first().click()
  expect((await download).suggestedFilename()).toContain('.xlsx')
})

test('executes all five analytics scenarios from backend responses', async ({ page }) => {
  await page.goto('/analytics/top-suppliers'); await chooseRemote(page, '海州'); await page.getByRole('button', { name: '查询合作供应商' }).click(); await expect(page.getByRole('heading', { name: '中标供应商 · 金额 TOP5' })).toBeVisible()
  await page.goto('/analytics/frequent-bidders'); await chooseRemote(page, '海州'); await page.getByRole('button', { name: '查询投标关系' }).click(); await expect(page.getByRole('heading', { name: '高频二元组合' })).toBeVisible()
  await page.goto('/analytics/co-bidders'); await chooseRemote(page, '长江'); await page.getByRole('button', { name: '查询共同竞标主体' }).click(); await expect(page.getByRole('heading', { name: '全部共同参与主体' })).toBeVisible()
  await page.goto('/analytics/common-purchasers'); await chooseRemote(page, '长江'); await page.getByRole('button', { name: '添加' }).click(); await chooseRemote(page, '昆仑'); await page.getByRole('button', { name: '添加' }).click(); await page.getByRole('button', { name: '查询共同采购单位' }).click(); await expect(page.getByRole('heading', { name: '共同采购单位结果' })).toBeVisible()
  await page.goto('/analytics/joint-bids'); await chooseRemote(page, '长江'); await page.getByRole('button', { name: '添加' }).click(); await chooseRemote(page, '昆仑'); await page.getByRole('button', { name: '添加' }).click(); await page.getByRole('button', { name: '查询共同参与项目' }).click(); await expect(page.getByRole('heading', { name: '共同参与项目结果' })).toBeVisible(); await expect(page.getByText('长江科技有限公司：中标', { exact: true })).toBeVisible()
})

test('shows safe 422 feedback for invalid ZIP', async ({ page }) => {
  await page.goto('/batches')
  await page.getByLabel('批次名称').fill('非法包检查')
  await page.locator('input[type=file]').first().setInputFiles({ name: 'invalid.zip', mimeType: 'application/zip', buffer: Buffer.from('not a zip') })
  await page.getByRole('button', { name: '上传并开始处理' }).click()
  await expect(page.getByText('HTML 压缩包格式无效')).toBeVisible()
})

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
  test(`keeps primary actions visible without page overflow at ${viewport.width}x${viewport.height}`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await page.goto('/data-access')
    await expect(page.getByRole('button', { name: '上传并开始处理' })).toBeVisible()
    await expect(page.getByText('演示数据', { exact: true })).toBeVisible()
    const dimensions = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth }))
    expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth + 1)
  })
}
