import { useMemo, useState } from 'react';
import { ArrowRight, Search, X } from 'lucide-react';
import { ROLE_LABEL_VI, formatIntVi } from '../lib/format';
import type { CityFilter, LookupSummaryResponse, SupplierOut } from '../lib/types';
import { EmptyState, ErrorState, LoadingCards } from '../components/StateViews';
import { SupplierContactBlock } from '../components/SupplierContactBlock';

interface Props {
  cityCode: CityFilter;
  suppliers: SupplierOut[];
  summary: LookupSummaryResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onOpenSupplierOffers: (supplierId: string) => void;
  onOpenCategoryOffers: (categoryCode: string) => void;
  onCopy: (text: string, label: string) => void;
}

const GROUP_LABEL_VI: Record<string, string> = {
  beverage: 'Đồ uống & Pha chế',
  canned_preserved: 'Đồ hộp & Bảo quản',
  dry_goods_staples: 'Đồ khô & Lương thực',
  eggs_dairy: 'Sữa, Kem, Bơ & Trứng',
  fallback: 'Khác',
  fresh_produce: 'Rau củ & Trái cây tươi',
  non_food: 'Bao bì, Vật tư & Thiết bị',
  oils_fats: 'Dầu ăn & Chất béo',
  prepared_food: 'Thực phẩm chế biến sẵn',
  protein_meat: 'Thịt & Gia cầm',
  protein_seafood: 'Hải sản',
  seasonings_sauces: 'Gia vị & Nước sốt',
};

export function SuppliersView({
  cityCode,
  suppliers,
  summary,
  loading,
  error,
  onRetry,
  onOpenSupplierOffers,
  onOpenCategoryOffers,
  onCopy,
}: Props) {
  const [innerTab, setInnerTab] = useState<'suppliers' | 'categories'>('suppliers');
  const [searchQ, setSearchQ] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const filteredSuppliers = useMemo(() => {
    const q = searchQ.trim().toLowerCase().normalize('NFC');
    return suppliers.filter((s) => {
      if (cityCode !== 'ALL' && s.city_code !== cityCode) return false;
      if (roleFilter && s.supplier_role !== roleFilter) return false;
      if (!q) return true;
      const hay = `${s.name} ${s.address || ''} ${s.phone || ''} ${s.secondary_phones.join(' ')} ${s.city_code}`
        .toLowerCase()
        .normalize('NFC');
      return hay.includes(q);
    });
  }, [suppliers, cityCode, roleFilter, searchQ]);

  const groupedCategories = useMemo(() => {
    const groups: Record<string, NonNullable<LookupSummaryResponse['category_counts']>> = {};
    for (const c of summary?.category_counts ?? []) {
      if (!groups[c.category_group]) groups[c.category_group] = [];
      groups[c.category_group].push(c);
    }
    return Object.entries(groups).sort((a, b) => {
      if (a[0] === 'fallback') return 1;
      if (b[0] === 'fallback') return -1;
      return (GROUP_LABEL_VI[a[0]] || a[0]).localeCompare(GROUP_LABEL_VI[b[0]] || b[0], 'vi');
    });
  }, [summary]);

  return (
    <div className="page-stack">
      <div className="panel page-stack">
        <div className="segment-tabs two-col" role="tablist">
          <button
            type="button"
            className={`segment-tab${innerTab === 'suppliers' ? ' active' : ''}`}
            onClick={() => setInnerTab('suppliers')}
          >
            Nhà cung cấp ({filteredSuppliers.length})
          </button>
          <button
            type="button"
            className={`segment-tab${innerTab === 'categories' ? ' active' : ''}`}
            onClick={() => setInnerTab('categories')}
          >
            Danh mục ({summary?.total_categories ?? '—'})
          </button>
        </div>

        {innerTab === 'suppliers' && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
            <div className="search-input-wrap" style={{ minWidth: 200 }}>
              <Search size={16} className="search-input-icon" aria-hidden="true" />
              <label htmlFor="sup-search" className="sr-only">
                Tìm nhà cung cấp theo tên hoặc địa chỉ
              </label>
              <input
                id="sup-search"
                type="search"
                className="input-control"
                style={{ paddingLeft: 36, paddingRight: 36 }}
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Tìm tên NCC, địa chỉ, SĐT..."
              />
              {searchQ && (
                <button
                  type="button"
                  className="search-clear-btn"
                  aria-label="Xóa từ khóa tìm NCC"
                  onClick={() => setSearchQ('')}
                >
                  <X size={16} aria-hidden="true" />
                </button>
              )}
            </div>
            <label htmlFor="sup-role-filter" className="sr-only">
              Lọc vai trò NCC
            </label>
            <select
              id="sup-role-filter"
              className="select-control cta-full-mobile"
              style={{ minWidth: 180 }}
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
            >
              <option value="">Tất cả vai trò</option>
              {Object.entries(ROLE_LABEL_VI).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {loading ? (
        <LoadingCards count={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : innerTab === 'suppliers' ? (
        filteredSuppliers.length === 0 ? (
          <EmptyState
            kind="search"
            title="Không tìm thấy nhà cung cấp phù hợp"
            description="Thử xóa từ khóa hoặc chuyển sang vai trò/khu vực khác."
            actions={
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setSearchQ('');
                  setRoleFilter('');
                }}
              >
                Đặt lại bộ lọc
              </button>
            }
          />
        ) : (
          <div className="sup-grid">
            {filteredSuppliers.map((sup) => (
              <article key={sup.supplier_id} className="sup-card">
                <SupplierContactBlock supplier={sup} onCopy={onCopy} />
                <div style={{ marginTop: 'auto', paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ width: '100%' }}
                    onClick={() => onOpenSupplierOffers(sup.supplier_id)}
                  >
                    Xem bảng giá NCC
                    <ArrowRight size={14} aria-hidden="true" />
                  </button>
                </div>
              </article>
            ))}
          </div>
        )
      ) : (
        <div className="page-stack">
          {groupedCategories.map(([group, cats]) => (
            <section key={group} className="cat-group-card">
              <h2 style={{ fontSize: 15 }}>
                {GROUP_LABEL_VI[group] || group}{' '}
                <span className="helper-note tabular">({cats.length})</span>
              </h2>
              <div className="cat-tile-grid">
                {cats.map((c) => {
                  const cnt = cityCode === 'ALL' ? c.offer_count : c.by_city[cityCode];
                  return (
                    <button
                      key={c.category_code}
                      type="button"
                      className="cat-tile"
                      onClick={() => onOpenCategoryOffers(c.category_code)}
                    >
                      <span style={{ fontWeight: 600, fontSize: 13.5, overflowWrap: 'anywhere' }}>
                        {c.display_name_vi}
                      </span>
                      <span className="badge badge-neutral tabular">{formatIntVi(cnt)}</span>
                    </button>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
