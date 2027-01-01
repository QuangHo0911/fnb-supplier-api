import type { DraftMenuRow, MenuMatchResponse } from './types';

export type NumberLocaleMode = 'vi' | 'en';
export type Delimiter = ',' | ';' | '\t';

export interface ParsedTable {
  delimiter: Delimiter;
  headers: string[];
  rows: string[][];
}

export interface ColumnMapping {
  item_name: number;
  current_cogs: number;
  current_qty: number; // -1 if unmapped
  current_unit: number; // -1 if unmapped
  current_supplier: number; // -1 if unmapped
  category_code: number; // -1 if unmapped
}

export function detectDelimiter(text: string): Delimiter {
  const firstLines = text.split(/\r?\n/).filter((l) => l.trim().length > 0).slice(0, 5);
  const sample = firstLines.join('\n');
  const counts: Array<[Delimiter, number]> = [
    ['\t', (sample.match(/\t/g) || []).length],
    [';', (sample.match(/;/g) || []).length],
    [',', (sample.match(/,/g) || []).length],
  ];
  counts.sort((a, b) => b[1] - a[1]);
  return counts[0][1] > 0 ? counts[0][0] : ',';
}

/** RFC 4180 aware CSV/TSV line parser handling quoted fields & escaped quotes. */
export function parseDelimitedText(rawInput: string, forcedDelimiter?: Delimiter): ParsedTable {
  const text = rawInput.replace(/^\uFEFF/, '');
  const trimmedLines = text.split(/\r?\n/);
  const delimiter = forcedDelimiter || detectDelimiter(text);

  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
      continue;
    }
    if (ch === '"' && field.length === 0) {
      inQuotes = true;
      continue;
    }
    if (ch === delimiter) {
      row.push(field.trim());
      field = '';
      continue;
    }
    if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(field.trim());
      field = '';
      if (row.some((cell) => cell.length > 0)) rows.push(row);
      row = [];
      continue;
    }
    field += ch;
  }
  row.push(field.trim());
  if (row.some((cell) => cell.length > 0)) rows.push(row);

  if (rows.length === 0) {
    return { delimiter, headers: [], rows: [] };
  }

  // Detect whether first row looks like a header vs data.
  const firstRow = rows[0];
  const looksLikeHeader =
    trimmedLines.length > 0 &&
    firstRow.some((cell) =>
      /(tên|ten|item|món|mon|nguyên|nguyen|cogs|giá|gia|price|đơn\s*vị|don\s*vi|unit|qty|sl|số\s*lượng|ncc|supplier)/i.test(
        cell,
      ),
    );

  if (looksLikeHeader) {
    const maxCols = Math.max(...rows.map((r) => r.length));
    const headers = Array.from({ length: maxCols }, (_, i) => firstRow[i] || `Cột ${i + 1}`);
    const body = rows.slice(1).map((r) => Array.from({ length: maxCols }, (_, i) => r[i] ?? ''));
    return { delimiter, headers, rows: body };
  }

  const maxCols = Math.max(...rows.map((r) => r.length));
  const headers = Array.from({ length: maxCols }, (_, i) => `Cột ${i + 1}`);
  const body = rows.map((r) => Array.from({ length: maxCols }, (_, i) => r[i] ?? ''));
  return { delimiter, headers, rows: body };
}

export function guessColumnMapping(headers: string[]): ColumnMapping {
  const norm = headers.map((h) => h.toLowerCase().normalize('NFC'));
  const findIdx = (re: RegExp, exclude: number[] = []) =>
    norm.findIndex((h, i) => !exclude.includes(i) && re.test(h));

  const item_name = Math.max(
    0,
    findIdx(/(tên|ten|món|mon|sản phẩm|san pham|nguyên liệu|nguyen lieu|item|name|product)/i),
  );
  const current_cogs = findIdx(/(cogs|giá|gia|cost|price|thành tiền|thanh tien|đơn giá|don gia)/i, [item_name]);
  const current_qty = findIdx(/(^sl$|số lượng|so luong|qty|quantity|định lượng|dinh luong|khối lượng)/i, [
    item_name,
    current_cogs,
  ]);
  const current_unit = findIdx(/(đơn vị|don vi|đvt|dvt|unit|quy cách|quy cach|uom)/i, [
    item_name,
    current_cogs,
    current_qty,
  ]);
  const current_supplier = findIdx(/(ncc|nhà cung cấp|nha cung cap|supplier|vendor|nguồn)/i, [
    item_name,
    current_cogs,
    current_qty,
    current_unit,
  ]);
  const category_code = findIdx(/(danh mục|danh muc|category|nhóm|nhom)/i, [
    item_name,
    current_cogs,
    current_qty,
    current_unit,
    current_supplier,
  ]);

  return {
    item_name,
    current_cogs: current_cogs >= 0 ? current_cogs : Math.min(1, headers.length - 1),
    current_qty,
    current_unit,
    current_supplier,
    category_code,
  };
}

