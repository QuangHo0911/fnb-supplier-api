export type CityCode = 'HCM' | 'HAN' | 'DAD';
export type CityFilter = CityCode | 'ALL';
export type ScopeMode = 'all' | 'kitchen' | 'alcohol';
export type VatBasis = 'excluded_vat' | 'included_vat' | 'unknown' | 'no_price';
export type MenuVatBasis = 'excluded_vat' | 'included_vat' | 'unknown';
export type SortMode = 'by_basis_grouped' | 'price_asc' | 'base_price_asc' | 'updated_desc';
export type PriceBasisTarget = 'excluded_vat' | 'included_vat' | 'raw';
export type AccentMode = 'auto' | 'exact' | 'folded';

export interface CategoryOut {
  category_code: string;
  category_group: string;
  display_name_vi: string;
  brand_policy: 'REQUIRED' | 'OPTIONAL' | 'CONDITIONAL';
  review_status: 'approved' | 'pending_review';
  notes: string | null;
}

export interface CategoryCount extends CategoryOut {
  offer_count: number;
  by_city: Record<CityCode, number>;
}

export interface SupplierOut {
  supplier_id: string;
  name: string;
  supplier_role: 'distributor' | 'manufacturer' | 'wholesaler' | 'retailer' | 'producer' | null;
  city_code: CityCode;
  address: string | null;
  phone: string | null;
  secondary_phones: string[];
  website_url: string | null;
  source_platform: string | null;
  source_supplier_id: string | null;
  external_refs: Record<string, string>;
  created_at: string;
  updated_at: string;
}

export interface OfferSourceOut {
  platform: string;
  source_type: string;
  source_sku: string | null;
  raw_category: string | null;
  url: string | null;
  api_endpoint: string | null;
  price_includes_vat: boolean | null;
  raw_price: string | null;
  fetched_at: string;
  http_status: number | null;
}

export interface OfferOut {
  offer_id: string;
  supplier_id: string;
  distributor_id: string | null;
  category_code: string | null;
  category_mapping_id: string | null;
  category_review_status: 'approved' | 'pending_review';
  raw_category_path: string | null;
  product_name: string;
  is_packaged: boolean | null;
  brand_status: 'branded' | 'house_brand' | 'unbranded';
  brand: string | null;
  brand_slug: string | null;
  unit: string;
  net_content_value: number | null;
  net_content_unit: string | null;
  currency: string;
  unit_price: string | null;
  vat_status: 'taxable' | 'exempt' | 'no_declaration' | null;
  vat_rate: number | null;
  total_price: string | null;
  price_vat_basis: VatBasis;
  price_per_base_unit: string | null;
  base_unit: string | null;
  price_updated_at: string | null;
  origin_country: string | null;
  origin_region: string | null;
  source: OfferSourceOut;
  created_at: string;
  updated_at: string;
}

export interface OfferPriceHistoryOut {
  id: string;
  offer_id: string;
  unit: string | null;
  net_content_value: number | null;
  net_content_unit: string | null;
  unit_price: string | null;
  vat_status: string | null;
  vat_rate: number | null;
  total_price: string | null;
  price_vat_basis: VatBasis;
  price_per_base_unit: string | null;
  base_unit: string | null;
  source_url: string | null;
  source_raw_price: string | null;
  source_price_includes_vat: boolean | null;
  fetched_at: string;
  recorded_at: string;
}

export interface DerivedBasePrice {
  value: string;
  base_unit: string;
  vat_basis: VatBasis;
  source_field: string;
  is_derived: boolean;
  vat_rate: number | null;
  derived_from_excluded_vat?: boolean;
}

export interface LookupItem {
  offer: OfferOut;
  supplier: SupplierOut | null;
  distributor: SupplierOut | null;
  category_display_name_vi: string | null;
  category_group: string | null;
  derived_price_per_base: DerivedBasePrice | null;
  sort_price: string | null;
  sort_price_field: string | null;
  match_tier: number | null;
  image_url?: string | null;
}

export interface DisambiguationChip {
  label: string;
  query: string;
  count: number;
}

export interface GroupedLane {
  basis: VatBasis;
  total: number;
  items: LookupItem[];
}

