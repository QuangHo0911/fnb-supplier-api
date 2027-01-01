import type { CityCode, OfferOut, SupplierOut, VatBasis } from './types';

const SCALE = 10000n;

/** Parse decimal string into scaled BigInt (x10,000) with ROUND_HALF_UP beyond 4dp (no silent truncation). */
export function parseDecimalScaled(raw: string | null | undefined): bigint | null {
  if (raw === null || raw === undefined) return null;
  const s = String(raw).trim();
  if (!s) return null;
  const match = s.match(/^(-)?(\d+)(?:\.(\d+))?$/);
  if (!match) return null;
  const neg = match[1] === '-';
  const intPart = match[2];
  const fracRaw = match[3] || '';
  const fracPart = fracRaw.padEnd(4, '0').slice(0, 4);
  let val = BigInt(intPart) * SCALE + BigInt(fracPart);
  if (fracRaw.length > 4 && Number(fracRaw[4]) >= 5) {
    val += 1n;
  }
  return neg ? -val : val;
}

export function formatScaledDecimal(val: bigint): string {
  const neg = val < 0n;
  const abs = neg ? -val : val;
  const intPart = abs / SCALE;
  const fracPart = abs % SCALE;
  const intStr = intPart.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  if (fracPart === 0n) return `${neg ? '-' : ''}${intStr}`;
  const fracTrimmed = fracPart.toString().padStart(4, '0').replace(/0+$/, '');
  return `${neg ? '-' : ''}${intStr},${fracTrimmed}`;
}

/** Exact vi-VN currency formatting preserving non-zero decimals up to 4dp, using NBSP before ₫. */
export function formatVndExact(raw: string | null | undefined): string {
  const scaled = parseDecimalScaled(raw);
  if (scaled === null) return 'Chưa có giá';
  return `${formatScaledDecimal(scaled)}\u00A0₫`;
}

export function formatIntVi(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '0';
  return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

export function formatPctVi(raw: string | null | undefined): string {
  if (raw === null || raw === undefined) return '';
  const s = String(raw).trim();
  if (!s) return '';
  return `${s.replace('.', ',')}%`;
}

export function sumDecimalStrings(values: Array<string | null | undefined>): string {
  let total = 0n;
  for (const v of values) {
    const s = parseDecimalScaled(v);
    if (s !== null) total += s;
  }
  const neg = total < 0n;
  const abs = neg ? -total : total;
  const intPart = abs / SCALE;
  const fracPart = abs % SCALE;
  if (fracPart === 0n) return `${neg ? '-' : ''}${intPart.toString()}`;
  return `${neg ? '-' : ''}${intPart.toString()}.${fracPart.toString().padStart(4, '0').replace(/0+$/, '')}`;
}

/** Safe URL validator (http/https only) to block javascript:/data: href XSS. */
export function safeHttpUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.href;
    }
    return null;
  } catch {
    return null;
  }
}

export function extractHost(url: string | null | undefined): string | null {
  const safe = safeHttpUrl(url);
  if (!safe) return null;
  try {
    return new URL(safe).hostname.replace(/^www\./i, '');
  } catch {
    return null;
  }
}

/** Format VN phone number visually while keeping exact digits for tel:. */
export function formatPhoneVi(phone: string | null | undefined): string {
  if (!phone) return 'Chưa công bố';
  const cleaned = phone.trim();
  if (/^\+84\d{9}$/.test(cleaned)) {
    const d = cleaned.slice(3);
    return `+84 ${d.slice(0, 3)} ${d.slice(3, 6)} ${d.slice(6)}`;
  }
  if (/^\+84\d{10}$/.test(cleaned)) {
    const d = cleaned.slice(3);
    return `+84 ${d.slice(0, 2)} ${d.slice(2, 6)} ${d.slice(6)}`;
  }
  return cleaned;
}

export function safeTelHref(phone: string | null | undefined): string | null {
  if (!phone) return null;
  const digits = phone.replace(/[^\d+]/g, '');
  if (!/^\+?\d{8,15}$/.test(digits)) return null;
  return `tel:${digits}`;
}

/** Format UTC ISO date strictly as dd/MM/yyyy HH:mm (GMT+7); naive SQLite ISO treated as UTC. */
export function formatDateTimeVn(iso: string | null | undefined): string {
  if (!iso) return 'Chưa rõ';
  const trimmed = iso.trim();
  const normalizedIso = /(Z|[+-]\d{2}:?\d{2})$/i.test(trimmed)
    ? trimmed
    : `${trimmed.replace(' ', 'T')}Z`;
  const d = new Date(normalizedIso);
  if (Number.isNaN(d.getTime())) return 'Chưa rõ';
  const parts = new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Ho_Chi_Minh',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? '';
  return `${get('day')}/${get('month')}/${get('year')} ${get('hour')}:${get('minute')}`;
}

export const CITY_LABEL: Record<CityCode, string> = {
  HCM: 'TP.HCM',
  HAN: 'Hà Nội',
  DAD: 'Đà Nẵng',
};

