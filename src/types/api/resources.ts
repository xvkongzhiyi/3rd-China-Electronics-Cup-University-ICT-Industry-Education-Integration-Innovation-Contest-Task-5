export interface LineItemSummary {
  id: number
  project_id: number
  project_name: string
  package_id: number
  package_key: string
  product_service_name: string
  category: string | null
  brand: string | null
  model: string | null
  unit_price_fen: number | null
  quantity: string | null
  total_price_fen: number | null
  record_type: string
}

export interface ItemDetail {
  batch_id: number
  id: number
  project: { id: number; source_uuid: string; name: string }
  package: { id: number; key: string; name: string | null }
  fields: {
    product_service_name: string
    category: string | null
    brand: string | null
    model: string | null
    unit_price_fen: number | null
    quantity_value: string | null
    quantity_unit: string | null
    quantity_raw: string | null
    total_price_fen: number | null
    amount_raw: string | null
  }
  record_type: string
  evidence_id: number | null
}

export interface ProjectSummary {
  id: number
  source_uuid: string
  name: string
  purchaser_id: number | null
  purchaser_name: string | null
  notice_type: string
}

export interface OrganizationSuggestion {
  id: number
  name: string
  type: string
}

export interface OrganizationSuggestionResponse {
  batch_id: number
  items: OrganizationSuggestion[]
}

export interface Evidence {
  id: number
  document_id: number
  page_no: number | null
  dom_path: string | null
  table_no: number | null
  row_no: number | null
  text: string
  bbox_json: string | Record<string, unknown> | null
  batch_id?: number
  source_uuid?: string | null
  filename?: string
  source_kind?: string
  image_url?: string | null
}

export interface ItemQuery { batch_id: number; q?: string; category?: string; brand?: string; package?: string; page?: number; size?: number }
export interface ProjectQuery { batch_id: number; q?: string; purchaser?: string; supplier?: string; page?: number; size?: number }