export interface LookupOffersResponse {
  items: LookupItem[];
  grouped_lanes: Record<VatBasis, GroupedLane> | null;
  total: number;
  total_all_bases: number;
  excluded_no_comparable_price: number;
  hidden_alcohol_count: number;
  mixed_vat_warning: boolean;
  sort: SortMode;
  price_basis_target: PriceBasisTarget;
  city_code: CityFilter;
  scope: ScopeMode;
  query_meta: {
    query: string;
    accent_used: 'exact' | 'folded';
    query_has_diacritic: boolean;
    folded_fallback_count: number;
    disambiguation_chips: DisambiguationChip[];
    alcohol_ratio: number;
  };
  limit: number;
  offset: number;
}

export interface CitySummary {
  city_code: CityCode;
  suppliers: number;
  offers: number;
  alcohol_offers: number;
  vat_basis_counts: Record<VatBasis, number>;
}

export interface LookupSummaryResponse {
  total_offers: number;
  distinct_sku_urls: number;
  approved_offers: number;
  pending_review_offers: number;
  total_suppliers: number;
  unique_supplier_domains: number;
  total_categories: number;
  total_source_platforms: number;
  alcohol_offers_count: number;
  kitchen_offers_count: number;
  vat_basis_counts: Record<VatBasis, number>;
  by_city: Record<CityCode, CitySummary>;
  category_counts: CategoryCount[];
  latest_fetched_at: string | null;
  images_matched?: number;
}

export interface AlternativeComparison {
  note_vi: string;
  same_vat_basis: boolean;
  vat_compatible: boolean;
  compared_basis: string | null;
  delta_per_base: string | null;
  delta_pct: string | null;
  base_unit: string | null;
}

export interface AlternativeItem extends LookupItem {
  comparison: AlternativeComparison;
}

export interface AlternativesResponse {
  offer_id: string;
  city_code: CityFilter;
  target_vat_basis: VatBasis;
  target_base_unit: string | null;
  strong_matches: AlternativeItem[];
  same_category_candidates: AlternativeItem[];
  strong_total: number;
  same_category_total: number;
}

export type MatchStatus =
  | 'cheaper_found'
  | 'comparable_only'
  | 'higher_only'
  | 'ambiguous_vat'
  | 'unit_mismatch'
  | 'no_match';

export interface MenuMatchEval {
  status: MatchStatus;
  vat_compatible: boolean;
  compared_basis: string | null;
  unit_compat_kind: 'exact_base' | 'same_container_unknown_size' | 'mismatch';
  variant_confidence: 'high' | 'low';
  base_unit: string | null;
  current_unit_price_per_base: string | null;
  offer_unit_price_per_base: string | null;
  saving_amount: string | null;
  saving_pct: string | null;
  reason_vi: string | null;
}

export interface MenuCandidateItem extends LookupItem {
  match_eval: MenuMatchEval;
}

export interface MenuMatchRowResult {
  row_id: string;
  item_name: string;
  current_cogs: string | null;
  current_qty: string | null;
  current_unit: string | null;
  current_unit_norm: string | null;
  current_supplier: string | null;
  match_status: MatchStatus;
  reason_vi: string | null;
  verified_saving_amount: string | null;
  verified_saving_pct: string | null;
  candidate_count_total: number;
  best_candidate: MenuCandidateItem | null;
  candidates: MenuCandidateItem[];
}

export interface MenuMatchResponse {
  city_code: CityFilter;
  menu_vat_basis: MenuVatBasis;
  approved_only: boolean;
  include_alcohol: boolean;
  summary: {
    total_rows: number;
    cheaper_found: number;
    comparable_only: number;
    higher_only: number;
    ambiguous_vat: number;
    unit_mismatch: number;
    no_match: number;
    verified_total_saving: string;
    verified_total_current_cogs: string;
    unverified_count: number;
  };
  results: MenuMatchRowResult[];
}

export interface DraftMenuRow {
  row_id: string;
  item_name: string;
  current_cogs: string;
  current_qty: string;
  current_unit: string;
  current_supplier: string;
  category_code: string;
}