/**
 * Parse localized numeric strings safely without guessing ambiguous "1.234".
 * Returns { value: canonical decimal string | null, ambiguous: boolean, error?: string }
 */
export function parseLocalizedNumber(
  raw: string,
  mode: NumberLocaleMode,
): { value: string | null; ambiguous: boolean; error?: string } {
  let cleaned = raw.trim().replace(/[₫đ₫VNDvnd\s]/g, '');
  if (!cleaned) return { value: null, ambiguous: false, error: 'Trống' };
  if (cleaned.startsWith('-')) return { value: null, ambiguous: false, error: 'Số âm không hợp lệ' };

  const hasDot = cleaned.includes('.');
  const hasComma = cleaned.includes(',');
  let ambiguous = false;

  if (hasDot && hasComma) {
    // Whichever separator appears last is decimal.
    const lastDot = cleaned.lastIndexOf('.');
    const lastComma = cleaned.lastIndexOf(',');
    if (lastComma > lastDot) {
      // VN style: 1.250.000,50
      cleaned = cleaned.replace(/\./g, '').replace(',', '.');
    } else {
      // EN style: 1,250,000.50
      cleaned = cleaned.replace(/,/g, '');
    }
  } else if (hasDot) {
    const parts = cleaned.split('.');
    if (parts.length > 2 && parts.slice(1).every((p) => p.length === 3)) {
      cleaned = parts.join('');
    } else if (parts.length === 2 && parts[1].length === 3) {
      ambiguous = true;
      cleaned = mode === 'vi' ? parts.join('') : cleaned;
    } else if (parts.length > 2) {
      return { value: null, ambiguous: false, error: 'Định dạng số không hợp lệ' };
    }
  } else if (hasComma) {
    const parts = cleaned.split(',');
    if (parts.length > 2 && parts.slice(1).every((p) => p.length === 3)) {
      cleaned = parts.join('');
    } else if (parts.length === 2 && parts[1].length === 3) {
      ambiguous = true;
      cleaned = mode === 'en' ? parts.join('') : cleaned.replace(',', '.');
    } else if (parts.length === 2) {
      cleaned = cleaned.replace(',', '.');
    } else {
      return { value: null, ambiguous: false, error: 'Định dạng số không hợp lệ' };
    }
  }

  if (!/^\d+(?:\.\d+)?$/.test(cleaned)) {
    return { value: null, ambiguous: false, error: 'Không phải số hợp lệ' };
  }
  const numCheck = Number(cleaned);
  if (!Number.isFinite(numCheck) || numCheck <= 0) {
    return { value: null, ambiguous: false, error: 'Phải lớn hơn 0' };
  }
  return { value: cleaned, ambiguous };
}

export interface ValidatedImportRow {
  lineNo: number;
  draft: DraftMenuRow;
  rawCogs: string;
  rawQty: string;
  issues: string[];
  ambiguousNumber: boolean;
  valid: boolean;
}

export function buildValidatedRows(
  parsed: ParsedTable,
  mapping: ColumnMapping,
  localeMode: NumberLocaleMode,
): ValidatedImportRow[] {
  return parsed.rows.map((cells, idx) => {
    const lineNo = idx + 1;
    const itemName = (cells[mapping.item_name] ?? '').trim();
    const rawCogs = (cells[mapping.current_cogs] ?? '').trim();
    const rawQty = mapping.current_qty >= 0 ? (cells[mapping.current_qty] ?? '').trim() : '1';
    const rawUnit = mapping.current_unit >= 0 ? (cells[mapping.current_unit] ?? '').trim() : '';
    const rawSupplier = mapping.current_supplier >= 0 ? (cells[mapping.current_supplier] ?? '').trim() : '';
    const rawCat = mapping.category_code >= 0 ? (cells[mapping.category_code] ?? '').trim() : '';

    const issues: string[] = [];
    if (!itemName) issues.push('Thiếu tên món/nguyên liệu');

    const cogsParsed = parseLocalizedNumber(rawCogs, localeMode);
    if (!cogsParsed.value) issues.push(`Giá COGS: ${cogsParsed.error || 'không hợp lệ'}`);

    let qtyValue = '1';
    let qtyAmbig = false;
    if (rawQty) {
      const qp = parseLocalizedNumber(rawQty, localeMode);
      if (!qp.value) {
        issues.push(`Số lượng: ${qp.error || 'không hợp lệ'}`);
      } else {
        qtyValue = qp.value;
        qtyAmbig = qp.ambiguous;
      }
    }

    return {
      lineNo,
      draft: {
        row_id: `r${lineNo}`,
        item_name: itemName,
        current_cogs: cogsParsed.value ?? rawCogs,
        current_qty: qtyValue,
        current_unit: rawUnit,
        current_supplier: rawSupplier,
        category_code: rawCat,
      },
      rawCogs,
      rawQty: rawQty || '1',
      issues,
      ambiguousNumber: cogsParsed.ambiguous || qtyAmbig,
      valid: issues.length === 0,
    };
  });
}

