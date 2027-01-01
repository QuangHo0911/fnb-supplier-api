import { Copy, Eye, Phone } from 'lucide-react';
import {
  CITY_LABEL,
  ROLE_LABEL_VI,
  formatUnitAndSize,
  formatVndExact,
  getPrimaryDisplayPrice,
  safeTelHref,
} from '../lib/format';
import type { LookupItem, VatBasis } from '../lib/types';
import { ProductThumb } from './ProductThumb';
import { ReviewBadge, VatBadge } from './VatBadge';

interface Props {
  item: LookupItem;
  preferredBasis?: VatBasis | null;
  selected?: boolean;
  showCityBadge?: boolean;
  onSelect: (item: LookupItem) => void;
  onCopy: (text: string, label: string) => void;
}

export function OfferCard({
  item,
  preferredBasis,
  selected = false,
  showCityBadge = false,
  onSelect,
  onCopy,
}: Props) {
  const { offer, supplier, derived_price_per_base } = item;
  const price = getPrimaryDisplayPrice(offer, preferredBasis);
  const telHref = safeTelHref(supplier?.phone);
  const roleVi = supplier?.supplier_role ? ROLE_LABEL_VI[supplier.supplier_role] || supplier.supplier_role : null;

  return (
    <article className={`offer-card${selected ? ' selected' : ''}`}>
      <div className="offer-card-top">
        <button
          type="button"
          className="offer-title-btn"
          onClick={() => onSelect(item)}
          style={{ display: 'flex', alignItems: 'flex-start', gap: 10, width: '100%' }}
        >
          <ProductThumb src={item.image_url} alt={offer.product_name} size="md" />
          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 6 }}>
              <div className="offer-name">{offer.product_name}</div>
              <ReviewBadge status={offer.category_review_status} />
            </div>
            <div className="offer-submeta">
              <span>{offer.brand || (offer.brand_status === 'unbranded' ? 'Không nhãn hiệu' : 'Chưa rõ hãng')}</span>
              <span>·</span>
              <span>{formatUnitAndSize(offer)}</span>
              {item.category_display_name_vi && (
                <>
                  <span>·</span>
                  <span>{item.category_display_name_vi}</span>
                </>
              )}
            </div>
          </div>
        </button>
      </div>

      <div className="offer-price-box">
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
          <span className={`price-primary${price.amount === null ? ' no-price' : ''}`}>
            {price.amount !== null ? formatVndExact(price.amount) : 'Chưa có giá'}
          </span>
          <VatBadge basis={price.basis} vatRate={offer.vat_rate} />
        </div>
        {derived_price_per_base && (
          <span className="price-base-sub">
            {formatVndExact(derived_price_per_base.value)}/{derived_price_per_base.base_unit}
            {derived_price_per_base.derived_from_excluded_vat && offer.vat_rate !== null
              ? ` (đã +${offer.vat_rate}% VAT)`
              : derived_price_per_base.vat_basis === 'unknown'
                ? ' (chưa rõ VAT)'
                : ''}
          </span>
        )}
      </div>

      <div className="offer-supplier-line">
        {showCityBadge && supplier?.city_code && (
          <span className="badge badge-city">{CITY_LABEL[supplier.city_code]}</span>
        )}
        <span className="offer-supplier-name">{supplier?.name || 'Chưa rõ NCC'}</span>
        {roleVi && <span className="badge badge-neutral" style={{ fontSize: 10.5, padding: '1px 6px' }}>{roleVi}</span>}
      </div>

      <div className="offer-card-actions">
        {telHref && supplier?.phone ? (
          <a
            href={telHref}
            className="btn btn-primary btn-sm"
            aria-label={`Gọi ${supplier.name}`}
          >
            <Phone size={14} aria-hidden="true" />
            Gọi NCC
          </a>
        ) : (
          <button
            type="button"
            className="btn btn-subtle btn-sm"
            disabled
            title="API chưa có số điện thoại NCC này"
          >
            <Phone size={14} aria-hidden="true" />
            Chưa có SĐT
          </button>
        )}

        {supplier?.phone && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => onCopy(supplier.phone!, `Đã sao chép SĐT ${supplier.name}`)}
          >
            <Copy size={14} aria-hidden="true" />
            Copy SĐT
          </button>
        )}

        <button type="button" className="btn btn-sm" onClick={() => onSelect(item)}>
          <Eye size={14} aria-hidden="true" />
          Chi tiết
        </button>
      </div>
    </article>
  );
}
