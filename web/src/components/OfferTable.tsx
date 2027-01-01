import { Phone } from 'lucide-react';
import {
  CITY_LABEL,
  ROLE_LABEL_VI,
  formatPhoneVi,
  formatUnitAndSize,
  formatVndExact,
  getPrimaryDisplayPrice,
  safeTelHref,
} from '../lib/format';
import type { LookupItem, VatBasis } from '../lib/types';
import { ProductThumb } from './ProductThumb';
import { ReviewBadge, VatBadge } from './VatBadge';

interface Props {
  items: LookupItem[];
  preferredBasis?: VatBasis | null;
  selectedId?: string | null;
  showCityColumn?: boolean;
  onSelect: (item: LookupItem) => void;
}

export function OfferTable({
  items,
  preferredBasis,
  selectedId,
  showCityColumn = false,
  onSelect,
}: Props) {
  return (
    <div className="table-wrap">
      <table className="ledger-table">
        <thead>
          <tr>
            <th>Sản phẩm &amp; thương hiệu</th>
            <th>Quy cách</th>
            <th className="num">Giá niêm yết</th>
            <th>Cơ sở VAT</th>
            <th className="num">Đơn giá cơ sở</th>
            {showCityColumn && <th>Vùng</th>}
            <th>NCC liên hệ</th>
            <th>SĐT</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const { offer, supplier, derived_price_per_base } = item;
            const price = getPrimaryDisplayPrice(offer, preferredBasis);
            const telHref = safeTelHref(supplier?.phone);
            const isSel = selectedId === offer.offer_id;
            return (
              <tr
                key={offer.offer_id}
                className={`clickable${isSel ? ' selected' : ''}`}
                onClick={() => onSelect(item)}
              >
                <td>
                  <div className="table-prod-cell">
                    <ProductThumb src={item.image_url} alt={offer.product_name} size="sm" />
                    <div style={{ minWidth: 0 }}>
                      <div className="table-prod-name">{offer.product_name}</div>
                      <div className="table-prod-sub">
                        <span>{offer.brand || (offer.brand_status === 'unbranded' ? 'Không nhãn hiệu' : 'Chưa rõ hãng')}</span>
                        {item.category_display_name_vi && (
                          <>
                            <span>·</span>
                            <span>{item.category_display_name_vi}</span>
                          </>
                        )}
                        <ReviewBadge status={offer.category_review_status} />
                      </div>
                    </div>
                  </div>
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>{formatUnitAndSize(offer)}</td>
                <td className="num" style={{ fontWeight: 700, fontSize: 13.5 }}>
                  {price.amount !== null ? formatVndExact(price.amount) : <span style={{ color: 'var(--ink-muted)' }}>Liên hệ</span>}
                </td>
                <td>
                  <VatBadge basis={price.basis} vatRate={offer.vat_rate} />
                </td>
                <td className="num" style={{ color: 'var(--ink-secondary)' }}>
                  {derived_price_per_base ? (
                    <div>
                      <div>{formatVndExact(derived_price_per_base.value)}/{derived_price_per_base.base_unit}</div>
                      {derived_price_per_base.is_derived && (
                        <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                          {derived_price_per_base.vat_basis === 'unknown'
                            ? 'tự tính · chưa rõ VAT'
                            : derived_price_per_base.vat_basis === 'excluded_vat'
                              ? 'tự tính · chưa VAT'
                              : derived_price_per_base.derived_from_excluded_vat && offer.vat_rate !== null
                                ? `(đã +${offer.vat_rate}% VAT)`
                                : 'tự tính · đã VAT'}
                        </div>
                      )}
                    </div>
                  ) : (
                    <span style={{ color: 'var(--ink-muted)' }}>—</span>
                  )}
                </td>
                {showCityColumn && (
                  <td>
                    {supplier?.city_code ? <span className="badge badge-city">{CITY_LABEL[supplier.city_code]}</span> : '—'}
                  </td>
                )}
                <td style={{ maxWidth: 220 }}>
                  <div style={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{supplier?.name || 'Chưa rõ NCC'}</div>
                  {supplier?.supplier_role && (
                    <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                      {ROLE_LABEL_VI[supplier.supplier_role] || supplier.supplier_role}
                    </div>
                  )}
                </td>
                <td onClick={(e) => e.stopPropagation()} style={{ whiteSpace: 'nowrap' }}>
                  {telHref && supplier?.phone ? (
                    <a
                      href={telHref}
                      className="table-tel-link tabular"
                    >
                      <Phone size={13} aria-hidden="true" />
                      {formatPhoneVi(supplier.phone)}
                    </a>
                  ) : (
                    <span style={{ color: 'var(--ink-muted)', fontSize: 12 }}>Chưa công bố</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
