const mockFlag = process.env.VITE_USE_MOCK
if (mockFlag && mockFlag.toLowerCase() === 'true') {
  console.error('拒绝生产构建：VITE_USE_MOCK=true。请关闭 Mock 后重试。')
  process.exit(1)
}
