import { Building2, FileSpreadsheet, PackageSearch, Search } from 'lucide-react';
import type { ReactNode } from 'react';
import { formatIntVi } from '../lib/format';
import type { CityFilter, LookupSummaryResponse } from '../lib/types';

export type ActiveTab = 'lookup' | 'menu' | 'suppliers';

interface Props {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  cityCode: CityFilter;
  onCityChange: (city: CityFilter) => void;
  summary: LookupSummaryResponse | null;
  children: ReactNode;
}

const CITY_OPTIONS: Array<{ value: CityFilter; shortLabel: string; longLabel: string }> = [
  { value: 'HCM', shortLabel: 'HCM', longLabel: 'TP.HCM' },
  { value: 'HAN', shortLabel: 'HAN', longLabel: 'Hà Nội' },
  { value: 'DAD', shortLabel: 'DAD', longLabel: 'Đà Nẵng' },
  { value: 'ALL', shortLabel: '3 vùng', longLabel: 'Tất cả 3 vùng' },
];

export function AppShell({
  activeTab,
  onTabChange,
  cityCode,
  onCityChange,
  summary,
  children,
}: Props) {
  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="top-header-inner">
          <button
            type="button"
            className="brand-mark"
            onClick={() => onTabChange('lookup')}
          >
            <span className="brand-icon" aria-hidden="true">
              <PackageSearch size={17} />
            </span>
            <span className="brand-text">
              <span className="brand-name">Sổ Giá F&amp;B</span>
              <span className="brand-sub">Tra cứu NCC &amp; đối chiếu COGS</span>
            </span>
          </button>

          <nav className="desktop-nav" aria-label="Điều hướng chính">
            <button
              type="button"
              className={`nav-tab${activeTab === 'lookup' ? ' active' : ''}`}
              aria-current={activeTab === 'lookup' ? 'page' : undefined}
              onClick={() => onTabChange('lookup')}
            >
              <Search size={15} aria-hidden="true" />
              Tra cứu
            </button>
            <button
              type="button"
              className={`nav-tab${activeTab === 'menu' ? ' active' : ''}`}
              aria-current={activeTab === 'menu' ? 'page' : undefined}
              onClick={() => onTabChange('menu')}
            >
              <FileSpreadsheet size={15} aria-hidden="true" />
              Menu COGS
            </button>
            <button
              type="button"
              className={`nav-tab${activeTab === 'suppliers' ? ' active' : ''}`}
              aria-current={activeTab === 'suppliers' ? 'page' : undefined}
              onClick={() => onTabChange('suppliers')}
            >
              <Building2 size={15} aria-hidden="true" />
              NCC &amp; DM
            </button>
          </nav>

          <div className="header-controls">
            {/* Mobile compact select */}
            <label htmlFor="city-select-mobile" className="sr-only">
              Chọn khu vực
            </label>
            <select
              id="city-select-mobile"
              className="city-select-mobile"
              value={cityCode}
              onChange={(e) => onCityChange(e.target.value as CityFilter)}
            >
              {CITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.longLabel}
                </option>
              ))}
            </select>

            {/* Tablet / Desktop segmented control */}
            <div className="city-segmented" role="group" aria-label="Chọn khu vực">
              {CITY_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`city-seg-btn${cityCode === opt.value ? ' active' : ''}`}
                  aria-pressed={cityCode === opt.value}
                  onClick={() => onCityChange(opt.value)}
                >
                  {opt.shortLabel}
                </button>
              ))}
            </div>

            {summary && (
              <span className="data-pill tabular" title="Dữ liệu đọc trực tiếp từ API nhà cung cấp">
                {formatIntVi(summary.total_offers)} chào giá · {formatIntVi(summary.total_suppliers)} NCC
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="app-main">{children}</main>

      <nav className="bottom-nav" aria-label="Điều hướng di động">
        <button
          type="button"
          className={`bottom-nav-btn${activeTab === 'lookup' ? ' active' : ''}`}
          aria-current={activeTab === 'lookup' ? 'page' : undefined}
          onClick={() => onTabChange('lookup')}
        >
          <Search size={19} aria-hidden="true" />
          <span>Tra cứu</span>
        </button>
        <button
          type="button"
          className={`bottom-nav-btn${activeTab === 'menu' ? ' active' : ''}`}
          aria-current={activeTab === 'menu' ? 'page' : undefined}
          onClick={() => onTabChange('menu')}
        >
          <FileSpreadsheet size={19} aria-hidden="true" />
          <span>Menu COGS</span>
        </button>
        <button
          type="button"
          className={`bottom-nav-btn${activeTab === 'suppliers' ? ' active' : ''}`}
          aria-current={activeTab === 'suppliers' ? 'page' : undefined}
          onClick={() => onTabChange('suppliers')}
        >
          <Building2 size={19} aria-hidden="true" />
          <span>NCC &amp; DM</span>
        </button>
      </nav>
    </div>
  );
}