/** Neutralize spreadsheet formula injection (=, +, -, @, |, TAB, CR) and quote RFC 4180 cells. */
export function csvEscapeCell(value: unknown): string {
  const s = value === null || value === undefined ? '' : String(value);
  const needsFormulaGuard = /^[=+\-@|\t\r]/.test(s) || /^\s+[=+\-@|]/.test(s);
  const guarded = needsFormulaGuard ? `'${s}` : s;
  if (/[",\r\n]/.test(guarded)) {
    return `"${guarded.replace(/"/g, '""')}"`;
  }
  return guarded;
}

const MATCH_STATUS_LABEL_VI: Record<string, string> = {
  cheaper_found: 'Rẻ hơn',
  comparable_only: 'Xem biến thể',
  higher_only: 'Chưa rẻ hơn',
  ambiguous_vat: 'Đối chiếu VAT',
  unit_mismatch: 'Lệch quy cách',
  no_match: 'Chưa khớp',
};

const VAT_BASIS_LABEL_VI: Record<string, string> = {
  excluded_vat: 'Chưa gồm VAT',
  included_vat: 'Đã gồm VAT',
  unknown: 'Chưa rõ VAT',
  no_price: 'Chưa có giá',
};

export function exportMenuMatchCsv(
  resp: MenuMatchResponse,
  selectedOfferByRow: Record<string, string>,
): string {
  const header = [
    'Dòng',
    'Tên món / Nguyên liệu',
    'SL menu',
    'Đơn vị menu',
    'COGS hiện tại (VND)',
    'Cơ sở VAT menu',
    'NCC hiện tại',
    'Trạng thái đối chiếu',
    'SP đề xuất từ API',
    'Thương hiệu',
    'Quy cách NCC',
    'Cơ sở VAT NCC',
    'Thuế suất VAT (%)',
    'Giá chưa VAT (VND)',
    'Giá đã VAT (VND)',
    'Giá gốc nguồn (VND)',
    'Cơ sở giá so sánh',
    'Giá gói dùng so sánh (VND)',
    'Chênh lệch đã kiểm chứng (VND)',
    'Tiết kiệm (%)',
    'Tên NCC liên hệ',
    'Khu vực',
    'SĐT chính',
    'SĐT phụ',
    'Địa chỉ',
    'Link nguồn gốc',
    'Lý do / Lưu ý kiểm chứng',
  ];

  const lines = [header.map(csvEscapeCell).join(',')];

  for (const row of resp.results) {
    const pickedId = selectedOfferByRow[row.row_id];
    const cand =
      (pickedId ? row.candidates.find((c) => c.offer.offer_id === pickedId) : null) || row.best_candidate;
    const ev = cand?.match_eval;
    const status = ev?.status ?? row.match_status;
    const saving = status === 'cheaper_found' ? ev?.saving_amount ?? '' : '';
    const pct = status === 'cheaper_found' ? ev?.saving_pct ?? '' : '';
    const comparedPrice =
      cand && ev?.compared_basis === 'excluded_vat'
        ? cand.offer.unit_price ?? ''
        : cand && ev?.compared_basis === 'included_vat'
          ? cand.offer.total_price ?? ''
          : '';
    const sizeText = cand
      ? cand.offer.net_content_value !== null && cand.offer.net_content_unit
        ? `${cand.offer.unit} (${cand.offer.net_content_value} ${cand.offer.net_content_unit})`
        : cand.offer.unit
      : '';

    const cells = [
      row.row_id,
      row.item_name,
      row.current_qty ?? '',
      row.current_unit ?? '',
      row.current_cogs ?? '',
      VAT_BASIS_LABEL_VI[resp.menu_vat_basis] ?? resp.menu_vat_basis,
      row.current_supplier ?? '',
      MATCH_STATUS_LABEL_VI[status] ?? status,
      cand?.offer.product_name ?? '',
      cand?.offer.brand ?? '',
      sizeText,
      cand ? (VAT_BASIS_LABEL_VI[cand.offer.price_vat_basis] ?? cand.offer.price_vat_basis) : '',
      cand?.offer.vat_rate ?? '',
      cand?.offer.unit_price ?? '',
      cand?.offer.total_price ?? '',
      cand?.offer.source.raw_price ?? '',
      ev?.compared_basis ? (VAT_BASIS_LABEL_VI[ev.compared_basis] ?? ev.compared_basis) : '',
      comparedPrice,
      saving,
      pct,
      cand?.supplier?.name ?? '',
      cand?.supplier?.city_code ?? '',
      cand?.supplier?.phone ?? '',
      cand?.supplier?.secondary_phones?.join(' | ') ?? '',
      cand?.supplier?.address ?? '',
      cand?.offer.source.url ?? '',
      ev?.reason_vi ?? row.reason_vi ?? '',
    ];
    lines.push(cells.map(csvEscapeCell).join(','));
  }

  return '\uFEFF' + lines.join('\r\n');
}
