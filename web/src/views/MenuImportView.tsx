import { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Download,
  FileSpreadsheet,
  Phone,
  Plus,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { buildMenuPayloadItems, postMenuMatch } from '../lib/api';
import {
  type ColumnMapping,
  type Delimiter,
  type NumberLocaleMode,
  buildValidatedRows,
  exportMenuMatchCsv,
  guessColumnMapping,
  parseDelimitedText,
  parseLocalizedNumber,
} from '../lib/csv';
import {
  CITY_LABEL,
  formatPctVi,
  formatPhoneVi,
  formatSupplierDisplayName,
  formatUnitAndSize,
  formatVndExact,
  getPrimaryDisplayPrice,
  safeTelHref,
  sumDecimalStrings,
} from '../lib/format';
import type {
  CityFilter,
  DraftMenuRow,
  LookupItem,
  MatchStatus,
  MenuCandidateItem,
  MenuMatchResponse,
  MenuMatchRowResult,
  MenuVatBasis,
} from '../lib/types';
import { ProductThumb } from '../components/ProductThumb';
import { EmptyState, ErrorState } from '../components/StateViews';
import { VatBadge } from '../components/VatBadge';

interface Props {
  cityCode: CityFilter;
  onCityChange: (city: CityFilter) => void;
  onJumpLookup: (query: string) => void;
  onInspectOffer: (item: LookupItem) => void;
  onNotify: (message: string) => void;
}

type WizardStep = 1 | 2 | 3;
type InputMode = 'manual' | 'paste' | 'upload';

const STATUS_META: Record<MatchStatus, { label: string; badgeClass: string }> = {
  cheaper_found: { label: 'Rẻ hơn', badgeClass: 'badge-excl' },
  comparable_only: { label: 'Xem biến thể', badgeClass: 'badge-neutral' },
  higher_only: { label: 'Chưa rẻ hơn', badgeClass: 'badge-danger' },
  ambiguous_vat: { label: 'Đối chiếu VAT', badgeClass: 'badge-unk' },
  unit_mismatch: { label: 'Lệch quy cách', badgeClass: 'badge-unk' },
  no_match: { label: 'Chưa khớp', badgeClass: 'badge-none' },
};

const FORMAT_DEMO_CSV = [
  'Tên nguyên liệu,Số lượng,Đơn vị,COGS hiện tại,NCC hiện tại',
  'Bơ lạt Anchor,1,kg,520000,Chưa ghi rõ',
  'Syrup Monin,700,ml,260000,Chưa ghi rõ',
  'Dầu ăn Simply,1,kg,75000,Chưa ghi rõ',
  'Oatside,1,l,80000,Chưa ghi rõ',
].join('\n');

const UNIT_OPTIONS = ['kg', 'g', 'l', 'ml', 'box', 'pack', 'bottle', 'can', 'carton', 'bag', 'pcs', 'jar', 'pail', 'tray', 'roll', 'set'];

function newEmptyRow(index: number): DraftMenuRow {
  return {
    row_id: `r${Date.now()}_${index}`,
    item_name: '',
    current_cogs: '',
    current_qty: '1',
    current_unit: 'kg',
    current_supplier: '',
    category_code: '',
  };
}

export function MenuImportView({
  cityCode,
  onCityChange,
  onJumpLookup,
  onInspectOffer,
  onNotify,
}: Props) {
  const [step, setStep] = useState<WizardStep>(1);
  const [inputMode, setInputMode] = useState<InputMode>('manual');
  const [isSampleLoaded, setIsSampleLoaded] = useState(false);

  // Manual draft rows
  const [manualRows, setManualRows] = useState<DraftMenuRow[]>([newEmptyRow(1)]);

  // Paste / upload state
  const [rawText, setRawText] = useState('');
  const [delimiter, setDelimiter] = useState<Delimiter | undefined>(undefined);
  const [parseError, setParseError] = useState<string | null>(null);
  const [uploadedName, setUploadedName] = useState<string | null>(null);
  const [localeMode, setLocaleMode] = useState<NumberLocaleMode>('vi');
  const [skipInvalid, setSkipInvalid] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);

  // Parsed table & mapping (for paste/upload)
  const parsedTable = useMemo(() => {
    if (!rawText.trim()) return null;
    return parseDelimitedText(rawText, delimiter);
  }, [rawText, delimiter]);

  const [mapping, setMapping] = useState<ColumnMapping>({
    item_name: 0,
    current_cogs: 1,
    current_qty: -1,
    current_unit: -1,
    current_supplier: -1,
    category_code: -1,
  });

  // Match context
  const [menuVatBasis, setMenuVatBasis] = useState<MenuVatBasis>('excluded_vat');
  const [approvedOnly, setApprovedOnly] = useState(true);
  const [includeAlcohol, setIncludeAlcohol] = useState(false);

  // Results state
  const [matching, setMatching] = useState(false);
  const [matchError, setMatchError] = useState<string | null>(null);
  const [matchResult, setMatchResult] = useState<MenuMatchResponse | null>(null);
  const [statusFilter, setStatusFilter] = useState<MatchStatus | 'ALL'>('ALL');
  const [selectedOfferByRow, setSelectedOfferByRow] = useState<Record<string, string>>({});
  const [pickerRow, setPickerRow] = useState<MenuMatchRowResult | null>(null);

  const loadParsedAndAdvance = (text: string, sourceLabel: string | null, sampleFlag: boolean) => {
    const parsed = parseDelimitedText(text);
    if (parsed.rows.length === 0) {
      setParseError('Không đọc được dòng dữ liệu nào. Kiểm tra tệp có ít nhất 1 dòng tên món và giá COGS.');
      return;
    }
    if (parsed.rows.length > 200) {
      setParseError(`Tệp có ${parsed.rows.length} dòng — bản MVP xử lý tối đa 200 dòng mỗi lượt. Vui lòng tách file nhỏ hơn.`);
      return;
    }
    setParseError(null);
    setRawText(text);
    setDelimiter(parsed.delimiter);
    setUploadedName(sourceLabel);
    setMapping(guessColumnMapping(parsed.headers));
    setIsSampleLoaded(sampleFlag);
    setStep(2);
  };

  const handleFileChange = (file: File | undefined) => {
    if (!file) return;
    setParseError(null);
    if (file.size > 2 * 1024 * 1024) {
      setParseError('Tệp vượt quá giới hạn 2 MB. Vui lòng chỉ tải tệp .csv hoặc .tsv danh sách menu.');
      return;
    }
    if (!/\.(csv|tsv|txt)$/i.test(file.name)) {
      setParseError('Chỉ hỗ trợ định dạng .csv, .tsv hoặc .txt (UTF-8). Với Excel .xlsx, hãy chọn Save As → CSV UTF-8.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const content = typeof reader.result === 'string' ? reader.result : '';
      if (content.includes('\u0000')) {
        setParseError('Tệp có vẻ là tệp nhị phân không hợp lệ. Vui lòng xuất CSV UTF-8.');
        return;
      }
      loadParsedAndAdvance(content, file.name, false);
    };
    reader.onerror = () => setParseError('Không đọc được tệp trên thiết bị.');
    reader.readAsText(file, 'utf-8');
  };

  const validatedImportRows = useMemo(() => {
    if (inputMode === 'manual') {
      return manualRows.map((row, idx) => {
        const issues: string[] = [];
        if (!row.item_name.trim()) issues.push('Thiếu tên món');
        const cogsParsed = parseLocalizedNumber(row.current_cogs, localeMode);
        if (!cogsParsed.value) issues.push(`COGS: ${cogsParsed.error || 'không hợp lệ'}`);
        const qtyParsed = row.current_qty.trim()
          ? parseLocalizedNumber(row.current_qty, localeMode)
          : { value: '1', ambiguous: false };
        if (!qtyParsed.value) issues.push(`SL: ${qtyParsed.error || 'không hợp lệ'}`);
        return {
          lineNo: idx + 1,
          draft: {
            ...row,
            row_id: `r${idx + 1}`,
            current_cogs: cogsParsed.value ?? row.current_cogs,
            current_qty: qtyParsed.value ?? '1',
          },
          rawCogs: row.current_cogs,
          rawQty: row.current_qty,
          issues,
          ambiguousNumber: cogsParsed.ambiguous || qtyParsed.ambiguous,
          valid: issues.length === 0,
        };
      });
    }
    if (!parsedTable) return [];
    return buildValidatedRows(parsedTable, mapping, localeMode);
  }, [inputMode, manualRows, parsedTable, mapping, localeMode]);

  const validDraftRows = validatedImportRows.filter((r) => r.valid).map((r) => r.draft);
  const invalidCount = validatedImportRows.length - validDraftRows.length;
  const ambiguousNumCount = validatedImportRows.filter((r) => r.ambiguousNumber).length;

  const runMenuMatch = async () => {
    if (validDraftRows.length === 0) {
      setMatchError('Không có dòng hợp lệ nào để đối chiếu. Hãy kiểm tra lại tên món và giá COGS.');
      return;
    }
    if (!skipInvalid && invalidCount > 0) {
      setMatchError(`Còn ${invalidCount} dòng lỗi. Hãy sửa lỗi hoặc bật "Bỏ qua dòng lỗi khi đối chiếu".`);
      return;
    }
    setMatching(true);
    setMatchError(null);
    setStep(3);
    try {
      const resp = await postMenuMatch({
        city_code: cityCode,
        menu_vat_basis: menuVatBasis,
        approved_only: approvedOnly,
        include_alcohol: includeAlcohol,
        items: buildMenuPayloadItems(validDraftRows),
      });
      setMatchResult(resp);
      setSelectedOfferByRow({});
      setStatusFilter('ALL');
    } catch (err) {
      setMatchError((err as Error).message);
    } finally {
      setMatching(false);
    }
  };

  // Live exact BigInt recalculation when user picks an alternative offer
  const liveSummary = useMemo(() => {
    if (!matchResult) return null;
    const counts: Record<MatchStatus, number> = {
      cheaper_found: 0,
      comparable_only: 0,
      higher_only: 0,
      ambiguous_vat: 0,
      unit_mismatch: 0,
      no_match: 0,
    };
    const savingStrings: string[] = [];
    for (const row of matchResult.results) {
      const pickedId = selectedOfferByRow[row.row_id];
      const activeCand =
        (pickedId ? row.candidates.find((c) => c.offer.offer_id === pickedId) : null) ||
        row.best_candidate;
      const st = activeCand ? activeCand.match_eval.status : row.match_status;
      counts[st] += 1;
      if (st === 'cheaper_found' && activeCand?.match_eval.saving_amount) {
        savingStrings.push(activeCand.match_eval.saving_amount);
      }
    }
    return {
      ...counts,
      total_rows: matchResult.results.length,
      verified_total_saving: sumDecimalStrings(savingStrings),
      unverified_count:
        counts.ambiguous_vat + counts.unit_mismatch + counts.comparable_only,
    };
  }, [matchResult, selectedOfferByRow]);

  const handleExportCsv = () => {
    if (!matchResult) return;
    const csv = exportMenuMatchCsv(matchResult, selectedOfferByRow);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `doi-chieu-menu-cogs-${matchResult.city_code}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    onNotify('Đã xuất tệp CSV đối chiếu (UTF-8)');
  };

  const filteredResults = useMemo(() => {
    if (!matchResult) return [];
    if (statusFilter === 'ALL') return matchResult.results;
    return matchResult.results.filter((row) => {
      const pickedId = selectedOfferByRow[row.row_id];
      const cand =
        (pickedId ? row.candidates.find((c) => c.offer.offer_id === pickedId) : null) ||
        row.best_candidate;
      const st = cand ? cand.match_eval.status : row.match_status;
      return st === statusFilter;
    });
  }, [matchResult, statusFilter, selectedOfferByRow]);

  return (
    <div className="page-stack">
      {/* Stepper (3 clean screens — Xuất CSV lives as primary action in Step 3) */}
      <div className="stepper" role="tablist" aria-label="Các bước đối chiếu Menu COGS">
        <button
          type="button"
          className={`step-btn${step === 1 ? ' active' : step > 1 ? ' done' : ''}`}
          onClick={() => setStep(1)}
        >
          <span className="step-num">1</span>
          <span className="step-label">Nhập</span>
        </button>
        <button
          type="button"
          className={`step-btn${step === 2 ? ' active' : step > 2 ? ' done' : ''}`}
          onClick={() => {
            if (inputMode === 'manual' || parsedTable) setStep(2);
          }}
        >
          <span className="step-num">2</span>
          <span className="step-label">Cột &amp; VAT</span>
        </button>
        <button
          type="button"
          className={`step-btn${step === 3 ? ' active' : ''}`}
          onClick={() => {
            if (matchResult || matching || matchError) setStep(3);
          }}
        >
          <span className="step-num">3</span>
          <span className="step-label">Kết quả</span>
        </button>
      </div>

      {isSampleLoaded && (
        <div className="alert-banner alert-caution">
          <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            <strong>Ví dụ định dạng thử nghiệm:</strong> Các dòng COGS này chỉ minh họa cách nhập bảng — không phải số liệu khách hàng thật. Hãy thay bằng item &amp; COGS thật của quán trước khi chốt đặt hàng.
          </span>
        </div>
      )}

      {/* ==================== STEP 1: INPUT ==================== */}
      {step === 1 && (
        <section className="panel page-stack">
          <div>
            <h1 style={{ fontSize: 18, marginBottom: 4 }}>Nhập / Import menu &amp; giá COGS</h1>
            <p className="helper-note">
              So sánh từng nguyên liệu với toàn bộ kho chào giá API tại{' '}
              <strong>{cityCode === 'ALL' ? '3 vùng' : CITY_LABEL[cityCode]}</strong>. Dữ liệu menu chỉ dùng cho phiên đối chiếu này.
            </p>
          </div>

          <div className="segment-tabs" role="tablist">
            <button
              type="button"
              className={`segment-tab${inputMode === 'manual' ? ' active' : ''}`}
              onClick={() => {
                setInputMode('manual');
                setParseError(null);
              }}
            >
              Nhập tay
            </button>
            <button
              type="button"
              className={`segment-tab${inputMode === 'paste' ? ' active' : ''}`}
              onClick={() => {
                setInputMode('paste');
                setParseError(null);
              }}
            >
              Dán CSV
            </button>
            <button
              type="button"
              className={`segment-tab${inputMode === 'upload' ? ' active' : ''}`}
              onClick={() => {
                setInputMode('upload');
                setParseError(null);
              }}
            >
              Tải .csv
            </button>
          </div>

          {parseError && (
            <div className="alert-banner alert-danger" role="alert">
              <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <span>{parseError}</span>
            </div>
          )}

          {inputMode === 'manual' && (
            <div className="page-stack">
              {manualRows.map((row, idx) => (
                <div key={row.row_id} className="manual-row-card">
                  <label className="field-label">
                    Tên nguyên liệu #{idx + 1} *
                    <input
                      type="text"
                      className="input-control"
                      placeholder="vd: Bơ lạt Anchor, Syrup Monin dâu..."
                      value={row.item_name}
                      onChange={(e) => {
                        const next = [...manualRows];
                        next[idx] = { ...row, item_name: e.target.value };
                        setManualRows(next);
                      }}
                    />
                  </label>
                  <div className="manual-row-nums">
                    <label className="field-label">
                      COGS (VND) *
                      <input
                        type="text"
                        inputMode="decimal"
                        className="input-control tabular"
                        placeholder="vd: 520000"
                        value={row.current_cogs}
                        onChange={(e) => {
                          const next = [...manualRows];
                          next[idx] = { ...row, current_cogs: e.target.value };
                          setManualRows(next);
                        }}
                      />
                    </label>
                    <label className="field-label">
                      SL
                      <input
                        type="text"
                        inputMode="decimal"
                        className="input-control tabular"
                        value={row.current_qty}
                        onChange={(e) => {
                          const next = [...manualRows];
                          next[idx] = { ...row, current_qty: e.target.value };
                          setManualRows(next);
                        }}
                      />
                    </label>
                    <label className="field-label">
                      Đơn vị
                      <select
                        className="select-control"
                        value={row.current_unit}
                        onChange={(e) => {
                          const next = [...manualRows];
                          next[idx] = { ...row, current_unit: e.target.value };
                          setManualRows(next);
                        }}
                      >
                        {UNIT_OPTIONS.map((u) => (
                          <option key={u} value={u}>
                            {u}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="manual-sup-del">
                    <label className="field-label">
                      NCC hiện tại (tùy chọn)
                      <input
                        type="text"
                        className="input-control"
                        placeholder="Tên NCC đang mua"
                        value={row.current_supplier}
                        onChange={(e) => {
                          const next = [...manualRows];
                          next[idx] = { ...row, current_supplier: e.target.value };
                          setManualRows(next);
                        }}
                      />
                    </label>
                    <button
                      type="button"
                      className="btn btn-icon btn-subtle"
                      aria-label={`Xóa dòng ${idx + 1}`}
                      disabled={manualRows.length === 1}
                      onClick={() => setManualRows(manualRows.filter((_, i) => i !== idx))}
                    >
                      <Trash2 size={16} aria-hidden="true" />
                    </button>
                  </div>
                </div>
              ))}

              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setManualRows((r) => [...r, newEmptyRow(r.length + 1)])}
                  >
                    <Plus size={15} aria-hidden="true" />
                    Thêm dòng
                  </button>
                  <button
                    type="button"
                    className="btn btn-subtle"
                    onClick={() => {
                      setIsSampleLoaded(true);
                      setManualRows([
                        { row_id: 'd1', item_name: 'Bơ lạt Anchor', current_cogs: '520000', current_qty: '1', current_unit: 'kg', current_supplier: '', category_code: '' },
                        { row_id: 'd2', item_name: 'Syrup Monin', current_cogs: '260000', current_qty: '700', current_unit: 'ml', current_supplier: '', category_code: '' },
                        { row_id: 'd3', item_name: 'Dầu ăn Simply', current_cogs: '75000', current_qty: '1', current_unit: 'kg', current_supplier: '', category_code: '' },
                        { row_id: 'd4', item_name: 'Oatside', current_cogs: '80000', current_qty: '1', current_unit: 'l', current_supplier: '', category_code: '' },
                      ]);
                    }}
                  >
                    Ví dụ định dạng
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary cta-full-mobile"
                    style={{ marginLeft: 'auto' }}
                    onClick={() => setStep(2)}
                  >
                    Tiếp: Cột &amp; VAT
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>
                </div>
                <div className="helper-note">
                  Ví dụ định dạng — tự nhập số liệu thật của quán trước khi đối chiếu chính thức.
                </div>
              </div>
            </div>
          )}

          {inputMode === 'paste' && (
            <div className="page-stack">
              <label className="field-label">
                Dán bảng từ Excel, Google Sheets hoặc CSV (dấu phẩy, chấm phẩy hoặc tab)
                <textarea
                  className="textarea-control"
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder={`Tên nguyên liệu,Số lượng,Đơn vị,COGS hiện tại\nBơ lạt Anchor,1,kg,520000\nSyrup Monin,700,ml,260000`}
                />
              </label>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between' }}>
                  <button
                    type="button"
                    className="btn btn-subtle"
                    onClick={() => loadParsedAndAdvance(FORMAT_DEMO_CSV, null, true)}
                  >
                    Ví dụ CSV định dạng
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary cta-full-mobile"
                    onClick={() => loadParsedAndAdvance(rawText, null, false)}
                  >
                    Phân tích bảng
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>
                </div>
                <div className="helper-note">
                  Ví dụ định dạng — tự nhập số liệu thật của quán trước khi đối chiếu chính thức.
                </div>
              </div>
            </div>
          )}

          {inputMode === 'upload' && (
            <div className="page-stack">
              <div className="dropzone">
                <FileSpreadsheet size={28} color="var(--brand)" aria-hidden="true" />
                <div style={{ fontWeight: 700 }}>Chọn tệp .csv hoặc .tsv (UTF-8, tối đa 2 MB)</div>
                <p className="helper-note">
                  Nếu dùng Excel (.xlsx), lưu lại dưới dạng <strong>CSV UTF-8</strong> rồi tải lên đây.
                </p>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".csv,.tsv,.txt,text/csv,text/tab-separated-values"
                  className="sr-only"
                  aria-label="Chọn tệp menu CSV"
                  onChange={(e) => handleFileChange(e.target.files?.[0])}
                />
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => fileRef.current?.click()}
                >
                  <Upload size={15} aria-hidden="true" />
                  Chọn tệp từ máy
                </button>
                {uploadedName && (
                  <span className="badge badge-neutral">{uploadedName}</span>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {/* ==================== STEP 2: MAPPING & CONTEXT ==================== */}
      {step === 2 && (
        <section className="panel page-stack">
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8 }}>
            <div>
              <h2 style={{ fontSize: 17 }}>Kiểm tra cột &amp; cơ sở thuế VAT trước khi đối chiếu</h2>
              <p className="helper-note">
                Chỉ tính số tiền tiết kiệm khi cùng hệ đo quy cách (kg↔g, l↔ml) và tương thích cơ sở VAT.
              </p>
            </div>
            <button type="button" className="btn btn-subtle btn-sm" onClick={() => setStep(1)}>
              Sửa đầu vào
            </button>
          </div>

          {inputMode !== 'manual' && parsedTable && (
            <>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                <label className="field-label" style={{ minWidth: 160 }}>
                  Dấu phân cách
                  <select
                    className="select-control"
                    value={delimiter ?? parsedTable.delimiter}
                    onChange={(e) => setDelimiter(e.target.value as Delimiter)}
                  >
                    <option value=",">Dấu phẩy (,)</option>
                    <option value=";">Dấu chấm phẩy (;)</option>
                    <option value={'\t'}>Tab (Excel/Sheets)</option>
                  </select>
                </label>

                <label className="field-label" style={{ minWidth: 210 }}>
                  Định dạng số tiền
                  <select
                    className="select-control"
                    value={localeMode}
                    onChange={(e) => setLocaleMode(e.target.value as NumberLocaleMode)}
                  >
                    <option value="vi">Việt Nam (1.250.000 hoặc 1,5)</option>
                    <option value="en">Quốc tế (1,250,000 hoặc 1.5)</option>
                  </select>
                </label>
              </div>

              <div className="mapping-grid">
                {(
                  [
                    ['item_name', 'Tên món / NL *', false],
                    ['current_cogs', 'Giá COGS *', false],
                    ['current_qty', 'Số lượng', true],
                    ['current_unit', 'Đơn vị', true],
                    ['current_supplier', 'NCC hiện tại', true],
                    ['category_code', 'Mã danh mục', true],
                  ] as Array<[keyof ColumnMapping, string, boolean]>
                ).map(([key, label, optional]) => (
                  <label key={key} className="field-label">
                    {label}
                    <select
                      className="select-control"
                      value={mapping[key]}
                      onChange={(e) =>
                        setMapping((m) => ({ ...m, [key]: Number(e.target.value) }))
                      }
                    >
                      {optional && <option value={-1}>— Không dùng —</option>}
                      {parsedTable.headers.map((h, i) => (
                        <option key={`${key}_${i}`} value={i}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            </>
          )}

          {/* Comparison Context */}
          <div className="context-bar">
            <label className="field-label">
              Khu vực mua hàng
              <select
                className="select-control"
                value={cityCode}
                onChange={(e) => onCityChange(e.target.value as CityFilter)}
              >
                <option value="HCM">TP.HCM (HCM)</option>
                <option value="HAN">Hà Nội (HAN)</option>
                <option value="DAD">Đà Nẵng (DAD)</option>
                <option value="ALL">Tất cả 3 vùng</option>
              </select>
            </label>

            <label className="field-label">
              Cơ sở VAT của giá COGS hiện tại
              <select
                className="select-control"
                value={menuVatBasis}
                onChange={(e) => setMenuVatBasis(e.target.value as MenuVatBasis)}
              >
                <option value="excluded_vat">Chưa gồm VAT</option>
                <option value="included_vat">Đã gồm VAT</option>
                <option value="unknown">Chưa rõ (chỉ tìm gợi ý, không tính %)</option>
              </select>
            </label>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, justifyContent: 'center' }}>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={approvedOnly}
                  onChange={(e) => setApprovedOnly(e.target.checked)}
                />
                <span>Chỉ danh mục đã duyệt</span>
              </label>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={includeAlcohol}
                  onChange={(e) => setIncludeAlcohol(e.target.checked)}
                />
                <span>Gồm Rượu &amp; đồ có cồn</span>
              </label>
            </div>
          </div>

          {ambiguousNumCount > 0 && (
            <div className="alert-banner alert-caution">
              <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <span>
                Có <strong>{ambiguousNumCount}</strong> dòng có dấu phân cách số có thể hiểu hai cách (vd: <code>1.234</code>). Kiểm tra cột <em>Giá đã đọc</em> bên dưới hoặc đổi <em>Định dạng số tiền</em>.
              </span>
            </div>
          )}

          {invalidCount > 0 && (
            <div className="alert-banner alert-caution" style={{ justifyContent: 'space-between', flexWrap: 'wrap', alignItems: 'center' }}>
              <span>
                Phát hiện <strong>{invalidCount}</strong> dòng lỗi / thiếu dữ liệu trong {validatedImportRows.length} dòng.
              </span>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={skipInvalid}
                  onChange={(e) => setSkipInvalid(e.target.checked)}
                />
                <span>Bỏ qua dòng lỗi khi đối chiếu</span>
              </label>
            </div>
          )}

          {/* Validation preview: stacked cards on mobile (always shows parsed price!), table on tablet/desktop */}
          <div className="only-mobile-preview">
            {validatedImportRows.map((vr) => (
              <div key={vr.lineNo} className="alt-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <span style={{ fontWeight: 700, fontSize: 13.5, overflowWrap: 'anywhere' }}>
                    #{vr.lineNo} · {vr.draft.item_name || '(trống)'}
                  </span>
                  {vr.valid ? (
                    vr.ambiguousNumber ? (
                      <span className="badge badge-unk">Xem lại số</span>
                    ) : (
                      <span className="badge badge-excl">Hợp lệ</span>
                    )
                  ) : (
                    <span className="badge badge-danger">{vr.issues[0]}</span>
                  )}
                </div>
                <div className="helper-note tabular">
                  SL: {vr.draft.current_qty} {vr.draft.current_unit || '—'} · Nhập: {vr.rawCogs || '—'} →{' '}
                  <strong style={{ color: 'var(--ink-primary)' }}>
                    Đã đọc: {vr.valid ? formatVndExact(vr.draft.current_cogs) : 'Lỗi'}
                  </strong>
                </div>
              </div>
            ))}
          </div>
          <div className="table-wrap only-desktop-preview">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Tên món / Nguyên liệu</th>
                  <th className="num">SL</th>
                  <th>Đơn vị</th>
                  <th className="num">Giá gốc nhập</th>
                  <th className="num">Giá đã đọc</th>
                  <th>Kiểm tra</th>
                </tr>
              </thead>
              <tbody>
                {validatedImportRows.map((vr) => (
                  <tr key={vr.lineNo}>
                    <td className="tabular">{vr.lineNo}</td>
                    <td>{vr.draft.item_name || <span className="helper-note">(trống)</span>}</td>
                    <td className="num">{vr.draft.current_qty}</td>
                    <td>{vr.draft.current_unit || '—'}</td>
                    <td className="num">{vr.rawCogs || '—'}</td>
                    <td className="num" style={{ fontWeight: 600 }}>
                      {vr.valid ? formatVndExact(vr.draft.current_cogs) : '—'}
                    </td>
                    <td>
                      {vr.valid ? (
                        vr.ambiguousNumber ? (
                          <span className="badge badge-unk">Xem lại số</span>
                        ) : (
                          <span className="badge badge-excl">Hợp lệ</span>
                        )
                      ) : (
                        <span className="badge badge-danger" title={vr.issues.join('; ')}>
                          {vr.issues[0]}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'flex-end' }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={validDraftRows.length === 0 || (!skipInvalid && invalidCount > 0)}
              onClick={runMenuMatch}
            >
              <Search size={15} aria-hidden="true" />
              Đối chiếu {validDraftRows.length} dòng
            </button>
          </div>
        </section>
      )}

      {/* ==================== STEP 3: RESULTS ==================== */}
      {step === 3 && (
        <div className="page-stack">
          {matching ? (
            <div className="panel page-stack" aria-busy="true">
              <h2 style={{ fontSize: 16 }}>Đang đối chiếu với toàn bộ kho dữ liệu API...</h2>
              <div className="skeleton-line" style={{ width: '90%' }} />
              <div className="skeleton-line" style={{ width: '70%' }} />
              <div className="skeleton-line" style={{ width: '100%', height: 64 }} />
            </div>
          ) : matchError ? (
            <ErrorState
              title="Không đối chiếu được bảng menu"
              message={matchError}
              onRetry={runMenuMatch}
            />
          ) : !matchResult || !liveSummary ? (
            <EmptyState
              kind="inbox"
              title="Chưa có kết quả đối chiếu"
              description="Nhập ít nhất 1 nguyên liệu kèm giá COGS để tìm đề xuất rẻ hơn từ các nhà cung cấp thật."
              actions={
                <button type="button" className="btn btn-primary" onClick={() => setStep(1)}>
                  Quay lại nhập menu
                </button>
              }
            />
          ) : (
            <>
              {/* Summary KPIs */}
              <div className="summary-kpi-grid">
                <div className="kpi-card highlight">
                  <span className="kpi-label">Tổng tiết kiệm đã kiểm chứng</span>
                  <span className="kpi-val">{formatVndExact(liveSummary.verified_total_saving)}</span>
                  <span className="helper-note">Chỉ cộng dòng cùng VAT &amp; quy cách</span>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Tìm thấy rẻ hơn</span>
                  <span className="kpi-val" style={{ color: 'var(--brand)' }}>
                    {liveSummary.cheaper_found} / {liveSummary.total_rows}
                  </span>
                  <span className="helper-note">Đủ điều kiện thay thế</span>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Cần đối chiếu tay</span>
                  <span className="kpi-val" style={{ color: 'var(--vat-unk-fg)' }}>
                    {liveSummary.unverified_count}
                  </span>
                  <span className="helper-note">
                    {liveSummary.ambiguous_vat} VAT · {liveSummary.unit_mismatch} quy cách · {liveSummary.comparable_only} biến thể
                  </span>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Chưa rẻ hơn / Không khớp</span>
                  <span className="kpi-val">
                    {liveSummary.higher_only + liveSummary.no_match}
                  </span>
                  <span className="helper-note">
                    {liveSummary.higher_only} đắt hơn · {liveSummary.no_match} không thấy
                  </span>
                </div>
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between', alignItems: 'center' }}>
                <div className="chip-strip">
                  {(
                    [
                      ['ALL', `Tất cả (${liveSummary.total_rows})`],
                      ['cheaper_found', `Rẻ hơn (${liveSummary.cheaper_found})`],
                      ['ambiguous_vat', `Đối chiếu VAT (${liveSummary.ambiguous_vat})`],
                      ['unit_mismatch', `Lệch quy cách (${liveSummary.unit_mismatch})`],
                      ['comparable_only', `Xem biến thể (${liveSummary.comparable_only})`],
                      ['higher_only', `Chưa rẻ hơn (${liveSummary.higher_only})`],
                      ['no_match', `Chưa khớp (${liveSummary.no_match})`],
                    ] as Array<[MatchStatus | 'ALL', string]>
                  ).map(([val, lbl]) => (
                    <button
                      key={val}
                      type="button"
                      className={`chip-btn${statusFilter === val ? ' active' : ''}`}
                      onClick={() => setStatusFilter(val)}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                <div style={{ display: 'flex', gap: 8 }}>
                  <button type="button" className="btn btn-sm" onClick={() => setStep(2)}>
                    Chỉnh bộ lọc
                  </button>
                  <button type="button" className="btn btn-primary btn-sm" onClick={handleExportCsv}>
                    <Download size={14} aria-hidden="true" />
                    Xuất CSV
                  </button>
                </div>
              </div>

              {filteredResults.length === 0 ? (
                <EmptyState
                  kind="search"
                  title="Không có dòng nào ở trạng thái này"
                  description="Chọn chip Tất cả để xem toàn bộ kết quả đối chiếu."
                  actions={
                    <button type="button" className="btn" onClick={() => setStatusFilter('ALL')}>
                      Xem tất cả
                    </button>
                  }
                />
              ) : (
                <div className="page-stack">
                  {filteredResults.map((row) => {
                    const pickedId = selectedOfferByRow[row.row_id];
                    const cand: MenuCandidateItem | null =
                      (pickedId ? row.candidates.find((c) => c.offer.offer_id === pickedId) : null) ||
                      row.best_candidate;
                    const ev = cand?.match_eval;
                    const status = ev ? ev.status : row.match_status;
                    const meta = STATUS_META[status];
                    const offerPrice = cand ? getPrimaryDisplayPrice(cand.offer) : null;
                    const telHref = safeTelHref(cand?.supplier?.phone);

                    return (
                      <article key={row.row_id} className="menu-result-card">
                        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                          <div>
                            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
                              <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                              <strong style={{ fontSize: 15 }}>{row.item_name}</strong>
                            </div>
                            <div className="helper-note tabular" style={{ marginTop: 3 }}>
                              Menu: {row.current_qty} {row.current_unit || '(chưa ghi đv)'} · COGS{' '}
                              <strong>{formatVndExact(row.current_cogs)}</strong> ·{' '}
                              {matchResult.menu_vat_basis === 'excluded_vat'
                                ? 'Chưa VAT'
                                : matchResult.menu_vat_basis === 'included_vat'
                                  ? 'Đã VAT'
                                  : 'Chưa rõ VAT'}
                              {row.current_supplier ? ` · Đang mua: ${row.current_supplier}` : ''}
                            </div>
                          </div>

                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                            {row.candidates.length > 0 && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => setPickerRow(row)}
                              >
                                Đổi NCC ({row.candidates.length})
                              </button>
                            )}
                            {!cand && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => onJumpLookup(row.item_name)}
                              >
                                <Search size={14} aria-hidden="true" />
                                Tìm tay
                              </button>
                            )}
                          </div>
                        </div>

                        {cand && ev ? (
                          <div className="menu-compare-grid">
                            <div className="compare-box">
                              <div className="helper-note" style={{ fontWeight: 600, marginBottom: 6 }}>
                                Đề xuất từ API
                              </div>
                              <div className="menu-proposal-row">
                                <ProductThumb src={cand.image_url} alt={cand.offer.product_name} size="md" />
                                <div style={{ minWidth: 0, flex: 1 }}>
                                  <button
                                    type="button"
                                    className="offer-title-btn"
                                    onClick={() => onInspectOffer(cand)}
                                    style={{ fontWeight: 700, fontSize: 13.5 }}
                                  >
                                    {cand.offer.product_name}
                                  </button>
                                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', marginTop: 4 }}>
                                    <span className="tabular" style={{ fontWeight: 700 }}>
                                      {offerPrice?.amount !== null ? formatVndExact(offerPrice?.amount) : 'Liên hệ'}
                                    </span>
                                    <VatBadge basis={cand.offer.price_vat_basis} vatRate={cand.offer.vat_rate} />
                                    <span className="helper-note">{formatUnitAndSize(cand.offer)}</span>
                                  </div>
                                  {ev.offer_unit_price_per_base && ev.base_unit && (
                                    <div className="helper-note tabular" style={{ marginTop: 3, fontWeight: 600 }}>
                                      Quy đổi: {formatVndExact(ev.offer_unit_price_per_base)}/{ev.base_unit}
                                      {ev.current_unit_price_per_base ? ` (menu: ${formatVndExact(ev.current_unit_price_per_base)}/${ev.base_unit})` : ''}
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>

                            <div className="compare-box">
                              <div className="helper-note" style={{ fontWeight: 600, marginBottom: 4 }}>
                                NCC cần liên hệ
                              </div>
                              <div style={{ fontWeight: 700, fontSize: 13.5 }}>
                                {formatSupplierDisplayName(cand.supplier?.name, cand.supplier?.city_code)}
                              </div>
                              <div className="helper-note" style={{ marginTop: 2 }}>
                                {cand.supplier?.address || 'Chưa công bố địa chỉ'}
                              </div>
                              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
                                {telHref && cand.supplier?.phone ? (
                                  <a href={telHref} className="btn btn-primary btn-sm">
                                    <Phone size={13} aria-hidden="true" />
                                    {formatPhoneVi(cand.supplier.phone)}
                                  </a>
                                ) : (
                                  <span className="helper-note">SĐT: Chưa công bố</span>
                                )}
                              </div>
                            </div>

                            <div className={`compare-box${status === 'cheaper_found' ? ' saving' : ''}`}>
                              <div className="helper-note" style={{ fontWeight: 600, marginBottom: 4 }}>
                                Chênh lệch cho {row.current_qty}{row.current_unit ? ` ${row.current_unit}` : ''}
                              </div>
                              {status === 'cheaper_found' && ev.saving_amount ? (
                                <>
                                  <div className="tabular" style={{ fontSize: 17, fontWeight: 700, color: 'var(--brand)' }}>
                                    -{formatVndExact(ev.saving_amount)}
                                  </div>
                                  <div className="helper-note tabular" style={{ color: 'var(--brand)', fontWeight: 600 }}>
                                    Tiết kiệm {formatPctVi(ev.saving_pct)}
                                  </div>
                                </>
                              ) : (
                                <div style={{ fontWeight: 700, fontSize: 13, color: 'var(--ink-secondary)' }}>
                                  Không tính tiết kiệm
                                </div>
                              )}
                              {ev.reason_vi && (
                                <div className="helper-note" style={{ marginTop: 4 }}>
                                  {ev.reason_vi}
                                </div>
                              )}
                            </div>
                          </div>
                        ) : (
                          <div className="helper-note">{row.reason_vi}</div>
                        )}
                      </article>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* Alternative Picker Drawer */}
      {pickerRow && (
        <>
          <div className="drawer-backdrop" onClick={() => setPickerRow(null)} aria-hidden="true" />
          <aside className="drawer-panel" role="dialog" aria-modal="true" aria-label="Chọn nhà cung cấp thay thế">
            <div className="drawer-header">
              <div>
                <h2 className="drawer-title">Chọn NCC cho: {pickerRow.item_name}</h2>
                <div className="helper-note">
                  {pickerRow.current_qty}{pickerRow.current_unit ? ` ${pickerRow.current_unit}` : ''} · COGS {formatVndExact(pickerRow.current_cogs)}
                </div>
              </div>
              <button
                type="button"
                className="btn btn-icon btn-ghost"
                aria-label="Đóng danh sách NCC thay thế"
                onClick={() => setPickerRow(null)}
              >
                <X size={20} aria-hidden="true" />
              </button>
            </div>
            <div className="drawer-body">
              {pickerRow.candidates.map((cand) => {
                const ev = cand.match_eval;
                const price = getPrimaryDisplayPrice(cand.offer);
                const activeId = selectedOfferByRow[pickerRow.row_id] || pickerRow.best_candidate?.offer.offer_id;
                const isSelected = activeId === cand.offer.offer_id;
                const meta = STATUS_META[ev.status];
                return (
                  <div
                    key={cand.offer.offer_id}
                    className="alt-card"
                    style={isSelected ? { borderColor: 'var(--brand)', background: 'var(--brand-tint)' } : undefined}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                      <span className={`badge ${meta.badgeClass}`}>{meta.label}</span>
                      <VatBadge basis={cand.offer.price_vat_basis} vatRate={cand.offer.vat_rate} />
                    </div>
                    <div className="menu-proposal-row">
                      <ProductThumb src={cand.image_url} alt={cand.offer.product_name} size="sm" />
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ fontWeight: 700, fontSize: 13.5 }}>{cand.offer.product_name}</div>
                        <div className="helper-note tabular">
                          {price.amount !== null ? formatVndExact(price.amount) : 'Liên hệ'} · {formatUnitAndSize(cand.offer)} ·{' '}
                          {formatSupplierDisplayName(cand.supplier?.name, cand.supplier?.city_code)}
                        </div>
                      </div>
                    </div>
                    {ev.status === 'cheaper_found' && ev.saving_amount && (
                      <div className="tabular" style={{ fontWeight: 700, color: 'var(--brand)', fontSize: 13 }}>
                        Tiết kiệm {formatVndExact(ev.saving_amount)} ({formatPctVi(ev.saving_pct)})
                      </div>
                    )}
                    {ev.reason_vi && <div className="helper-note">{ev.reason_vi}</div>}
                    <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                      <button
                        type="button"
                        className={`btn btn-sm${isSelected ? ' btn-primary' : ''}`}
                        onClick={() => {
                          setSelectedOfferByRow((prev) => ({
                            ...prev,
                            [pickerRow.row_id]: cand.offer.offer_id,
                          }));
                          setPickerRow(null);
                          onNotify(`Đã đổi NCC (${pickerRow.row_id})`);
                        }}
                      >
                        {isSelected ? 'Đang chọn' : 'Chọn NCC này'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => onInspectOffer(cand)}
                      >
                        Xem chi tiết
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