export const ROLE_LABEL_VI: Record<string, string> = {
  distributor: 'Nhà phân phối',
  wholesaler: 'Bán sỉ / Kho',
  manufacturer: 'Nhà sản xuất',
  producer: 'Cơ sở SX',
  retailer: 'Bán lẻ',
};

export const UNIT_LABEL_VI: Record<string, string> = {
  ml: 'ml',
  l: 'lít',
  g: 'g',
  kg: 'kg',
  can: 'lon/can',
  bottle: 'chai',
  jar: 'hũ/lọ',
  pack: 'gói',
  box: 'hộp',
  carton: 'thùng',
  bag: 'túi/bao',
  bunch: 'bó',
  tray: 'khay/vỉ',
  pail: 'xô',
  block: 'khối',
  roll: 'cuộn',
  set: 'bộ',
  pcs: 'cái/sp',
};

export function formatUnitAndSize(offer: Pick<OfferOut, 'unit' | 'net_content_value' | 'net_content_unit'>): string {
  const unitVi = UNIT_LABEL_VI[offer.unit] || offer.unit;
  if (offer.net_content_value !== null && offer.net_content_unit) {
    const valStr = Number.isInteger(offer.net_content_value)
      ? String(offer.net_content_value)
      : String(offer.net_content_value).replace('.', ',');
    return `${unitVi} (${valStr}\u00A0${offer.net_content_unit})`;
  }
  return unitVi;
}

export function getPrimaryDisplayPrice(
  offer: OfferOut,
  preferredBasis?: VatBasis | null,
): { amount: string | null; fieldLabel: string; basis: VatBasis } {
  if (preferredBasis === 'excluded_vat' && offer.unit_price !== null) {
    return { amount: offer.unit_price, fieldLabel: 'unit_price', basis: 'excluded_vat' };
  }
  if (preferredBasis === 'included_vat' && offer.total_price !== null) {
    return {
      amount: offer.total_price,
      fieldLabel: offer.price_vat_basis === 'excluded_vat' ? 'total_price_calc' : 'total_price',
      basis: 'included_vat',
    };
  }
  if (offer.price_vat_basis === 'excluded_vat') {
    return { amount: offer.unit_price ?? offer.source.raw_price, fieldLabel: 'unit_price', basis: 'excluded_vat' };
  }
  if (offer.price_vat_basis === 'included_vat') {
    return { amount: offer.total_price ?? offer.source.raw_price, fieldLabel: 'total_price', basis: 'included_vat' };
  }
  if (offer.price_vat_basis === 'unknown') {
    return { amount: offer.source.raw_price, fieldLabel: 'source.raw_price', basis: 'unknown' };
  }
  return { amount: null, fieldLabel: 'none', basis: 'no_price' };
}

export function formatSupplierDisplayName(name: string | null | undefined, cityCode: CityCode | undefined): string {
  if (!name) return 'Chưa rõ NCC';
  if (!cityCode) return name;
  const redundantSuffix = cityCode === 'HCM' ? /TP\.?\s*HCM|Hồ Chí Minh/i : cityCode === 'HAN' ? /Hà Nội|HAN/i : /Đà Nẵng|DAD/i;
  if (redundantSuffix.test(name)) return name;
  return `${name} (${cityCode})`;
}

export function getVatBasisLabelVi(basis: VatBasis | string): string {
  if (basis === 'excluded_vat') return 'Chưa VAT';
  if (basis === 'included_vat') return 'Đã gồm VAT';
  if (basis === 'unknown') return 'Chưa rõ VAT';
  return 'Liên hệ';
}

export function getVatBadgeMeta(basis: VatBasis, vatRate: number | null): { label: string; tone: string } {
  if (basis === 'excluded_vat') {
    return { label: vatRate !== null ? `Chưa VAT ${vatRate}%` : 'Chưa VAT', tone: 'excl' };
  }
  if (basis === 'included_vat') {
    return { label: vatRate !== null ? `Đã VAT ${vatRate}%` : 'Đã gồm VAT', tone: 'incl' };
  }
  if (basis === 'unknown') {
    return { label: 'Chưa rõ VAT', tone: 'unk' };
  }
  return { label: 'Liên hệ', tone: 'none' };
}

/** Neutral inquiry template — ZERO invented MOQ, discount, or delivery promises. */
export function buildInquiryMessage(offer: OfferOut, supplier: SupplierOut | null): string {
  const parts = [
    `Chào ${supplier?.name || 'anh/chị'},`,
    `Tôi muốn hỏi báo giá hiện hành cho mặt hàng: ${offer.product_name}`,
  ];
  if (offer.brand) parts.push(`Thương hiệu: ${offer.brand}`);
  parts.push(`Quy cách tham khảo: ${formatUnitAndSize(offer)}`);
  if (offer.source.source_sku) parts.push(`Mã SKU nguồn: ${offer.source.source_sku}`);
  if (offer.source.url && safeHttpUrl(offer.source.url)) parts.push(`Link: ${offer.source.url}`);
  parts.push('Xin vui lòng xác nhận tình trạng hàng, đơn giá đã/chưa gồm VAT và điều kiện giao hàng.');
  return parts.join('\n');
}
