# STEP2-FLASH-CHECKER-3 Report — Live Browser Visual Verification (`kamereo.vn`)

> **Attempt ID:** `step2-flash-checker-3-a1` · **Conversation ID:** `e611c72d-ef1e-471c-8d2c-2a813799ebe7` · **Model:** `flash` · **Role:** VERIFY (`browser`, host-verified origin `https://kamereo.vn`, zero blocked origins)
> **Host screenshot proof:** `/Users/apple/.gemini/antigravity/brain/96040795-cd6b-47ef-b94a-561b0f261121/browser_evidence/e611c72d-ef1e-471c-8d2c-2a813799ebe7/final_step_22.png`

## 1. Contact / Distributor Info (`https://kamereo.vn/lien-he-kamereo`)
- **HCM (`Miền Nam`):** `Tòa nhà The Manor Officetel, 89 Nguyễn Hữu Cảnh, Thạnh Mỹ Tây, TP Hồ Chí Minh.`
- **HN (`Miền Bắc`):** `Detech Tower II, 107 Nguyễn Phong Sắc, Cầu Giấy, Hà Nội.`
- **Hotline:** `0812 46 37 27` *(note: `detailsV2` in product GraphQL additionally lists HN hotline `0902 163 816`)*
- **Email:** `info@kamereo.vn`

## 2. Live Browser Product Comparison (First Pass — Caught REAL Critical Bug!)
| SKU | Region | Visible Page Value | First-Pass API Claim | Result |
|---|---|---|---|---|
| `GRO044` | HCM | `Dầu Mè Nakydaco 1.2L`, `Nakydaco`, `1.2L/Hộp`, excl `235,000₫`, incl `253,800₫`, VAT `8%`, `Việt Nam` | `box`, `1.2l`, `235000`, `8%`, `253800`, `Vietnam` | **MATCH** |
| `GRO289` | HCM | `[Bao] Gạo ST25 Plus Neptune 5kg x 5 Gói`, `Neptune`, `5kg x 5 Gói/Bao`, excl `679,000₫`, incl `712,950₫`, VAT `5%`, `Việt Nam` | `bag`, `25.0kg`, `679000`, `5%`, `712950`, `Vietnam` | **MATCH** |
| `A001` | HCM | `Bắp Cải Trắng Đà Lạt Loại 1`, no brand, `Kg`, excl `24,000₫`, incl `25,200₫`, VAT `5%`, `Việt Nam` | `None`, `kg`, `1.0kg`, `24000`, `5%`, `25200`, `Vietnam` | **MATCH** |
| `D576` | HCM | `[Thùng] Nước Ép Cà Chua Prima 100% 1L x 12 Hộp`, `Prima`, `1L x 12 Hộp/Thùng`, excl `474,000₫`, incl `511,920₫`, VAT `8%`, `Síp` | `carton`, `12.0l`, `474000`, `8%`, `511920`, `Cyprus` | **MATCH** |
| `A829` | HCM | `Trứng Vịt Muối Mỹ Nữ Hộp 4 Quả`, `Mỹ Nữ`, `4 Quả/Vỉ` (no net weight), excl `24,000₫`, incl `25,920₫`, VAT `8%`, `Việt Nam` | `tray`, `None`, `24000`, `8%`, `25920`, `Vietnam` | **MATCH** |
| `A389` | **HN (`Miền Bắc`)** | Excl **`91,000₫`**, incl **`95,550₫`**, VAT `5%` *(HCM: `95,000₫` / `99,750₫`)* | `95000` / `99750` | **REAL MISMATCH CAUGHT!** Root cause: missing HTTP header `X-CustomHeader: HN` on GraphQL request! |

## 3. Root Cause Identified & Fix In Progress
- Verified directly in `kamereo_main.js` and live GraphQL test: `X-CustomHeader: HCM|HN` is required for Kamereo's backend to return region-accurate pricing (`A389` HN returns `91000` / `95550` with `X-CustomHeader: HN`, `NON060` HN returns `605000` vs HCM `576500`). Re-fetching entire dataset now (`task-248`) and will re-verify all 3 `flash` checkers!
