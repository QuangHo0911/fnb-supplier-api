import { Copy, ExternalLink, MapPin, Phone } from 'lucide-react';
import {
  CITY_LABEL,
  ROLE_LABEL_VI,
  formatPhoneVi,
  safeHttpUrl,
  safeTelHref,
} from '../lib/format';
import type { SupplierOut } from '../lib/types';

interface Props {
  supplier: SupplierOut | null;
  compact?: boolean;
  onCopy: (text: string, label: string) => void;
}

export function SupplierContactBlock({ supplier, compact = false, onCopy }: Props) {
  if (!supplier) {
    return (
      <div className="helper-note">Chưa có thông tin nhà cung cấp từ API.</div>
    );
  }

  const allPhones = [supplier.phone, ...supplier.secondary_phones].filter(
    (p): p is string => Boolean(p),
  );
  const uniquePhones = Array.from(new Set(allPhones));
  const safeWeb = safeHttpUrl(supplier.website_url);
  const roleLabel = supplier.supplier_role ? ROLE_LABEL_VI[supplier.supplier_role] || supplier.supplier_role : 'Chưa công bố';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 6 }}>
          <span style={{ fontWeight: 700, fontSize: compact ? 13 : 14.5, overflowWrap: 'anywhere', minWidth: 0 }}>
            {supplier.name}
          </span>
          <span className="badge badge-city" style={{ flexShrink: 0 }}>{CITY_LABEL[supplier.city_code]}</span>
        </div>
        <div>
          <span className="badge badge-neutral">{roleLabel}</span>
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6, fontSize: 12.5, color: 'var(--ink-secondary)' }}>
        <MapPin size={14} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
        <span style={{ overflowWrap: 'anywhere' }}>
          {supplier.address || 'Chưa công bố địa chỉ'}
        </span>
      </div>

      {uniquePhones.length === 0 ? (
        <div className="helper-note">SĐT liên hệ: Chưa công bố</div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div className="phone-pills">
            {uniquePhones.slice(0, compact ? 4 : 2).map((phone, idx) => {
              const telHref = safeTelHref(phone);
              const display = formatPhoneVi(phone);
              return (
                <div key={phone} className="phone-pill">
                  {telHref ? (
                    <a href={telHref} title={idx === 0 ? 'SĐT chính' : `SĐT phụ ${idx}`}>
                      <Phone size={13} aria-hidden="true" />
                      <span>{display}</span>
                    </a>
                  ) : (
                    <span style={{ padding: '6px 10px', fontSize: 13 }}>{display}</span>
                  )}
                  <button
                    type="button"
                    aria-label={`Sao chép số ${display}`}
                    title="Sao chép SĐT"
                    onClick={() => onCopy(phone, `Đã sao chép SĐT ${display}`)}
                  >
                    <Copy size={13} aria-hidden="true" />
                  </button>
                </div>
              );
            })}
          </div>
          {uniquePhones.length > (compact ? 4 : 2) && (
            <details className="extra-phones">
              <summary>Xem thêm {uniquePhones.length - (compact ? 4 : 2)} SĐT phụ</summary>
              <div className="phone-pills" style={{ marginTop: 6 }}>
                {uniquePhones.slice(compact ? 4 : 2).map((phone, idx) => {
                  const telHref = safeTelHref(phone);
                  const display = formatPhoneVi(phone);
                  return (
                    <div key={phone} className="phone-pill">
                      {telHref ? (
                        <a href={telHref} title={`SĐT phụ ${idx + (compact ? 5 : 3)}`}>
                          <Phone size={13} aria-hidden="true" />
                          <span>{display}</span>
                        </a>
                      ) : (
                        <span style={{ padding: '6px 10px', fontSize: 13 }}>{display}</span>
                      )}
                      <button
                        type="button"
                        aria-label={`Sao chép số ${display}`}
                        title="Sao chép SĐT"
                        onClick={() => onCopy(phone, `Đã sao chép SĐT ${display}`)}
                      >
                        <Copy size={13} aria-hidden="true" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </details>
          )}
        </div>
      )}

      {safeWeb ? (
        <a
          href={safeWeb}
          target="_blank"
          rel="noopener noreferrer"
          className="sup-web-link"
        >
          <ExternalLink size={13} aria-hidden="true" />
          <span style={{ overflowWrap: 'anywhere' }}>{safeWeb}</span>
        </a>
      ) : (
        <div className="helper-note">Website: Chưa công bố</div>
      )}
    </div>
  );
}
