import { useEffect, useState } from 'react';
import { Copy, ExternalLink, History, MessageSquare, Scale, X } from 'lucide-react';
import { fetchOfferAlternatives, fetchOfferHistory } from '../lib/api';
import {
  CITY_LABEL,
  buildInquiryMessage,
  formatDateTimeVn,
  formatPctVi,
  formatSupplierDisplayName,
  formatUnitAndSize,
  formatVndExact,
  getPrimaryDisplayPrice,
  safeHttpUrl,
} from '../lib/format';
import type {
  AlternativesResponse,
  CityFilter,
  LookupItem,
  OfferPriceHistoryOut,
} from '../lib/types';
import { ProductThumb } from './ProductThumb';
import { SupplierContactBlock } from './SupplierContactBlock';
import { ReviewBadge, VatBadge } from './VatBadge';

interface Props {
  item: LookupItem | null;
  cityCode: CityFilter;
  onClose: () => void;
  onSelectOffer: (item: LookupItem) => void;
  onCopy: (text: string, label: string) => void;
}

export function OfferDetailDrawer({ item, cityCode, onClose, onSelectOffer, onCopy }: Props) {
  const [history, setHistory] = useState<OfferPriceHistoryOut[]>([]);
  const [histLoading, setHistLoading] = useState(false);
  const [histError, setHistError] = useState<string | null>(null);

  const [alts, setAlts] = useState<AlternativesResponse | null>(null);
  const [altLoading, setAltLoading] = useState(false);
  const [altError, setAltError] = useState<string | null>(null);

  useEffect(() => {
    if (!item) return;
    const ctrl = new AbortController();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);

    setHistLoading(true);
    setHistError(null);
    fetchOfferHistory(item.offer.offer_id, ctrl.signal)
      .then((rows) => setHistory(rows))
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') setHistError((err as Error).message);
      })
      .finally(() => setHistLoading(false));

    setAltLoading(true);
    setAltError(null);
    fetchOfferAlternatives(item.offer.offer_id, cityCode, ctrl.signal)
      .then((resp) => setAlts(resp))
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') setAltError((err as Error).message);
      })
      .finally(() => setAltLoading(false));

    return () => {
      ctrl.abort();
      window.removeEventListener('keydown', onKey);
    };
  }, [item, cityCode, onClose]);

  if (!item) return null;

  // Use formatSupplierDisplayName cleanly in alternatives too
  const { offer, supplier, distributor, derived_price_per_base } = item;
  const price = getPrimaryDisplayPrice(offer);
  const safeSrcUrl = safeHttpUrl(offer.source.url);

  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} aria-hidden="true" />
      <aside
        className="drawer-panel"
        role="dialog"
        aria-modal="true"
        aria-label={`Chi tiết sản phẩm ${offer.product_name}`}
      >
        <div className="drawer-header">
          <ProductThumb src={item.image_url} alt={offer.product_name} size="lg" />
          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
              <VatBadge basis={offer.price_vat_basis} vatRate={offer.vat_rate} />
              <ReviewBadge status={offer.category_review_status} />
              {supplier?.city_code && (
                <span className="badge badge-city">{CITY_LABEL[supplier.city_code]}</span>
              )}
            </div>
            <h2 className="drawer-title">{offer.product_name}</h2>
          </div>
          <button
            type="button"
            className="btn btn-icon btn-ghost"
            onClick={onClose}
            aria-label="Đóng chi tiết"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <div className="drawer-body">
          {/* Supplier Contact (prominent above secondary metadata for 1-tap calling on mobile) */}
          <section className="detail-section">
            <div className="detail-section-title">Thông tin nhà cung cấp liên hệ</div>
            <SupplierContactBlock supplier={supplier} onCopy={onCopy} />
            {distributor && (
              <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px dashed var(--border)' }}>
                <div className="helper-note" style={{ marginBottom: 4 }}>Đơn vị phân phối:</div>
                <SupplierContactBlock supplier={distributor} compact onCopy={onCopy} />
              </div>
            )}
          </section>

          {/* Price Summary */}
          <section className="detail-section">
            <div className="detail-section-title">Giá &amp; cơ sở thuế VAT (từ API)</div>
            <div className="offer-price-box">
              <div>
                <div className={`price-primary${price.amount === null ? ' no-price' : ''}`} style={{ fontSize: 22 }}>
                  {price.amount !== null ? formatVndExact(price.amount) : 'Liên hệ'}
                </div>
                <div className="helper-note">
                  {offer.price_vat_basis === 'unknown' &&
                    'NCC chưa công bố giá đã/chưa gồm VAT — hệ thống không tự cộng trừ 8%/10%.'}
                  {offer.price_vat_basis === 'included_vat' && offer.vat_rate === null &&
                    'Giá đã bao gồm VAT (nguồn không nêu % thuế suất cụ thể).'}
                  {offer.price_vat_basis === 'excluded_vat' && offer.vat_rate !== null &&
                    `Đơn giá chưa VAT. Tổng đã VAT ${offer.vat_rate}% từ API: ${formatVndExact(offer.total_price)}.`}
                  {offer.price_vat_basis === 'excluded_vat' && offer.vat_rate === null &&
                    'Đơn giá chưa gồm VAT (nguồn chưa nêu % thuế suất).'}
                  {offer.price_vat_basis === 'no_price' &&
                    'Nguồn chưa công khai giá. Hãy liên hệ trực tiếp NCC.'}
                </div>
              </div>
            </div>

            <div className="kv-grid" style={{ marginTop: 4 }}>
              <span className="kv-key">Giá chưa VAT</span>
              <span className="kv-val tabular">{offer.unit_price !== null ? formatVndExact(offer.unit_price) : 'Chưa công bố'}</span>

              <span className="kv-key">Giá đã gồm VAT</span>
              <span className="kv-val tabular">{offer.total_price !== null ? formatVndExact(offer.total_price) : 'Chưa công bố'}</span>

              <span className="kv-key">Giá niêm yết gốc</span>
              <span className="kv-val tabular">{offer.source.raw_price !== null ? formatVndExact(offer.source.raw_price) : 'Chưa công bố'}</span>

              <span className="kv-key">Đơn giá cơ sở API</span>
              <span className="kv-val tabular">
                {offer.price_per_base_unit !== null && offer.base_unit
                  ? `${formatVndExact(offer.price_per_base_unit)}/${offer.base_unit}`
                  : 'Chưa công bố'}
              </span>

              {derived_price_per_base && derived_price_per_base.is_derived && (
                <>
                  <span className="kv-key">Đơn giá quy đổi</span>
                  <span className="kv-val tabular">
                    {formatVndExact(derived_price_per_base.value)}/{derived_price_per_base.base_unit}{' '}
                    <span className="helper-note">
                      (tự tính ·{' '}
                      {derived_price_per_base.vat_basis === 'unknown'
                        ? 'chưa rõ VAT'
                        : derived_price_per_base.vat_basis === 'excluded_vat'
                          ? 'chưa VAT'
                          : derived_price_per_base.derived_from_excluded_vat && offer.vat_rate !== null
                            ? `đã +${offer.vat_rate}% VAT`
                            : 'đã gồm VAT'})
                    </span>
                  </span>
                </>
              )}

              <span className="kv-key">Thương hiệu</span>
              <span className="kv-val">{offer.brand || (offer.brand_status === 'unbranded' ? 'Không nhãn hiệu' : 'Chưa rõ hãng')}</span>

              <span className="kv-key">Quy cách</span>
              <span className="kv-val">{formatUnitAndSize(offer)}</span>

              <span className="kv-key">Danh mục</span>
              <span className="kv-val">
                {item.category_display_name_vi || offer.category_code || 'Chưa gán'}
                {offer.raw_category_path ? ` · nguồn: ${offer.raw_category_path}` : ''}
              </span>

              <span className="kv-key">Xuất xứ</span>
              <span className="kv-val">
                {offer.origin_region || offer.origin_country || 'Chưa công bố'}
              </span>

              <span className="kv-key">Cập nhật nguồn</span>
              <span className="kv-val tabular">{formatDateTimeVn(offer.source.fetched_at)}</span>

              <span className="kv-key">Mã SKU nguồn</span>
              <span className="kv-val tabular">{offer.source.source_sku || 'Chưa có'}</span>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
              {safeSrcUrl && (
                <a
                  href={safeSrcUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-sm"
                >
                  <ExternalLink size={14} aria-hidden="true" />
                  Trang nguồn
                </a>
              )}
              <button
                type="button"
                className="btn btn-sm"
                onClick={() =>
                  onCopy(buildInquiryMessage(offer, supplier), 'Đã sao chép tin nhắn hỏi giá')
                }
              >
                <MessageSquare size={14} aria-hidden="true" />
                Hỏi giá
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onCopy(offer.offer_id, `Đã sao chép mã ${offer.offer_id}`)}
              >
                <Copy size={14} aria-hidden="true" />
                Chép mã
              </button>
            </div>
          </section>

          {/* Alternatives Comparison */}
          <section className="detail-section">
            <div className="detail-section-title" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Scale size={14} aria-hidden="true" />
              So sánh nhà cung cấp khác ({cityCode === 'ALL' ? 'Toàn quốc' : CITY_LABEL[cityCode]})
            </div>
            {altLoading && <div className="helper-note">Đang đối chiếu toàn kho...</div>}
            {altError && <div className="alert-banner alert-danger">{altError}</div>}
            {!altLoading && !altError && alts && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {alts.strong_matches.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div className="helper-note" style={{ fontWeight: 600 }}>
                      Cùng hãng &amp; biến thể tương đồng ({alts.strong_total})
                    </div>
                    {alts.strong_matches.slice(0, 6).map((alt) => {
                      const ap = getPrimaryDisplayPrice(alt.offer);
                      const d = alt.comparison.delta_per_base;
                      const isCheaper = d !== null && d.startsWith('-');
                      const isHigher = d !== null && !d.startsWith('-') && d !== '0';
                      return (
                        <div key={alt.offer.offer_id} className="alt-card">
                          <div className="menu-proposal-row">
                            <ProductThumb src={alt.image_url} alt={alt.offer.product_name} size="sm" />
                            <div style={{ minWidth: 0, flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                                <button
                                  type="button"
                                  className="offer-title-btn"
                                  onClick={() => onSelectOffer(alt)}
                                  style={{ fontWeight: 600, fontSize: 13 }}
                                >
                                  {alt.offer.product_name}
                                </button>
                                <VatBadge basis={alt.offer.price_vat_basis} vatRate={alt.offer.vat_rate} />
                              </div>
                              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 6, fontSize: 12.5 }}>
                                <span className="tabular" style={{ fontWeight: 700 }}>
                                  {ap.amount !== null ? formatVndExact(ap.amount) : 'Liên hệ'} · {formatUnitAndSize(alt.offer)}
                                </span>
                                {alt.comparison.vat_compatible && d !== null ? (
                                  <span
                                    className={`badge ${isCheaper ? 'badge-excl' : isHigher ? 'badge-danger' : 'badge-neutral'}`}
                                  >
                                    {isCheaper
                                      ? `Rẻ hơn ${formatPctVi(alt.comparison.delta_pct?.replace('-', ''))}`
                                      : isHigher
                                        ? `Đắt hơn ${formatPctVi(alt.comparison.delta_pct)}`
                                        : 'Bằng giá'}
                                  </span>
                                ) : (
                                  <span className="badge badge-unk">Đối chiếu VAT</span>
                                )}
                              </div>
                              <div className="helper-note">
                                {formatSupplierDisplayName(alt.supplier?.name, alt.supplier?.city_code)} · {alt.comparison.note_vi}
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="helper-note">
                    Chưa tìm thấy NCC khác bán cùng hãng &amp; biến thể tương đồng trong khu vực này.
                  </div>
                )}

                {alts.same_category_candidates.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div className="helper-note" style={{ fontWeight: 600 }}>
                      Gợi ý khác cùng danh mục ({alts.same_category_total})
                    </div>
                    {alts.same_category_candidates.slice(0, 4).map((alt) => {
                      const ap = getPrimaryDisplayPrice(alt.offer);
                      return (
                        <div key={alt.offer.offer_id} className="alt-card">
                          <div className="menu-proposal-row">
                            <ProductThumb src={alt.image_url} alt={alt.offer.product_name} size="sm" />
                            <div style={{ minWidth: 0, flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                                <button
                                  type="button"
                                  className="offer-title-btn"
                                  onClick={() => onSelectOffer(alt)}
                                  style={{ fontWeight: 600, fontSize: 13 }}
                                >
                                  {alt.offer.product_name}
                                </button>
                                <VatBadge basis={alt.offer.price_vat_basis} vatRate={alt.offer.vat_rate} />
                              </div>
                              <div className="helper-note tabular">
                                {ap.amount !== null ? formatVndExact(ap.amount) : 'Liên hệ'} · {formatUnitAndSize(alt.offer)} ·{' '}
                                {formatSupplierDisplayName(alt.supplier?.name, alt.supplier?.city_code)}
                              </div>
                              <div className="helper-note">{alt.comparison.note_vi}</div>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </section>

          {/* Price History */}
          <section className="detail-section">
            <div className="detail-section-title" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <History size={14} aria-hidden="true" />
              Lịch sử ghi nhận giá
            </div>
            {histLoading && <div className="helper-note">Đang tải lịch sử giá...</div>}
            {histError && <div className="alert-banner alert-danger">{histError}</div>}
            {!histLoading && !histError && history.length === 0 && (
              <div className="helper-note">Chưa có bản chụp lịch sử giá.</div>
            )}
            {!histLoading && !histError && history.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {history.length === 1 && (
                  <div className="helper-note">
                    Mốc ghi nhận đầu tiên (1 bản chụp) — chưa có nhiều kỳ để vẽ xu hướng tăng/giảm.
                  </div>
                )}
                {history.map((h) => (
                  <div key={h.id} className="alt-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                      <span className="tabular" style={{ fontSize: 12.5, fontWeight: 600 }}>
                        {formatDateTimeVn(h.fetched_at)}
                      </span>
                      <VatBadge basis={h.price_vat_basis} vatRate={h.vat_rate} />
                    </div>
                    <div className="helper-note tabular">
                      Giá gốc: {h.source_raw_price !== null ? formatVndExact(h.source_raw_price) : 'Liên hệ'}
                      {h.unit_price !== null ? ` · Chưa VAT: ${formatVndExact(h.unit_price)}` : ''}
                      {h.total_price !== null ? ` · Đã VAT: ${formatVndExact(h.total_price)}` : ''}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </aside>
    </>
  );
}
