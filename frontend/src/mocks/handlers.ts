import { delay, http, HttpResponse } from 'msw'
import type { AskResponse, AskTable } from '@/api/ask'
import { batches, coBidders, commonPurchasers, evidence, itemDetails, items, organizations, projects, quality, supplierMetrics } from './fixtures/data'

const base = '/api/v1'
let uploadAttempts = 0
const jobs = new Map<number, number>()
const analytics = <T>(batchId: number, metric: string, data: T) => ({ batch_id: batchId, metric_definition: metric, query_ms: 18.4, data })
const error = (status: number, code: string, message: string) => HttpResponse.json({ error: { code, message, details: {}, request_id: 'mock-request-id' } }, { status })
const batchId = (url: URL) => Number(url.searchParams.get('batch_id') || 0)

export const handlers = [
  http.get(`${base}/auth/me`, () => HttpResponse.json({ username: 'reviewer', auth_enabled: true, expires_at: Math.floor(Date.now() / 1000) + 3600 })),
  http.post(`${base}/auth/login`, async ({ request }) => { const body = await request.json() as { username: string; password: string }; return body.username === 'reviewer' && body.password ? HttpResponse.json({ username: 'reviewer', auth_enabled: true, expires_at: Math.floor(Date.now() / 1000) + 3600 }) : error(401, 'UNAUTHORIZED', '用户名或密码错误') }),
  http.post(`${base}/auth/logout`, () => new HttpResponse(null, { status: 204 })),
  http.get(`${base}/batches`, ({ request }) => HttpResponse.json(new URL(request.url).searchParams.get('include_hidden') === 'true' ? batches : batches.filter((batch) => !batch.is_hidden))),
  http.post(`${base}/batches`, async ({ request }) => {
    const form = await request.formData(); const html = form.get('html_zip')
    if (!(html instanceof File) || !html.name.toLowerCase().endsWith('.zip') || html.name.includes('invalid')) return error(422, 'INVALID_ARCHIVE', 'HTML 压缩包格式无效')
    uploadAttempts += 1; const jobId = String(form.get('name')).includes('失败') ? 999 : 900 + uploadAttempts; jobs.set(jobId, 0)
    return HttpResponse.json({ batch_id: 10 + uploadAttempts, job_id: jobId, status: 'queued', html_count: 100, attachment_count: form.get('attachment_zip') ? 94 : 0, missing_attachment_count: form.get('attachment_zip') ? 6 : 100 }, { status: 202 })
  }),
  http.post(`${base}/batches/:id/activate`, ({ params }) => { const id = Number(params.id); batches.forEach((b) => { b.is_active = b.id === id }); return HttpResponse.json(batches.find((b) => b.id === id) || batches[0]) }),
  http.patch(`${base}/batches/:id/visibility`, async ({ params, request }) => { const batch = batches.find((item) => item.id === Number(params.id)); if (!batch) return error(404, 'NOT_FOUND', '批次不存在'); const body = await request.json() as { hidden: boolean }; if (body.hidden && batch.is_active) return error(409, 'CONFLICT', '请先切换当前批次'); batch.is_hidden = body.hidden; return HttpResponse.json(batch) }),
  http.get(`${base}/batches/:id/progress`, ({ params }) => HttpResponse.json({ id: Number(params.id), batch_id: Number(params.id) })),
  http.get(`${base}/jobs/:id`, ({ params }) => { const id = Number(params.id); const step = (jobs.get(id) || 0) + 1; jobs.set(id, step); const failedJob = id === 999; const processed = failedJob ? 42 : Math.min(step * 35, 100); const timestamp = new Date().toISOString(); return HttpResponse.json({ id, batch_id: id <= 2 ? id : 11, status: failedJob ? 'failed' : processed >= 100 ? 'completed' : 'processing', total: 100, processed, failed: failedJob ? 3 : 2, current_stage: failedJob ? '附件解析' : processed >= 100 ? '完成' : (processed > 60 ? '模型抽取' : '文档解析'), import_completed_at: timestamp, started_at: timestamp, finished_at: failedJob || processed >= 100 ? timestamp : null, error: failedJob ? '部分附件格式不受支持，任务已安全停止' : null }) }),
  http.get(`${base}/batches/:id/quality`, ({ params }) => HttpResponse.json({ ...quality, batch_id: Number(params.id) })),
  http.get(`${base}/batches/:id/export.xlsx`, () => new HttpResponse(new Uint8Array([80, 75, 3, 4]), { headers: { 'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'Content-Disposition': 'attachment; filename="result.xlsx"' } })),
  http.get(`${base}/projects`, ({ request }) => { const url = new URL(request.url); const b = batchId(url); const q = url.searchParams.get('q')?.toLowerCase() || ''; const page = Number(url.searchParams.get('page') || 1); const size = Number(url.searchParams.get('size') || 20); const filtered = projects.filter((x) => x.name.toLowerCase().includes(q)); return HttpResponse.json({ batch_id: b, page, size, total: filtered.length, items: filtered.slice((page - 1) * size, page * size) }) }),
  http.get(`${base}/items`, async ({ request }) => { const url = new URL(request.url); const q = url.searchParams.get('q')?.toLowerCase() || ''; if (q === 'timeout') await delay(16_000); if (q === 'server-error') return error(500, 'INTERNAL_ERROR', '服务暂时不可用'); const b = batchId(url); const page = Number(url.searchParams.get('page') || 1); const size = Number(url.searchParams.get('size') || 20); const filtered = items.filter((x) => x.product_service_name.toLowerCase().includes(q)); return HttpResponse.json({ batch_id: b, page, size, total: filtered.length, items: filtered.slice((page - 1) * size, page * size) }) }),
  http.get(`${base}/items/:id`, ({ params }) => { const detail = itemDetails[Number(params.id)]; return detail ? HttpResponse.json(detail) : error(404, 'ITEM_NOT_FOUND', '标的不存在') }),
  http.get(`${base}/organizations/suggest`, ({ request }) => { const url = new URL(request.url); const q = url.searchParams.get('q') || ''; const type = url.searchParams.get('type'); return HttpResponse.json({ batch_id: batchId(url), items: organizations.filter((x) => (!type || x.type === type) && x.name.includes(q)) }) }),
  http.get(`${base}/evidence/:id`, ({ params }) => HttpResponse.json({ ...evidence, id: Number(params.id) })),
  http.post(`${base}/ask`, async ({ request }) => {
    const { batch_id, question } = await request.json() as { batch_id: number; question: string }
    if (!batches.some(batch => batch.id === batch_id)) return error(404, 'NOT_FOUND', '数据批次不存在')
    const reply: AskResponse = {
      batch_id, status: 'clarify', message: '演示数据支持项目计数、供应商排名、采购单位和品目统计。',
      interpretation: null, context: null, answer: null, option_slot: null, options: [],
      suggestions: ['当前批次有多少个项目？', '中标金额前5的供应商有哪些？'], planner: 'mock', model_name: null, elapsed_ms: 0,
    }
    const grouped = (title: string, labels: (string | null)[]): AskTable => {
      const counts = new Map<string, number>()
      for (const label of labels) if (label) counts.set(label, (counts.get(label) ?? 0) + 1)
      const rows = Array.from(counts, ([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count)
      return { title, columns: [{ key: 'name', label: title, kind: 'text' }, { key: 'count', label: '数量', kind: 'count' }],
        rows, total: rows.length, chart: { label_key: 'name', value_key: 'count' } }
    }
    const tables: AskTable[] = []
    let message: string | null = null
    if (/按月|每月/.test(question)) message = '演示样本缺少可用的公告发布日期。'
    else if (/供应商/.test(question)) {
      const rows = supplierMetrics.map(supplier => ({ name: supplier.organization_name, amount: supplier.amount_fen }))
      tables.push({ title: '供应商排名', columns: [{ key: 'name', label: '供应商', kind: 'text' },
        { key: 'amount', label: '金额（元）', kind: 'money' }], rows, total: rows.length,
      chart: { label_key: 'name', value_key: 'amount' } })
      message = `演示批次有 ${rows.length} 家供应商。`
    } else if (/按采购单位/.test(question)) {
      tables.push(grouped('采购单位', projects.map(project => project.purchaser_name)))
      message = '已按采购单位统计演示项目数。'
    } else if (/品目/.test(question)) {
      tables.push(grouped('品目', items.map(item => item.category)))
      message = '已按品目统计演示标的数。'
    } else if (/项目/.test(question)) message = `演示批次有 ${projects.length} 个项目。`
    if (message) return HttpResponse.json({ ...reply, status: 'answered', message, suggestions: [],
      interpretation: '演示数据', answer: { summary: message, metric_definition: '按开发样例记录统计。', tables, sources: [] } })
    return HttpResponse.json(reply)
  }),
  http.get(`${base}/analytics/purchasers/:id/top-suppliers`, ({ request }) => HttpResponse.json(analytics(batchId(new URL(request.url)), '按实际中标包去重计次并汇总金额；中标供应商与产品供应商分榜。', { award_suppliers: supplierMetrics, product_suppliers: supplierMetrics.slice().reverse() }))),
  http.get(`${base}/analytics/purchasers/:id/frequent-bidders`, ({ request }) => HttpResponse.json(analytics(batchId(new URL(request.url)), '同一采购包出现计一次；组合为无序二元主体组合。', { bidders: supplierMetrics.map((x) => ({ organization_id: x.organization_id, organization_name: x.organization_name, package_count: x.cooperation_count })), pairs: [{ organization_ids: [201, 202], organization_names: [organizations[2]!.name, organizations[3]!.name], common_package_count: 7 }] }))),
  http.get(`${base}/analytics/suppliers/:id/co-bidders`, ({ request, params }) => { const data = Number(params.id) === 299 ? { top_co_bidders: [], all_participants: [] } : { top_co_bidders: coBidders, all_participants: coBidders }; return HttpResponse.json(analytics(batchId(new URL(request.url)), '同包共同参与计一次，金额为共同出现包的成交金额。', data)) }),
  http.post(`${base}/analytics/common-purchasers`, async ({ request }) => { const body = await request.json() as { batch_id: number; supplier_ids: number[] }; if (new Set(body.supplier_ids).size < 2) return error(422, 'INVALID_SUPPLIER_SET', '至少需要两个不同的供应商'); return HttpResponse.json(analytics(body.batch_id, '仅保留与全部输入中标供应商都有实际合作的采购单位。', commonPurchasers)) }),
  http.post(`${base}/analytics/joint-bids`, async ({ request }) => {
    const body = await request.json() as { batch_id: number; supplier_ids: number[]; page?: number; size?: number }
    if (new Set(body.supplier_ids).size < 2) return error(422, 'INVALID_SUPPLIER_SET', '至少需要两个不同的供应商')
    const data = {
      total: 1,
      page: body.page || 1,
      size: body.size || 20,
      joint_package_count: 1,
      award_amount_fen: 528800000,
      items: [{
        package_id: 10, package_key: '包1', project_id: 1, project_name: projects[0]!.name,
        purchaser_id: 101, purchaser_name: organizations[0]!.name, award_amount_fen: 528800000,
        supplier_results: body.supplier_ids.map((id, i) => ({
          supplier_id: id,
          supplier_name: organizations.find((x) => x.id === id)?.name || `主体${id}`,
          result: i === 0 ? '中标' : '未中标',
        })),
      }],
    }
    return HttpResponse.json(analytics(body.batch_id, '同一采购包必须包含全部输入主体，金额由后端按包汇总。', data))
  }),
]
