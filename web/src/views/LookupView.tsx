import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Info,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { fetchLookupOffers } from '../lib/api';
import { CITY_LABEL, formatIntVi, getVatBasisLabelVi } from '../lib/format';
import type {
  AccentMode,
  CategoryOut,
  CityFilter,
  LookupItem,
  LookupOffersResponse,
  LookupSummaryResponse,
  PriceBasisTarget,
  ScopeMode,
  SortMode,
  SupplierOut,
  VatBasis,
} from '../lib/types';
import { OfferCard } from '../components/OfferCard';
import { OfferTable } from '../components/OfferTable';
import { EmptyState, ErrorState, LoadingCards } from '../components/StateViews';
import { VatBadge } from '../components/VatBadge';

interface Props {
  cityCode: CityFilter;
  summary: LookupSummaryResponse | null;
  categories: CategoryOut[];
  suppliers: SupplierOut[];
  initialCategoryCode?: string;
  initialSupplierId?: string;
  initialQuery?: string;
  onClearPreset: () => void;
  selectedOfferId: string | null;
  onSelectOffer: (item: LookupItem) => void;
  onCopy: (text: string, label: string) => void;
}

const LANE_COPY: Record<VatBasis, { title: string; subtitle: string }> = {
  excluded_vat: {
    title: 'Giá chưa gồm VAT',
    subtitle: 'Xếp tăng dần theo đơn giá chưa thuế chính xác',
  },
  included_vat: {
    title: 'Giá đã gồm VAT',
    subtitle: 'Xếp tăng dần theo tổng giá đã gồm thuế (không tự chia %)',
  },
  unknown: {
    title: 'Giá chưa rõ VAT',
    subtitle: 'Nguồn không công bố đã/chưa gồm VAT — chỉ tham khảo, không trộn nhóm trên',
  },
  no_price: {
    title: 'Chưa công bố giá',
    subtitle: 'Gọi trực tiếp NCC để lấy báo giá hiện hành',
  },
};

const QUICK_SEARCH_CATEGORIES = [
  { label: 'Sữa & kem', code: 'milk_cream' },
  { label: 'Bơ & phô mai', code: 'butter_cheese' },
  { label: 'Siro & puree', code: 'syrup_puree' },
  { label: 'Cà phê & trà', code: 'coffee_tea' },
  { label: 'Dầu ăn', code: 'cooking_oil' },
  { label: 'Bao bì bếp', code: 'kitchen_consumable' },
  { label: 'Thịt đông lạnh', code: 'frozen_meat_bulk' },
  { label: 'Rau củ tươi', code: 'fresh_vegetable' },
];

