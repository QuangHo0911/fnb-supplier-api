import type {
  AccentMode,
  AlternativesResponse,
  CategoryOut,
  CityFilter,
  DraftMenuRow,
  LookupOffersResponse,
  LookupSummaryResponse,
  MenuMatchResponse,
  MenuVatBasis,
  OfferOut,
  OfferPriceHistoryOut,
  PriceBasisTarget,
  ScopeMode,
  SortMode,
  SupplierOut,
  VatBasis,
} from './types';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(url, init);
  } catch (err) {
    if ((err as Error)?.name === 'AbortError') throw err;
    throw new ApiError(0, 'Không thể kết nối máy chủ API. Kiểm tra dịch vụ backend đang chạy.');
  }
  if (!resp.ok) {
    let detail = `Máy chủ trả lỗi HTTP ${resp.status}.`;
    try {
      const body = await resp.json();
      if (typeof body?.detail === 'string') {
        detail = body.detail;
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

export function fetchLookupSummary(signal?: AbortSignal): Promise<LookupSummaryResponse> {
  return fetchJson<LookupSummaryResponse>('/v1/lookup/summary', { signal });
}

export interface SearchOffersParams {
  q?: string;
  city_code: CityFilter;
  scope: ScopeMode;
  category_code?: string;
  category_group?: string;
  supplier_id?: string;
  brand_slug?: string;
  vat_basis?: VatBasis | '';
  has_price?: boolean | null;
  approved_only?: boolean;
  accent_mode?: AccentMode;
  sort: SortMode;
  price_basis_target: PriceBasisTarget;
  limit?: number;
  offset?: number;
}

export function fetchLookupOffers(params: SearchOffersParams, signal?: AbortSignal): Promise<LookupOffersResponse> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set('q', params.q.trim());
  qs.set('city_code', params.city_code);
  qs.set('scope', params.scope);
  if (params.category_code) qs.set('category_code', params.category_code);
  if (params.category_group) qs.set('category_group', params.category_group);
  if (params.supplier_id) qs.set('supplier_id', params.supplier_id);
  if (params.brand_slug) qs.set('brand_slug', params.brand_slug);
  if (params.vat_basis) qs.set('vat_basis', params.vat_basis);
  if (params.has_price !== null && params.has_price !== undefined) qs.set('has_price', String(params.has_price));
  if (params.approved_only) qs.set('approved_only', 'true');
  if (params.accent_mode) qs.set('accent_mode', params.accent_mode);
  qs.set('sort', params.sort);
  qs.set('price_basis_target', params.price_basis_target);
  qs.set('limit', String(params.limit ?? 30));
  qs.set('offset', String(params.offset ?? 0));
  return fetchJson<LookupOffersResponse>(`/v1/lookup/offers?${qs.toString()}`, { signal });
}

export function fetchOfferDetail(offerId: string, signal?: AbortSignal): Promise<OfferOut> {
  return fetchJson<OfferOut>(`/v1/offers/${encodeURIComponent(offerId)}`, { signal });
}

export function fetchOfferHistory(offerId: string, signal?: AbortSignal): Promise<OfferPriceHistoryOut[]> {
  return fetchJson<OfferPriceHistoryOut[]>(`/v1/offers/${encodeURIComponent(offerId)}/history`, { signal });
}

export function fetchOfferAlternatives(
  offerId: string,
  cityCode: CityFilter,
  signal?: AbortSignal,
): Promise<AlternativesResponse> {
  const qs = new URLSearchParams({ city_code: cityCode, limit: '20' });
  return fetchJson<AlternativesResponse>(
    `/v1/lookup/offers/${encodeURIComponent(offerId)}/alternatives?${qs.toString()}`,
    { signal },
  );
}

export function fetchSuppliers(
  params: { city_code?: string; supplier_role?: string; q?: string },
  signal?: AbortSignal,
): Promise<SupplierOut[]> {
  const qs = new URLSearchParams({ limit: '200' });
  if (params.city_code && params.city_code !== 'ALL') qs.set('city_code', params.city_code);
  if (params.supplier_role) qs.set('supplier_role', params.supplier_role);
  if (params.q?.trim()) qs.set('q', params.q.trim());
  return fetchJson<SupplierOut[]>(`/v1/suppliers?${qs.toString()}`, { signal });
}

export function fetchCategories(signal?: AbortSignal): Promise<CategoryOut[]> {
  return fetchJson<CategoryOut[]>('/v1/categories', { signal });
}

export function postMenuMatch(
  payload: {
    city_code: CityFilter;
    menu_vat_basis: MenuVatBasis;
    approved_only: boolean;
    include_alcohol: boolean;
    items: Array<{
      row_id: string;
      item_name: string;
      current_cogs: string;
      current_qty: string;
      current_unit: string | null;
      current_supplier: string | null;
      category_code: string | null;
    }>;
  },
  signal?: AbortSignal,
): Promise<MenuMatchResponse> {
  return fetchJson<MenuMatchResponse>('/v1/lookup/menu-match', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
}

export function buildMenuPayloadItems(rows: DraftMenuRow[]) {
  return rows.map((r) => ({
    row_id: r.row_id,
    item_name: r.item_name.trim(),
    current_cogs: r.current_cogs.trim(),
    current_qty: r.current_qty.trim() || '1',
    current_unit: r.current_unit.trim() || null,
    current_supplier: r.current_supplier.trim() || null,
    category_code: r.category_code.trim() || null,
  }));
}
