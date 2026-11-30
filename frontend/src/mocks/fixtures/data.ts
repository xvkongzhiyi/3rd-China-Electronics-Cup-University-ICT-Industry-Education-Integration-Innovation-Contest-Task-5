import type { Batch, CoBidderMetric, CommonPurchaser, Evidence, ItemDetail, LineItemSummary, ProjectSummary, QualityStats } from '@/types/api'

export const batches: Batch[] = [
  { id: 1, name: '官方基准批次', batch_type: 'baseline', status: 'completed', is_active: true, is_hidden: false },
  { id: 2, name: '评审上传批次', batch_type: 'evaluation', status: 'completed', is_active: false, is_hidden: false },
]

export const quality: QualityStats = {
  batch_id: 1, notices: 1038, attachments: 2737, parsed: 1019, failed: 6, review_required: 13,
  line_items: 4862, purchasers: 328, suppliers: 1296, bidders: 2441, ocr_pages: 842,
  model_calls: 1760, cache_hits: 144,
  missing_fields: [{ name: '品牌', count: 1634 }, { name: '规格型号', count: 1420 }, { name: '单价', count: 1311 }],
  file_formats: [{ name: 'PDF', count: 4514 }, { name: 'DOCX', count: 8080 }, { name: '图片', count: 213 }, { name: '其他', count: 849 }],
}

export const projects: ProjectSummary[] = Array.from({ length: 26 }, (_, i) => ({
  id: i + 1, source_uuid: `t2026${String(i + 1).padStart(4, '0')}_${26139731 + i}`,
  name: i === 0 ? '智慧计算中心设备采购项目（多采购包）' : `行业数字化采购项目 ${i + 1}`,
  purchaser_id: 100 + (i % 3), purchaser_name: ['海州市政务服务中心', '江北大学', '临港医院'][i % 3]!, notice_type: 'award',
}))

export const items: LineItemSummary[] = Array.from({ length: 46 }, (_, i) => ({
  id: i + 1, project_id: (i % 12) + 1, project_name: projects[i % 12]!.name, package_id: (i % 8) + 10,
  package_key: `包${(i % 4) + 1}`, product_service_name: i === 1 ? '超长名称的行业数据智能分析与安全治理综合服务平台实施及持续运维服务' : `计算设备与服务 ${i + 1}`,
  category: i % 5 === 0 ? null : ['服务器', '软件服务', '网络设备'][i % 3]!, brand: i % 4 === 0 ? null : ['长江', '昆仑', '华光'][i % 3]!,
  model: i % 6 === 0 ? null : `X-${1000 + i}`, unit_price_fen: i === 0 ? 0 : (i % 7 === 0 ? null : 12345600 + i * 10000),
  quantity: i === 0 ? '12.75㎡' : (i % 3 === 0 ? '1批' : `${i + 1}套`), total_price_fen: i % 7 === 0 ? null : 24691200 + i * 30000,
  record_type: 'actual_award',
}))

export const itemDetails: Record<number, ItemDetail> = Object.fromEntries(items.map((item) => [item.id, {
  batch_id: 1, id: item.id, project: { id: item.project_id, source_uuid: projects[(item.project_id - 1) % projects.length]!.source_uuid, name: item.project_name },
  package: { id: item.package_id, key: item.package_key, name: `${item.package_key}：计算资源` },
  fields: { product_service_name: item.product_service_name, category: item.category, brand: item.brand, model: item.model, unit_price_fen: item.unit_price_fen, quantity_value: item.quantity?.replace(/[^\d.]/g, '') || null, quantity_unit: item.quantity?.replace(/[\d.]/g, '') || null, quantity_raw: item.quantity, total_price_fen: item.total_price_fen, amount_raw: item.total_price_fen == null ? null : `${item.total_price_fen / 100}元` },
  record_type: item.record_type, evidence_id: item.id + 500,
}]))

export const organizations = [
  { id: 101, name: '海州市政务服务中心', type: 'purchaser' }, { id: 102, name: '江北大学', type: 'purchaser' },
  { id: 201, name: '长江科技有限公司', type: 'supplier' }, { id: 202, name: '昆仑数智股份有限公司', type: 'supplier' },
  { id: 203, name: '华光信息技术（集团）有限公司联合体', type: 'supplier' }, { id: 204, name: '启明星系统集成有限公司', type: 'supplier' },
  { id: 299, name: '空结果测试供应商', type: 'supplier' },
]

export const evidence: Evidence = { id: 501, document_id: 88, page_no: 3, dom_path: 'table.results > tr:nth-child(4)', table_no: 2, row_no: 4, text: '计算设备与服务；品牌：长江；数量：12.75㎡；单价：0.00元。', bbox_json: { x: 82, y: 210, w: 640, h: 36 } }

export const supplierMetrics = [
  { organization_id: 201, organization_name: organizations[2]!.name, cooperation_count: 16, amount_fen: 528800000 },
  { organization_id: 202, organization_name: organizations[3]!.name, cooperation_count: 12, amount_fen: 412350000 },
  { organization_id: 203, organization_name: organizations[4]!.name, cooperation_count: 9, amount_fen: 288100000 },
]
export const coBidders: CoBidderMetric[] = supplierMetrics.map((s, i) => ({ organization_id: s.organization_id, organization_name: s.organization_name, common_package_count: 8 - i, related_award_amount_fen: s.amount_fen }))
export const commonPurchasers: CommonPurchaser[] = [{ purchaser_id: 101, purchaser_name: organizations[0]!.name, per_supplier: supplierMetrics.slice(0, 2).map((s) => ({ supplier_id: s.organization_id, supplier_name: s.organization_name, cooperation_count: s.cooperation_count, amount_fen: s.amount_fen })), selected_supplier_amount_fen: 941150000 }]
