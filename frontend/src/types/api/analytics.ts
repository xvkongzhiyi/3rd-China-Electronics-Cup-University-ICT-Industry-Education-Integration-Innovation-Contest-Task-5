export interface SupplierMetric { organization_id: number; organization_name: string; cooperation_count: number; amount_fen: number }
export interface TopSuppliersData { award_suppliers: SupplierMetric[]; product_suppliers: SupplierMetric[] }

export interface BidderMetric { organization_id: number; organization_name: string; package_count: number }
export interface BidderPairMetric { organization_ids: number[]; organization_names: string[]; common_package_count: number }
export interface FrequentBiddersData { bidders: BidderMetric[]; pairs: BidderPairMetric[] }

export interface CoBidderMetric { organization_id: number; organization_name: string; common_package_count: number; related_award_amount_fen: number }
export interface CoBiddersData { top_co_bidders: CoBidderMetric[]; all_participants: CoBidderMetric[] }

export interface SupplierBreakdown { supplier_id: number; supplier_name: string; cooperation_count: number; amount_fen: number }
export interface CommonPurchaser { purchaser_id: number; purchaser_name: string; per_supplier: SupplierBreakdown[]; selected_supplier_amount_fen: number }

export interface SupplierBidResult { supplier_id: number; supplier_name: string; result: string }
export interface JointBidItem {
  package_id: number
  package_key: string
  project_id: number
  project_name: string
  purchaser_id: number
  purchaser_name: string
  award_amount_fen: number
  supplier_results: SupplierBidResult[]
}
export interface JointBidsData { total: number; page: number; size: number; joint_package_count: number; award_amount_fen: number; items: JointBidItem[] }
export interface MultiSupplierRequest { batch_id: number; supplier_ids: number[]; page?: number; size?: number }