export function LookupView({
  cityCode,
  summary,
  categories,
  suppliers,
  initialCategoryCode = '',
  initialSupplierId = '',
  initialQuery = '',
  onClearPreset,
  selectedOfferId,
  onSelectOffer,
  onCopy,
}: Props) {
  const [queryInput, setQueryInput] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [scope, setScope] = useState<ScopeMode>('all');
  const [categoryCode, setCategoryCode] = useState(initialCategoryCode);
  const [supplierId, setSupplierId] = useState(initialSupplierId);
  const [vatBasis, setVatBasis] = useState<VatBasis | ''>('');
  const [hasPriceOnly, setHasPriceOnly] = useState(true);
  const [approvedOnly, setApprovedOnly] = useState(false);
  const [accentMode, setAccentMode] = useState<AccentMode>('auto');
  const [sort, setSort] = useState<SortMode>('by_basis_grouped');
  const [priceBasisTarget, setPriceBasisTarget] = useState<PriceBasisTarget>('included_vat');
  const [showFilters, setShowFilters] = useState(false);
  const [offset, setOffset] = useState(0);

  const [data, setData] = useState<LookupOffersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const limit = 30;

  // Apply navigation presets from Suppliers/Categories tab
  useEffect(() => {
    if (initialCategoryCode || initialSupplierId || initialQuery) {
      setCategoryCode(initialCategoryCode);
      setSupplierId(initialSupplierId);
      setQueryInput(initialQuery);
      setQuery(initialQuery);
      setAccentMode('auto');
      setOffset(0);
      if (initialSupplierId) {
        setHasPriceOnly(false); // Show full supplier catalog including Liên hệ
      }
      onClearPreset();
    }
  }, [initialCategoryCode, initialSupplierId, initialQuery, onClearPreset]);

  // Debounce typing
  useEffect(() => {
    const id = window.setTimeout(() => {
      setQuery(queryInput);
      setOffset(0);
      setAccentMode('auto');
    }, 220);
    return () => window.clearTimeout(id);
  }, [queryInput]);

  // Reset offset when filters change
  useEffect(() => {
    setOffset(0);
  }, [cityCode, scope, categoryCode, supplierId, vatBasis, hasPriceOnly, approvedOnly, sort, priceBasisTarget]);

  const loadData = useCallback(
    (signal: AbortSignal) => {
      setLoading(true);
      setError(null);
      fetchLookupOffers(
        {
          q: query,
          city_code: cityCode,
          scope,
          category_code: categoryCode || undefined,
          supplier_id: supplierId || undefined,
          vat_basis: vatBasis,
          has_price: hasPriceOnly ? true : null,
          approved_only: approvedOnly,
          accent_mode: accentMode,
          sort,
          price_basis_target: priceBasisTarget,
          limit,
          offset,
        },
        signal,
      )
        .then((res) => setData(res))
        .catch((err) => {
          if ((err as Error).name !== 'AbortError') setError((err as Error).message);
        })
        .finally(() => {
          if (!signal.aborted) setLoading(false);
        });
    },
    [
      query,
      cityCode,
      scope,
      categoryCode,
      supplierId,
      vatBasis,
      hasPriceOnly,
      approvedOnly,
      accentMode,
      sort,
      priceBasisTarget,
      offset,
    ],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData, reloadTick]);

  const activeSupplier = suppliers.find((s) => s.supplier_id === supplierId) || null;
  const activeCategory = categories.find((c) => c.category_code === categoryCode) || null;

  const resetAllFilters = () => {
    setQueryInput('');
    setQuery('');
    setScope('all');
    setCategoryCode('');
    setSupplierId('');
    setVatBasis('');
    setHasPriceOnly(true);
    setApprovedOnly(false);
    setAccentMode('auto');
    setSort('by_basis_grouped');
    setOffset(0);
  };

  const activeFilterCount =
    (categoryCode ? 1 : 0) +
    (supplierId ? 1 : 0) +
    (vatBasis ? 1 : 0) +
    (approvedOnly ? 1 : 0) +
    (!hasPriceOnly ? 1 : 0);

  const citySummary = cityCode !== 'ALL' && summary ? summary.by_city[cityCode] : null;
  const isDadExclSparse =
    cityCode === 'DAD' &&
    citySummary &&
    (vatBasis === 'excluded_vat' || (sort !== 'by_basis_grouped' && sort !== 'updated_desc' && priceBasisTarget === 'excluded_vat'));

  return (
    <div className="page-stack">
      <div className="search-toolbar">
        <form
          className="search-row"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(queryInput);
            setOffset(0);
          }}
        >
          <div className="search-input-wrap">
            <Search size={17} className="search-input-icon" aria-hidden="true" />
            <label htmlFor="offer-search-input" className="sr-only">
              Tìm sản phẩm, thương hiệu hoặc nguyên liệu
            </label>
            <input
              id="offer-search-input"
              type="search"
              className="input-control search-input"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Tìm SP, hãng..."
            />
            {queryInput && (
              <button
                type="button"
                className="search-clear-btn"
                aria-label="Xóa từ khóa tìm kiếm"
                onClick={() => {
                  setQueryInput('');
                  setQuery('');
                  setOffset(0);
                }}
              >
                <X size={16} aria-hidden="true" />
              </button>
            )}
          </div>
          <button
            type="button"
            className={`btn${showFilters || activeFilterCount > 0 ? ' btn-primary' : ''}`}
            onClick={() => setShowFilters((v) => !v)}
            aria-expanded={showFilters}
          >
            <SlidersHorizontal size={16} aria-hidden="true" />
            <span>Lọc{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}</span>
          </button>
        </form>

        {/* Scope & Sort Pill Strip */}
        <div className="chip-strip" role="group" aria-label="Phạm vi danh mục">
          <button
            type="button"
            className={`chip-btn${scope === 'all' ? ' active' : ''}`}
            aria-pressed={scope === 'all'}
            onClick={() => setScope('all')}
          >
            Tất cả
            {summary && (
              <span className="chip-count">
                ({formatIntVi(citySummary ? citySummary.offers : summary.total_offers)})
              </span>
            )}
          </button>
          <button
            type="button"
            className={`chip-btn${scope === 'kitchen' ? ' active' : ''}`}
            aria-pressed={scope === 'kitchen'}
            onClick={() => setScope('kitchen')}
          >
            Bếp &amp; Bar
            {summary && (
              <span className="chip-count">
                ({formatIntVi(citySummary ? citySummary.offers - citySummary.alcohol_offers : summary.kitchen_offers_count)})
              </span>
            )}
          </button>
          <button
            type="button"
            className={`chip-btn${scope === 'alcohol' ? ' active' : ''}`}
            aria-pressed={scope === 'alcohol'}
            onClick={() => setScope('alcohol')}
          >
            Rượu &amp; cồn
            {summary && (
              <span className="chip-count">
                ({formatIntVi(citySummary ? citySummary.alcohol_offers : summary.alcohol_offers_count)})
              </span>
            )}
          </button>
        </div>

        {/* Sort selector */}
        <div className="toggle-row" style={{ justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            <label htmlFor="sort-mode-select" style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--ink-secondary)' }}>
              Xếp giá:
            </label>
            <select
              id="sort-mode-select"
              className="select-control"
              style={{ width: 'auto', minHeight: 36, fontSize: 13 }}
              value={sort}
              onChange={(e) => setSort(e.target.value as SortMode)}
            >
              <option value="by_basis_grouped">Tách riêng theo cơ sở VAT (an toàn nhất)</option>
              <option value="price_asc">Giá SP tăng dần (chọn 1 cơ sở VAT)</option>
              <option value="base_price_asc">Giá / kg hoặc / lít tăng dần</option>
              <option value="updated_desc">Mới cập nhật nhất</option>
            </select>

            {(sort === 'price_asc' || sort === 'base_price_asc') && (
              <select
                aria-label="Cơ sở VAT dùng để xếp giá"
                className="select-control"
                style={{ width: 'auto', minHeight: 36, fontSize: 13 }}
                value={priceBasisTarget}
                onChange={(e) => setPriceBasisTarget(e.target.value as PriceBasisTarget)}
              >
                <option value="included_vat">Đã gồm VAT</option>
                <option value="excluded_vat">Chưa gồm VAT</option>
                <option value="raw">Giá gốc trộn VAT (cảnh báo)</option>
              </select>
            )}
          </div>

          <label className="check-label">
            <input
              type="checkbox"
              checked={hasPriceOnly}
              onChange={(e) => setHasPriceOnly(e.target.checked)}
            />
            <span>Chỉ SP có giá</span>
          </label>
        </div>

        {/* Collapsible Advanced Filters */}
        {showFilters && (
          <div className="filter-grid">
            <label className="field-label">
              Danh mục
              <select
                className="select-control"
                value={categoryCode}
                onChange={(e) => setCategoryCode(e.target.value)}
              >
                <option value="">Tất cả danh mục ({categories.length})</option>
                {categories.map((c) => (
                  <option key={c.category_code} value={c.category_code}>
                    {c.display_name_vi}
                  </option>
                ))}
              </select>
            </label>

            <label className="field-label">
              Nhà cung cấp
              <select
                className="select-control"
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
              >
                <option value="">Tất cả NCC ({suppliers.length})</option>
                {suppliers
                  .filter((s) => cityCode === 'ALL' || s.city_code === cityCode)
                  .map((s) => (
                    <option key={s.supplier_id} value={s.supplier_id}>
                      {s.name} ({s.city_code})
                    </option>
                  ))}
              </select>
            </label>

            <label className="field-label">
              Cơ sở thuế VAT
              <select
                className="select-control"
                value={vatBasis}
                onChange={(e) => setVatBasis(e.target.value as VatBasis | '')}
              >
                <option value="">Tất cả cơ sở VAT</option>
                <option value="excluded_vat">Chưa gồm VAT</option>
                <option value="included_vat">Đã gồm VAT</option>
                <option value="unknown">Chưa rõ VAT</option>
                <option value="no_price">Liên hệ (chưa có giá)</option>
              </select>
            </label>

            <div className="field-label" style={{ justifyContent: 'flex-end' }}>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={approvedOnly}
                  onChange={(e) => setApprovedOnly(e.target.checked)}
                />
                <span>Chỉ danh mục đã duyệt</span>
              </label>
              <button type="button" className="btn btn-subtle btn-sm" onClick={resetAllFilters}>
                Đặt lại bộ lọc
              </button>
            </div>
          </div>
        )}

        {/* Active Preset Chips */}
        {(activeCategory || activeSupplier || vatBasis || approvedOnly) && (
          <div className="active-filter-bar">
            <span className="helper-note">Đang lọc:</span>
            {activeCategory && (
              <button
                type="button"
                className="chip-btn active"
                onClick={() => setCategoryCode('')}
              >
                {activeCategory.display_name_vi} <X size={13} aria-hidden="true" />
              </button>
            )}
            {activeSupplier && (
              <button
                type="button"
                className="chip-btn active"
                onClick={() => setSupplierId('')}
              >
                {activeSupplier.name} <X size={13} aria-hidden="true" />
              </button>
            )}
            {vatBasis && (
              <button type="button" className="chip-btn active" onClick={() => setVatBasis('')}>
                VAT: {getVatBasisLabelVi(vatBasis)} <X size={13} aria-hidden="true" />
              </button>
            )}
            {approvedOnly && (
              <button
                type="button"
                className="chip-btn active"
                onClick={() => setApprovedOnly(false)}
              >
                Đã duyệt DM <X size={13} aria-hidden="true" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Quick Category Starters when browsing blank */}
      {!query && !categoryCode && !supplierId && (
        <div className="starter-grid">
          <span className="helper-note" style={{ fontWeight: 600 }}>Gợi ý nhanh:</span>
          {QUICK_SEARCH_CATEGORIES.map((qc) => (
            <button
              key={qc.code}
              type="button"
              className="chip-btn"
              onClick={() => {
                setCategoryCode(qc.code);
                setScope('kitchen');
              }}
            >
              {qc.label}
            </button>
          ))}
        </div>
      )}

      {/* Contextual Transparency Banners */}
      {cityCode === 'ALL' && (
        <div className="alert-banner alert-info">
          <Info size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            Đang xem <strong>cả 3 vùng (HCM, Hà Nội, Đà Nẵng)</strong>. Một số NCC đa chi nhánh có thể niêm yết cùng SKU ở nhiều thành phố — kiểm tra nhãn vùng trước khi đặt hàng.
          </span>
        </div>
      )}

      {isDadExclSparse && citySummary && (
        <div className="alert-banner alert-caution">
          <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            Tại Đà Nẵng hiện chỉ có <strong>{formatIntVi(citySummary.vat_basis_counts.excluded_vat)}</strong> chào giá ghi rõ chưa VAT (trong khi có{' '}
            <strong>{formatIntVi(citySummary.vat_basis_counts.included_vat)}</strong> giá đã VAT và{' '}
            <strong>{formatIntVi(citySummary.vat_basis_counts.unknown)}</strong> giá chưa rõ VAT). Đổi sang <strong>Tách riêng theo cơ sở VAT</strong> hoặc <strong>Đã gồm VAT</strong> để xem đủ nguồn hàng.
          </span>
        </div>
      )}

      {data?.mixed_vat_warning && (
        <div className="alert-banner alert-caution">
          <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            <strong>Cảnh báo trộn VAT:</strong> Đang xếp theo giá niêm yết gốc, trộn lẫn giá chưa VAT, đã VAT và chưa rõ VAT — chưa đủ cơ sở kết luận sản phẩm rẻ hơn thực sự.
          </span>
        </div>
      )}

      {data && data.hidden_alcohol_count > 0 && scope === 'kitchen' && (
        <div className="alert-banner alert-brand" style={{ alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <span>
            Đang ẩn <strong>{formatIntVi(data.hidden_alcohol_count)}</strong> sản phẩm thuộc danh mục Rượu &amp; đồ uống có cồn.
          </span>
          <button type="button" className="btn btn-sm" onClick={() => setScope('all')}>
            Hiện tất cả
          </button>
        </div>
      )}

      {data && scope === 'all' && data.query_meta.query && data.query_meta.alcohol_ratio > 0.4 && (
        <div className="alert-banner alert-info" style={{ alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <span>
            Kết quả cho &ldquo;{data.query_meta.query}&rdquo; có{' '}
            <strong>{Math.round(data.query_meta.alcohol_ratio * 100)}%</strong> là Rượu &amp; đồ uống có cồn.
          </span>
          <button type="button" className="btn btn-sm" onClick={() => setScope('kitchen')}>
            Chỉ Bếp &amp; Pha chế
          </button>
        </div>
      )}

      {/* Vietnamese ASCII Disambiguation Chips */}
      {data && data.query_meta.disambiguation_chips.length > 0 && (
        <div className="chip-strip">
          <span className="helper-note" style={{ fontWeight: 600 }}>Phân biệt dấu tiếng Việt:</span>
          {data.query_meta.disambiguation_chips.map((ch) => (
            <button
              key={ch.label}
              type="button"
              className="chip-btn"
              onClick={() => {
                setQueryInput(ch.query);
                setQuery(ch.query);
                setAccentMode('exact');
              }}
            >
              {ch.label} <span className="chip-count">({formatIntVi(ch.count)})</span>
            </button>
          ))}
        </div>
      )}

      {/* Folded fallback suggestion when exact diacritic returns 0 */}
      {data &&
        data.total_all_bases === 0 &&
        data.query_meta.accent_used === 'exact' &&
        data.query_meta.folded_fallback_count > 0 && (
          <div className="alert-banner alert-info" style={{ alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <span>
              Không thấy khớp chính xác dấu cho &ldquo;{data.query_meta.query}&rdquo;, nhưng có{' '}
              <strong>{formatIntVi(data.query_meta.folded_fallback_count)}</strong> kết quả khi tìm không dấu.
            </span>
            <button type="button" className="btn btn-sm" onClick={() => setAccentMode('folded')}>
              Mở rộng không dấu
            </button>
          </div>
        )}

      {/* Loading / Error / Empty / Results */}
      {loading ? (
        <LoadingCards count={6} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => setReloadTick((t) => t + 1)}
        />
      ) : data && data.total_all_bases === 0 ? (
        <EmptyState
          kind="search"
          title="Không tìm thấy sản phẩm phù hợp"
          description={
            query
              ? `Không có chào giá nào tại ${cityCode === 'ALL' ? '3 vùng' : CITY_LABEL[cityCode]} khớp "${query}" với bộ lọc hiện tại. Hãy thử bỏ dấu, rút ngắn từ khóa hoặc đổi khu vực.`
              : 'Không có chào giá nào khớp bộ lọc hiện tại. Hãy đặt lại bộ lọc để xem toàn bộ danh mục.'
          }
          actions={
            <>
              <button type="button" className="btn btn-primary" onClick={resetAllFilters}>
                Đặt lại bộ lọc
              </button>
              {scope !== 'all' && (
                <button type="button" className="btn" onClick={() => setScope('all')}>
                  Hiện cả Rượu
                </button>
              )}
              {hasPriceOnly && (
                <button type="button" className="btn" onClick={() => setHasPriceOnly(false)}>
                  Hiện cả SP Liên hệ
                </button>
              )}
            </>
          }
        />
      ) : data && sort === 'by_basis_grouped' && data.grouped_lanes && !categoryCode && !supplierId && !vatBasis ? (
        <div className="page-stack">
          <div className="result-meta-bar">
            <span>
              Quét toàn kho: <strong className="result-count-strong tabular">{formatIntVi(data.total_all_bases)}</strong> chào giá tại{' '}
              <strong>{cityCode === 'ALL' ? '3 vùng' : CITY_LABEL[cityCode]}</strong> (tách theo 3 nhóm VAT + Liên hệ)
            </span>
          </div>

          {(['excluded_vat', 'included_vat', 'unknown', 'no_price'] as VatBasis[]).map((laneKey) => {
            const lane = data.grouped_lanes![laneKey];
            if (!lane || lane.total === 0) return null;
            const meta = LANE_COPY[laneKey];
            return (
              <section key={laneKey} className="lane-section">
                <div className="lane-header">
                  <div>
                    <div className="lane-title">
                      <VatBadge basis={laneKey} vatRate={null} />
                      <span>{meta.title}</span>
                      <span className="helper-note tabular">({formatIntVi(lane.total)})</span>
                    </div>
                    <div className="lane-sub">{meta.subtitle}</div>
                  </div>
                  {lane.total > lane.items.length && laneKey !== 'no_price' && (
                    <button
                      type="button"
                      className="btn btn-subtle btn-sm"
                      onClick={() => {
                        setVatBasis(laneKey);
                        if (laneKey === 'excluded_vat' || laneKey === 'included_vat') {
                          setSort('price_asc');
                          setPriceBasisTarget(laneKey);
                        } else {
                          setSort('price_asc');
                          setPriceBasisTarget('raw');
                        }
                      }}
                    >
                      Xem đủ {formatIntVi(lane.total)} SP
                    </button>
                  )}
                </div>

                <div className="only-mobile-tablet">
                  <div className="cards-grid">
                    {lane.items.map((it) => (
                      <OfferCard
                        key={it.offer.offer_id}
                        item={it}
                        preferredBasis={laneKey === 'no_price' ? null : laneKey}
                        selected={selectedOfferId === it.offer.offer_id}
                        showCityBadge={cityCode === 'ALL'}
                        onSelect={onSelectOffer}
                        onCopy={onCopy}
                      />
                    ))}
                  </div>
                </div>
                <div className="only-desktop">
                  <OfferTable
                    items={lane.items}
                    preferredBasis={laneKey === 'no_price' ? null : laneKey}
                    selectedId={selectedOfferId}
                    showCityColumn={cityCode === 'ALL'}
                    onSelect={onSelectOffer}
                  />
                </div>
              </section>
            );
          })}
        </div>
      ) : data ? (
        <div className="page-stack">
          <div className="result-meta-bar">
            <span>
              Hiển thị <strong className="result-count-strong tabular">{formatIntVi(data.items.length)}</strong> /{' '}
              <strong className="result-count-strong tabular">{formatIntVi(data.total)}</strong> chào giá
              {data.excluded_no_comparable_price > 0 && (
                <span className="helper-note">
                  {' '}· (đã bỏ qua {formatIntVi(data.excluded_no_comparable_price)} SP thiếu giá/quy cách ở cơ sở VAT này)
                </span>
              )}
            </span>
            <span className="helper-note tabular">
              Trang {Math.floor(offset / limit) + 1} / {Math.max(1, Math.ceil(data.total / limit))}
            </span>
          </div>

          <div className="only-mobile-tablet">
            <div className="cards-grid">
              {data.items.map((it) => (
                <OfferCard
                  key={it.offer.offer_id}
                  item={it}
                  preferredBasis={
                    sort === 'price_asc' || sort === 'base_price_asc'
                      ? priceBasisTarget === 'raw'
                        ? null
                        : priceBasisTarget
                      : null
                  }
                  selected={selectedOfferId === it.offer.offer_id}
                  showCityBadge={cityCode === 'ALL'}
                  onSelect={onSelectOffer}
                  onCopy={onCopy}
                />
              ))}
            </div>
          </div>

          <div className="only-desktop">
            <OfferTable
              items={data.items}
              preferredBasis={
                sort === 'price_asc' || sort === 'base_price_asc'
                  ? priceBasisTarget === 'raw'
                    ? null
                    : priceBasisTarget
                  : null
              }
              selectedId={selectedOfferId}
              showCityColumn={cityCode === 'ALL'}
              onSelect={onSelectOffer}
            />
          </div>

          {data.total > limit && (
            <div className="pagination-bar">
              <button
                type="button"
                className="btn btn-sm"
                disabled={offset === 0}
                onClick={() => setOffset((o) => Math.max(0, o - limit))}
              >
                <ChevronLeft size={15} aria-hidden="true" />
                Trang trước
              </button>
              <span className="helper-note tabular">
                {formatIntVi(offset + 1)}–{formatIntVi(Math.min(offset + limit, data.total))} / {formatIntVi(data.total)}
              </span>
              <button
                type="button"
                className="btn btn-sm"
                disabled={offset + limit >= data.total}
                onClick={() => setOffset((o) => o + limit)}
              >
                Trang sau
                <ChevronRight size={15} aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
