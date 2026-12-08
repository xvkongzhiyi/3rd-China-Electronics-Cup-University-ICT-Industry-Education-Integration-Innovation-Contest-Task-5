import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { askQuestion } from '@/api/ask'
import AskResultTable from '@/components/AskResultTable.vue'
import BarChart from '@/components/BarChart.vue'

describe('智能问数', () => {
  it('uses yuan for chart values and the currency tooltip', () => {
    const view = mount(AskResultTable, {
      props: {
        result: {
          title: '成交额',
          columns: [{ key: 'name', label: '月份', kind: 'text' }, { key: 'value', label: '金额（元）', kind: 'money' }],
          rows: [{ name: '6月', value: 10500 }, { name: '7月', value: 25060 }, { name: '8月', value: null }],
          total: 3,
          chart: { label_key: 'name', value_key: 'value' },
        },
      },
      global: { stubs: { BarChart: true, 'el-table': true, 'el-table-column': true } },
    })
    const chart = view.getComponent(BarChart)
    expect(chart.props('labels')).toEqual(['7月', '6月'])
    expect(chart.props('values')).toEqual([250.6, 105])
    expect(chart.props('valueFormatter')?.(250.6)).toBe('250.60 元')
  })

  it('serves a batch-scoped example in mock mode', async () => {
    const result = await askQuestion('当前批次有多少个项目？', 1, null, null, [], new AbortController().signal)
    expect(result.status).toBe('answered')
    expect(result.batch_id).toBe(1)
    expect(result.answer?.metric_definition).toContain('开发样例')
  })
})
