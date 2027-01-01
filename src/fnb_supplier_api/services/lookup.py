from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import threading
import unicodedata
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..db.models import Category, Offer, Supplier
from ..enums import NetContentUnit, PriceVatBasis
from ..normalize import (
    MONEY_MAX,
    MONEY_QUANT,
    compute_price_vat_basis,
    format_decimal,
    normalize_net_content_unit,
    normalize_unit,
    strip_invisible_chars,
)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")

_ALCOHOL_CATEGORY = "alcohol_spirits"

# Vietnamese + English flavor/qualifier words that signal a distinct SKU variant when mismatched.
_VARIANT_QUALIFIERS: frozenset[str] = frozenset(
    {
        "lạt", "mặn", "tươi", "khô", "đen", "trắng", "xanh", "đỏ", "vàng", "tím", "hồng", "nâu", "cam",
        "dâu", "xoài", "đào", "vải", "ổi", "táo", "lê", "nho", "dứa", "thơm", "chuối", "dừa", "chanh",
        "tắc", "bưởi", "mơ", "mận", "chôm", "nhãn", "sầu", "kiwi", "lựu", "dưa", "bí", "mè", "gừng",
        "quế", "sả", "nghệ", "tỏi", "ớt", "tiêu", "vani", "vanilla", "caramel", "chocolate", "socola",
        "mocha", "matcha", "cacao", "hazelnut", "almond", "pistachio", "mint", "mojito", "rose",
        "lavender", "lychee", "peach", "strawberry", "blueberry", "raspberry", "mango", "passion",
        "coconut", "lemon", "lime", "orange", "apple", "pear", "grape", "cherry", "honey", "maple",
        "butterscotch", "irish", "espresso", "latte", "oat", "soy", "almond", "whole", "skim", "lowfat",
        "unsalted", "salted", "salted", "sweet", "unsweetened", "zero", "light", "dark", "milk", "white",
        "arabica", "robusta", "culi", "matcha", "oolong", "jasmine", "nhài", "lài", "sen", "cúc",
        "đặc", "bột", "nước", "lá", "hạt", "xay", "rang", "viên", "lát", "miếng", "sợi", "tách",
        "phô", "mai", "cheddar", "mozzarella", "parmesan", "cream", "whipping", "whip", "topping",
        "compound", "couverture", "chay", "gà", "bò", "heo", "lợn", "cừu", "dê", "vịt", "tôm", "cua",
        "mực", "cá", "bạch", "sò", "ngao", "nghêu", "hàu", "ốc", "ba", "chỉ", "nạc", "thăn", "vai",
        "đùi", "ức", "cánh", "xương", "gân", "gầu", "bắp", "bụng", "đuôi", "đầu", "lõi", "fillet",
    }
)

# Modifiers indicating a flavored/derived product when the user query did NOT ask for one.
_DERIVED_NOISE_TOKENS: frozenset[str] = frozenset(
    {
        "syrup", "siro", "sốt", "sauce", "puree", "mứt", "hương", "vị", "bánh", "kẹo", "trà", "rượu",
        "whisky", "whiskey", "vodka", "gin", "rum", "tequila", "brandy", "cognac", "liqueur", "champagne",
        "vang", "wine", "nến", "bột", "gia", "xà", "phòng", "dầu", "gội", "tẩy", "rửa",
    }
)

# Generic packaging / Vietnamese filler words stripped when computing core search tokens.
_GENERIC_FILLER_TOKENS: frozenset[str] = frozenset(
    {
        "của", "và", "các", "loại", "hiệu", "nhãn", "món", "nguyên", "liệu", "đóng", "hộp", "gói",
        "chai", "lon", "thùng", "túi", "bịch", "bao", "khay", "hũ", "lọ", "cái", "chiếc", "quả",
        "trái", "bó", "mớ", "kg", "g", "gr", "gam", "ml", "l", "lít", "lit", "size", "cỡ", "x",
        "công", "nghiệp", "cao", "cấp", "nhập", "khẩu", "chính", "hãng",
    }
)

# Explicit mass/volume multi-word synonyms.
_EXTRA_UNIT_MAP: dict[str, str] = {
    "kg": "kg", "kí": "kg", "ký": "kg", "cân": "kg", "kilogram": "kg",
    "g": "g", "gr": "g", "gam": "g", "gram": "g",
    "l": "l", "lít": "l", "lit": "l", "liter": "l", "litre": "l",
    "ml": "ml", "cc": "ml",
}

_MASS_UNITS = frozenset({"g", "kg"})
_VOL_UNITS = frozenset({"ml", "l"})

_SYLLABLE_DISAMBIG_STOP = frozenset({"x", "a", "an", "the", "of", "and", "in", "for", "with", "la", "va"})


def _ensure_utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def normalize_nfc_lower(text: str | None) -> str:
    if not text:
        return ""
    cleaned = strip_invisible_chars(unicodedata.normalize("NFC", text))
    return _WHITESPACE_RE.sub(" ", cleaned.lower()).strip()


def fold_ascii(text: str | None) -> str:
    if not text:
        return ""
    nfc = normalize_nfc_lower(text).replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", nfc)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", stripped).strip()


def has_vi_diacritic(text: str | None) -> bool:
    if not text:
        return False
    return normalize_nfc_lower(text) != fold_ascii(text)


def tokenize_nfc(text: str | None) -> tuple[str, ...]:
    low = normalize_nfc_lower(text)
    if not low:
        return ()
    return tuple(_TOKEN_RE.findall(low))


def tokenize_folded(text: str | None) -> tuple[str, ...]:
    low = fold_ascii(text)
    if not low:
        return ()
    return tuple(_TOKEN_RE.findall(low))


def _extract_domain(url: str | None) -> str | None:
    if not url:
        return None
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host or None


def _compute_base_qty(
    unit: str | None,
    net_content_value: float | None,
    net_content_unit: str | None,
) -> tuple[Decimal | None, str | None]:
    """Convert offer or menu spec into exact base qty in kg or l."""
    if net_content_value is not None and net_content_unit is not None:
        try:
            qty = Decimal(str(net_content_value))
        except Exception:
            return None, None
        if not qty.is_finite() or qty <= 0:
            return None, None
        nu = net_content_unit.lower()
    elif unit and unit.lower() in ("g", "kg", "ml", "l"):
        qty = Decimal(1)
        nu = unit.lower()
    else:
        return None, None

    if nu == "g":
        return qty / Decimal(1000), "kg"
    if nu == "kg":
        return qty, "kg"
    if nu == "ml":
        return qty / Decimal(1000), "l"
    if nu == "l":
        return qty, "l"
    return None, None


def _safe_div_money(numerator: Decimal | None, denominator: Decimal | None) -> Decimal | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    res = numerator / denominator
    if not res.is_finite() or res > MONEY_MAX:
        return None
    return res.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _to_dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except Exception:
        return None


def _is_subsequence_phrase(needle_tokens: tuple[str, ...], haystack_tokens: tuple[str, ...]) -> bool:
    if not needle_tokens or len(needle_tokens) > len(haystack_tokens):
        return False
    n = len(needle_tokens)
    for i in range(len(haystack_tokens) - n + 1):
        if haystack_tokens[i : i + n] == needle_tokens:
            return True
    return False


def _strip_noise_for_size(tokens: tuple[str, ...]) -> tuple[str, ...]:
    """Keep semantic tokens (remove pure numbers like 700, 1, 200 and unit words)."""
    out: list[str] = []
    for t in tokens:
        if t.isdigit():
            continue
        if re.fullmatch(r"\d+(?:ml|l|g|gr|gam|kg)", t):
            continue
        if t in _GENERIC_FILLER_TOKENS:
            continue
        out.append(t)
    return tuple(out)


def _is_safe_http_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        p = urlsplit(url)
        return p.scheme in ("http", "https") and bool(p.hostname)
    except ValueError:
        return False


@dataclass(frozen=True, slots=True)
class IndexedOffer:
    offer_id: str
    supplier_id: str
    distributor_id: str | None
    city_code: str
    website_host: str | None
    category_code: str | None
    category_mapping_id: str | None
    category_review_status: str
    raw_category_path: str | None
    product_name: str
    is_packaged: bool | None
    brand_status: str
    brand: str | None
    brand_slug: str | None
    unit: str
    net_content_value: float | None
    net_content_unit: str | None
    currency: str
    unit_price: Decimal | None
    vat_status: str | None
    vat_rate: int | None
    total_price: Decimal | None
    price_per_base_unit: Decimal | None
    base_unit: str | None
    price_updated_at: datetime | None
    origin_country: str | None
    origin_region: str | None
    source_platform: str
    source_type: str
    source_sku: str | None
    source_url: str | None
    source_api_endpoint: str | None
    source_price_includes_vat: bool | None
    source_raw_price: Decimal | None
    source_fetched_at: datetime
    source_http_status: int | None
    created_at: datetime
    updated_at: datetime

    # Precomputed search & derived comparison fields (read-time only; never mutates DB).
    price_vat_basis: PriceVatBasis
    is_alcohol: bool
    name_nfc_tokens: tuple[str, ...]
    name_folded_tokens: tuple[str, ...]
    name_brand_nfc_set: frozenset[str]
    name_brand_folded_set: frozenset[str]
    raw_cat_nfc_set: frozenset[str]
    brand_nfc_low: str
    brand_folded: str
    base_qty: Decimal | None
    derived_base_unit: str | None
    derived_base_excl: Decimal | None
    derived_base_incl: Decimal | None
    derived_base_raw: Decimal | None
    dedupe_sku_key: str

    def serialize_offer_dict(self) -> dict[str, Any]:
        return {
            "offer_id": self.offer_id,
            "supplier_id": self.supplier_id,
            "distributor_id": self.distributor_id,
            "category_code": self.category_code,
            "category_mapping_id": self.category_mapping_id,
            "category_review_status": self.category_review_status,
            "raw_category_path": self.raw_category_path,
            "product_name": self.product_name,
            "is_packaged": self.is_packaged,
            "brand_status": self.brand_status,
            "brand": self.brand,
            "brand_slug": self.brand_slug,
            "unit": self.unit,
            "net_content_value": self.net_content_value,
            "net_content_unit": self.net_content_unit,
            "currency": self.currency,
            "unit_price": format_decimal(self.unit_price),
            "vat_status": self.vat_status,
            "vat_rate": self.vat_rate,
            "total_price": format_decimal(self.total_price),
            "price_vat_basis": str(self.price_vat_basis),
            "price_per_base_unit": format_decimal(self.price_per_base_unit),
            "base_unit": self.base_unit,
            "price_updated_at": _ensure_utc_iso(self.price_updated_at),
            "origin_country": self.origin_country,
            "origin_region": self.origin_region,
            "source": {
                "platform": self.source_platform,
                "source_type": self.source_type,
                "source_sku": self.source_sku,
                "raw_category": self.raw_category_path,
                "url": self.source_url,
                "api_endpoint": self.source_api_endpoint,
                "price_includes_vat": self.source_price_includes_vat,
                "raw_price": format_decimal(self.source_raw_price),
                "fetched_at": _ensure_utc_iso(self.source_fetched_at),
                "http_status": self.source_http_status,
            },
            "created_at": _ensure_utc_iso(self.created_at),
            "updated_at": _ensure_utc_iso(self.updated_at),
        }


@dataclass(slots=True)
class LookupSnapshot:
    version_key: tuple[Any, ...]
    built_at: datetime
    categories: dict[str, dict[str, Any]]
    suppliers: dict[str, dict[str, Any]]
    offers: tuple[IndexedOffer, ...]
    offers_by_id: dict[str, IndexedOffer]
    summary_payload: dict[str, Any]
    folded_inverted: dict[str, list[int]]
    by_category: dict[str, list[int]]
    by_brand_cat: dict[tuple[str, str], list[int]]
    offer_images: dict[str, str]


_CACHE_LOCK = threading.Lock()
_SNAPSHOT_CACHE: dict[str, LookupSnapshot] = {}


def _resolve_images_index_path(engine: Engine) -> Path | None:
    url = engine.url
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        p = Path(url.database).resolve().parent / "offer_images_index.json"
        if p.is_file():
            return p
    return None


def _load_offer_images(engine: Engine) -> dict[str, str]:
    idx_path = _resolve_images_index_path(engine)
    if idx_path is None:
        return {}
    try:
        raw = json.loads(idx_path.read_text(encoding="utf-8"))
        imgs = raw.get("images")
        if isinstance(imgs, dict):
            return {
                str(k): str(v)
                for k, v in imgs.items()
                if isinstance(v, str) and v.startswith(("https://", "http://"))
            }
    except Exception:
        return {}
    return {}


def _engine_version_key(engine: Engine) -> tuple[Any, ...]:
    url = engine.url
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        p = Path(url.database)
        try:
            st = p.stat()
            img_path = _resolve_images_index_path(engine)
            if img_path is not None:
                ist = img_path.stat()
                img_sig: tuple[Any, ...] = (str(img_path), ist.st_mtime_ns, ist.st_size)
            else:
                img_sig = ("none",)
            return ("file", str(p.resolve()), st.st_mtime_ns, st.st_size, img_sig)
        except OSError:
            return ("file_missing", str(url.database))
    return ("nonfile", id(engine))


def _serialize_supplier(row: Any) -> dict[str, Any]:
    return {
        "supplier_id": row.supplier_id,
        "name": row.name,
        "supplier_role": row.supplier_role,
        "city_code": row.city_code,
        "address": row.address,
        "phone": row.phone,
        "secondary_phones": list(row.secondary_phones or []),
        "website_url": row.website_url,
        "source_platform": row.source_platform,
        "source_supplier_id": row.source_supplier_id,
        "external_refs": dict(row.external_refs or {}),
        "created_at": _ensure_utc_iso(row.created_at),
        "updated_at": _ensure_utc_iso(row.updated_at),
    }


def _build_snapshot(db: Session, version_key: tuple[Any, ...]) -> LookupSnapshot:
    categories: dict[str, dict[str, Any]] = {}
    for row in db.execute(select(Category)).scalars():
        categories[row.category_code] = {
            "category_code": row.category_code,
            "category_group": row.category_group,
            "display_name_vi": row.display_name_vi,
            "brand_policy": row.brand_policy,
            "review_status": row.review_status,
            "notes": row.notes,
        }

    suppliers: dict[str, dict[str, Any]] = {}
    supplier_hosts: dict[str, str | None] = {}
    unique_domains: set[str] = set()
    by_city_suppliers: Counter[str] = Counter()
    for row in db.execute(select(Supplier)).scalars():
        s = _serialize_supplier(row)
        suppliers[row.supplier_id] = s
        host = _extract_domain(row.website_url)
        supplier_hosts[row.supplier_id] = host
        if host:
            unique_domains.add(host)
        by_city_suppliers[row.city_code] += 1

    offer_cols = select(
        Offer.offer_id,
        Offer.supplier_id,
        Offer.distributor_id,
        Offer.category_code,
        Offer.category_mapping_id,
        Offer.category_review_status,
        Offer.raw_category_path,
        Offer.product_name,
        Offer.is_packaged,
        Offer.brand_status,
        Offer.brand,
        Offer.brand_slug,
        Offer.unit,
        Offer.net_content_value,
        Offer.net_content_unit,
        Offer.currency,
        Offer.unit_price,
        Offer.vat_status,
        Offer.vat_rate,
        Offer.total_price,
        Offer.price_per_base_unit,
        Offer.base_unit,
        Offer.price_updated_at,
        Offer.origin_country,
        Offer.origin_region,
        Offer.source_platform,
        Offer.source_type,
        Offer.source_sku,
        Offer.source_url,
        Offer.source_api_endpoint,
        Offer.source_price_includes_vat,
        Offer.source_raw_price,
        Offer.source_fetched_at,
        Offer.source_http_status,
        Offer.created_at,
        Offer.updated_at,
    )

    indexed: list[IndexedOffer] = []
    offers_by_id: dict[str, IndexedOffer] = {}
    folded_inverted: dict[str, list[int]] = defaultdict(list)
    by_category: dict[str, list[int]] = defaultdict(list)
    by_brand_cat: dict[tuple[str, str], list[int]] = defaultdict(list)

    vat_basis_counts: Counter[str] = Counter()
    city_offer_counts: Counter[str] = Counter()
    city_vat_counts: dict[str, Counter[str]] = defaultdict(Counter)
    city_alcohol_counts: Counter[str] = Counter()
    cat_counts: Counter[str] = Counter()
    cat_city_counts: dict[str, Counter[str]] = defaultdict(Counter)
    platforms: set[str] = set()
    approved_count = 0
    pending_count = 0
    alcohol_count = 0
    latest_fetched_at: datetime | None = None
    distinct_sku_urls: set[str] = set()

    for idx, r in enumerate(db.execute(offer_cols)):
        sup = suppliers.get(r.supplier_id)
        city_code = sup["city_code"] if sup else ""
        host = supplier_hosts.get(r.supplier_id)
        unit_p = _to_dec(r.unit_price)
        total_p = _to_dec(r.total_price)
        raw_p = _to_dec(r.source_raw_price)
        ppbu = _to_dec(r.price_per_base_unit)
        basis = compute_price_vat_basis(
            unit_price=unit_p,
            total_price=total_p,
            source_raw_price=raw_p,
            source_price_includes_vat=r.source_price_includes_vat,
        )
        base_qty, derived_bu = _compute_base_qty(r.unit, r.net_content_value, r.net_content_unit)
        d_excl = ppbu if ppbu is not None else _safe_div_money(unit_p, base_qty)
        d_incl = _safe_div_money(total_p, base_qty)
        d_raw = _safe_div_money(raw_p, base_qty)

        name_nfc_toks = tokenize_nfc(r.product_name)
        name_fold_toks = tokenize_folded(r.product_name)
        brand_nfc_toks = tokenize_nfc(r.brand)
        brand_fold_toks = tokenize_folded(r.brand)
        raw_cat_nfc_toks = tokenize_nfc(r.raw_category_path)

        nb_nfc = frozenset(name_nfc_toks) | frozenset(brand_nfc_toks)
        nb_fold = frozenset(name_fold_toks) | frozenset(brand_fold_toks)
        is_alc = r.category_code == _ALCOHOL_CATEGORY

        dedupe_key = f"{host or r.source_platform}|{r.source_url or ''}|{r.source_sku or ''}"
        distinct_sku_urls.add(dedupe_key)

        item = IndexedOffer(
            offer_id=r.offer_id,
            supplier_id=r.supplier_id,
            distributor_id=r.distributor_id,
            city_code=city_code,
            website_host=host,
            category_code=r.category_code,
            category_mapping_id=r.category_mapping_id,
            category_review_status=r.category_review_status,
            raw_category_path=r.raw_category_path,
            product_name=r.product_name,
            is_packaged=r.is_packaged,
            brand_status=r.brand_status,
            brand=r.brand,
            brand_slug=r.brand_slug,
            unit=r.unit,
            net_content_value=r.net_content_value,
            net_content_unit=r.net_content_unit,
            currency=r.currency,
            unit_price=unit_p,
            vat_status=r.vat_status,
            vat_rate=r.vat_rate,
            total_price=total_p,
            price_per_base_unit=ppbu,
            base_unit=r.base_unit,
            price_updated_at=r.price_updated_at,
            origin_country=r.origin_country,
            origin_region=r.origin_region,
            source_platform=r.source_platform,
            source_type=r.source_type,
            source_sku=r.source_sku,
            source_url=r.source_url,
            source_api_endpoint=r.source_api_endpoint,
            source_price_includes_vat=r.source_price_includes_vat,
            source_raw_price=raw_p,
            source_fetched_at=r.source_fetched_at,
            source_http_status=r.source_http_status,
            created_at=r.created_at,
            updated_at=r.updated_at,
            price_vat_basis=basis,
            is_alcohol=is_alc,
            name_nfc_tokens=name_nfc_toks,
            name_folded_tokens=name_fold_toks,
            name_brand_nfc_set=nb_nfc,
            name_brand_folded_set=nb_fold,
            raw_cat_nfc_set=frozenset(raw_cat_nfc_toks),
            brand_nfc_low=normalize_nfc_lower(r.brand),
            brand_folded=fold_ascii(r.brand),
            base_qty=base_qty,
            derived_base_unit=r.base_unit or derived_bu,
            derived_base_excl=d_excl,
            derived_base_incl=d_incl,
            derived_base_raw=d_raw,
            dedupe_sku_key=dedupe_key,
        )
        indexed.append(item)
        offers_by_id[item.offer_id] = item

        for tok in nb_fold:
            folded_inverted[tok].append(idx)
        if r.category_code:
            by_category[r.category_code].append(idx)
            cat_counts[r.category_code] += 1
            if city_code:
                cat_city_counts[r.category_code][city_code] += 1
        if r.brand_slug and r.category_code:
            by_brand_cat[(r.brand_slug, r.category_code)].append(idx)

        vat_basis_counts[str(basis)] += 1
        if city_code:
            city_offer_counts[city_code] += 1
            city_vat_counts[city_code][str(basis)] += 1
            if is_alc:
                city_alcohol_counts[city_code] += 1
        platforms.add(r.source_platform)
        if r.category_review_status == "approved":
            approved_count += 1
        else:
            pending_count += 1
        if is_alc:
            alcohol_count += 1
        fetched = r.source_fetched_at
        if fetched is not None:
            if fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=UTC)
            if latest_fetched_at is None or fetched > latest_fetched_at:
                latest_fetched_at = fetched

    by_city: dict[str, dict[str, Any]] = {}
    for cc in ("HCM", "HAN", "DAD"):
        by_city[cc] = {
            "city_code": cc,
            "suppliers": by_city_suppliers.get(cc, 0),
            "offers": city_offer_counts.get(cc, 0),
            "alcohol_offers": city_alcohol_counts.get(cc, 0),
            "vat_basis_counts": {
                "excluded_vat": city_vat_counts[cc].get("excluded_vat", 0),
                "included_vat": city_vat_counts[cc].get("included_vat", 0),
                "unknown": city_vat_counts[cc].get("unknown", 0),
                "no_price": city_vat_counts[cc].get("no_price", 0),
            },
        }

    category_counts_list = []
    for code, cat in sorted(categories.items(), key=lambda kv: (-cat_counts.get(kv[0], 0), kv[0])):
        category_counts_list.append(
            {
                **cat,
                "offer_count": cat_counts.get(code, 0),
                "by_city": {
                    "HCM": cat_city_counts[code].get("HCM", 0),
                    "HAN": cat_city_counts[code].get("HAN", 0),
                    "DAD": cat_city_counts[code].get("DAD", 0),
                },
            }
        )

    engine = db.get_bind()
    assert isinstance(engine, Engine)
    offer_images = _load_offer_images(engine)
    images_matched = sum(1 for item in indexed if item.offer_id in offer_images)

    summary_payload = {
        "total_offers": len(indexed),
        "images_matched": images_matched,
        "distinct_sku_urls": len(distinct_sku_urls),
        "approved_offers": approved_count,
        "pending_review_offers": pending_count,
        "total_suppliers": len(suppliers),
        "unique_supplier_domains": len(unique_domains),
        "total_categories": len(categories),
        "total_source_platforms": len(platforms),
        "alcohol_offers_count": alcohol_count,
        "kitchen_offers_count": len(indexed) - alcohol_count,
        "vat_basis_counts": {
            "excluded_vat": vat_basis_counts.get("excluded_vat", 0),
            "included_vat": vat_basis_counts.get("included_vat", 0),
            "unknown": vat_basis_counts.get("unknown", 0),
            "no_price": vat_basis_counts.get("no_price", 0),
        },
        "by_city": by_city,
        "category_counts": category_counts_list,
        "latest_fetched_at": _ensure_utc_iso(latest_fetched_at),
    }

    return LookupSnapshot(
        version_key=version_key,
        built_at=datetime.now(UTC),
        categories=categories,
        suppliers=suppliers,
        offers=tuple(indexed),
        offers_by_id=offers_by_id,
        summary_payload=summary_payload,
        folded_inverted=dict(folded_inverted),
        by_category=dict(by_category),
        by_brand_cat=dict(by_brand_cat),
        offer_images=offer_images,
    )


def get_snapshot(db: Session) -> LookupSnapshot:
    engine = db.get_bind()
    assert isinstance(engine, Engine)
    vkey = _engine_version_key(engine)
    if vkey[0] == "nonfile":
        # Tests using in-memory SQLite may mutate between requests; always read fresh.
        return _build_snapshot(db, vkey)
    cache_key = str(vkey[1])
    with _CACHE_LOCK:
        cached = _SNAPSHOT_CACHE.get(cache_key)
        if cached is not None and cached.version_key == vkey:
            return cached
        snap = _build_snapshot(db, vkey)
        _SNAPSHOT_CACHE[cache_key] = snap
        return snap


def clear_snapshot_cache() -> None:
    with _CACHE_LOCK:
        _SNAPSHOT_CACHE.clear()


def _build_derived_base_info(item: IndexedOffer, preferred_basis: str | None = None) -> dict[str, Any] | None:
    """Return read-time basis-labeled per-base-unit price without mutating offer.price_per_base_unit."""
    bu = item.derived_base_unit
    if not bu:
        return None

    # Honor explicit basis request first (e.g., included_vat lane showing verified excl+vat total).
    if preferred_basis == "excluded_vat" and item.derived_base_excl is not None:
        return {
            "value": format_decimal(item.derived_base_excl),
            "base_unit": bu,
            "vat_basis": "excluded_vat",
            "source_field": "price_per_base_unit" if item.price_per_base_unit is not None else "unit_price",
            "is_derived": item.price_per_base_unit is None,
            "vat_rate": item.vat_rate,
        }
    if preferred_basis == "included_vat" and item.derived_base_incl is not None:
        return {
            "value": format_decimal(item.derived_base_incl),
            "base_unit": bu,
            "vat_basis": "included_vat",
            "source_field": "total_price",
            "is_derived": True,
            "vat_rate": item.vat_rate,
            "derived_from_excluded_vat": item.price_vat_basis == PriceVatBasis.EXCLUDED_VAT,
        }

    if item.price_vat_basis == PriceVatBasis.EXCLUDED_VAT and item.derived_base_excl is not None:
        return {
            "value": format_decimal(item.derived_base_excl),
            "base_unit": bu,
            "vat_basis": "excluded_vat",
            "source_field": "price_per_base_unit" if item.price_per_base_unit is not None else "unit_price",
            "is_derived": item.price_per_base_unit is None,
            "vat_rate": item.vat_rate,
        }
    if item.price_vat_basis == PriceVatBasis.INCLUDED_VAT and item.derived_base_incl is not None:
        return {
            "value": format_decimal(item.derived_base_incl),
            "base_unit": bu,
            "vat_basis": "included_vat",
            "source_field": "total_price",
            "is_derived": True,
            "vat_rate": item.vat_rate,
            "derived_from_excluded_vat": False,
        }
    if item.price_vat_basis == PriceVatBasis.UNKNOWN and item.derived_base_raw is not None:
        return {
            "value": format_decimal(item.derived_base_raw),
            "base_unit": bu,
            "vat_basis": "unknown",
            "source_field": "source.raw_price",
            "is_derived": True,
            "vat_rate": None,
            "derived_from_excluded_vat": False,
        }
    return None


def _pack_lookup_item(
    snap: LookupSnapshot,
    item: IndexedOffer,
    *,
    preferred_basis: str | None = None,
    sort_price: Decimal | None = None,
    sort_price_field: str | None = None,
    match_tier: int | None = None,
) -> dict[str, Any]:
    sup = snap.suppliers.get(item.supplier_id)
    dist = snap.suppliers.get(item.distributor_id) if (item.distributor_id and item.distributor_id != item.supplier_id) else None
    cat = snap.categories.get(item.category_code or "")
    return {
        "offer": item.serialize_offer_dict(),
        "supplier": sup,
        "distributor": dist,
        "category_display_name_vi": cat["display_name_vi"] if cat else None,
        "category_group": cat["category_group"] if cat else None,
        "derived_price_per_base": _build_derived_base_info(item, preferred_basis=preferred_basis),
        "sort_price": format_decimal(sort_price),
        "sort_price_field": sort_price_field,
        "match_tier": match_tier,
        "image_url": snap.offer_images.get(item.offer_id),
    }


def _candidate_indices_for_query(snap: LookupSnapshot, q_folded_tokens: tuple[str, ...]) -> list[int]:
    """Use inverted index for exact-token recall, plus prefix/substring fallback for short/partial queries."""
    if not q_folded_tokens:
        return list(range(len(snap.offers)))

    sets: list[set[int]] = []
    for tok in q_folded_tokens:
        exact = snap.folded_inverted.get(tok)
        if exact:
            matched = set(exact)
        else:
            # Allow substring match (e.g. "mon" matching "monin" or "rich" matching "richs") across indexed tokens.
            matched = set()
            for idx_tok, postings in snap.folded_inverted.items():
                if tok in idx_tok:
                    matched.update(postings)
        sets.append(matched)

    if not sets:
        return []
    sets.sort(key=len)
    result = sets[0]
    for s in sets[1:]:
        result &= s
        if not result:
            return []
    return sorted(result)


def _match_offer_query(
    item: IndexedOffer,
    *,
    q_nfc_tokens: tuple[str, ...],
    q_fold_tokens: tuple[str, ...],
    use_accent_exact: bool,
) -> int | None:
    """Return match tier (0 best, 1 strong, 2 folded fallback) or None if no match."""
    if not q_fold_tokens:
        return 0
    if use_accent_exact:
        q_set = frozenset(q_nfc_tokens)
        if _is_subsequence_phrase(q_nfc_tokens, item.name_nfc_tokens):
            return 0
        if q_set.issubset(item.name_brand_nfc_set):
            return 1
        # Partial prefix match inside NFC token ONLY for >= 3-char tokens (avoid "bơ" matching "bordeaux").
        all_ok = True
        for qt in q_nfc_tokens:
            if qt in item.name_brand_nfc_set:
                continue
            if len(qt) >= 3 and any(t.startswith(qt) for t in item.name_brand_nfc_set):
                continue
            all_ok = False
            break
        return 1 if all_ok else None

    q_set_f = frozenset(q_fold_tokens)
    if _is_subsequence_phrase(q_fold_tokens, item.name_folded_tokens):
        return 0
    if q_set_f.issubset(item.name_brand_folded_set):
        return 1
    all_ok = True
    for qt in q_fold_tokens:
        if qt in item.name_brand_folded_set:
            continue
        if len(qt) >= 3 and any(t.startswith(qt) for t in item.name_brand_folded_set):
            continue
        all_ok = False
        break
    return 2 if all_ok else None


def _compute_disambiguation_chips(
    offers: list[IndexedOffer],
    q_fold_tokens: tuple[str, ...],
) -> list[dict[str, Any]]:
    """When user searches pure ASCII like 'bo' or 'dau', surface distinct NFC words with real counts."""
    if not q_fold_tokens or len(q_fold_tokens) > 2:
        return []
    chips: list[dict[str, Any]] = []
    # Pick the most ambiguous token (typically 1-word query like "bo", "dau", "cam", "mo").
    target_tok = q_fold_tokens[0]
    if target_tok in _SYLLABLE_DISAMBIG_STOP or len(target_tok) > 8:
        return []
    variant_counts: Counter[str] = Counter()
    for item in offers:
        seen_in_item: set[str] = set()
        for t in item.name_nfc_tokens:
            if t not in seen_in_item and fold_ascii(t) == target_tok:
                seen_in_item.add(t)
                variant_counts[t] += 1
    if len(variant_counts) < 2:
        return []
    min_cnt = 2 if len(offers) >= 50 else 1
    for word, cnt in variant_counts.most_common(6):
        if cnt < min_cnt:
            continue
        new_q_tokens = (word,) + q_fold_tokens[1:]
        chips.append({"label": word, "query": " ".join(new_q_tokens), "count": cnt})
    return chips if len(chips) >= 2 else []


def _price_key_for_basis(item: IndexedOffer, basis_target: str, use_base: bool) -> tuple[Decimal | None, str | None]:
    if basis_target == "excluded_vat":
        if use_base:
            return item.derived_base_excl, ("price_per_base_unit" if item.price_per_base_unit is not None else "derived_base_excl")
        return item.unit_price, "unit_price"
    if basis_target == "included_vat":
        if use_base:
            return item.derived_base_incl, "derived_base_incl"
        return item.total_price, "total_price"
    if basis_target == "raw":
        if use_base:
            return item.derived_base_raw, "derived_base_raw"
        return item.source_raw_price, "source.raw_price"
    return None, None


def search_offers(
    db: Session,
    *,
    q: str | None = None,
    city_code: str = "HCM",
    scope: str = "all",
    category_code: str | None = None,
    category_group: str | None = None,
    supplier_id: str | None = None,
    brand_slug: str | None = None,
    vat_basis: str | None = None,
    has_price: bool | None = None,
    approved_only: bool = False,
    accent_mode: str = "auto",
    sort: str = "by_basis_grouped",
    price_basis_target: str = "included_vat",
    limit: int = 30,
    offset: int = 0,
) -> dict[str, Any]:
    snap = get_snapshot(db)
    city_norm = city_code.upper()
    scope_norm = scope.lower()
    cat_filter = category_code.lower() if category_code else None
    grp_filter = category_group.lower() if category_group else None
    brand_filter = brand_slug.lower() if brand_slug else None
    vb_filter = vat_basis.lower() if vat_basis else None

    q_clean = (q or "").strip()
    q_nfc_tokens = tokenize_nfc(q_clean)
    q_fold_tokens = tokenize_folded(q_clean)
    q_has_diacritic = has_vi_diacritic(q_clean)

    if accent_mode == "exact":
        use_accent_exact = True
    elif accent_mode == "folded":
        use_accent_exact = False
    else:
        use_accent_exact = q_has_diacritic

    candidate_indices = _candidate_indices_for_query(snap, q_fold_tokens) if q_fold_tokens else list(range(len(snap.offers)))

    # First pass: apply structural filters (except alcohol scope so we can count hidden alcohol accurately).
    pre_scope: list[tuple[IndexedOffer, int]] = []
    folded_fallback_count = 0

    for idx in candidate_indices:
        item = snap.offers[idx]
        if city_norm != "ALL" and item.city_code != city_norm:
            continue
        if supplier_id and item.supplier_id != supplier_id:
            continue
        if cat_filter and item.category_code != cat_filter:
            continue
        if grp_filter:
            cat_info = snap.categories.get(item.category_code or "")
            if not cat_info or cat_info["category_group"] != grp_filter:
                continue
        if brand_filter and item.brand_slug != brand_filter:
            continue
        if approved_only and item.category_review_status != "approved":
            continue
        if vb_filter and str(item.price_vat_basis) != vb_filter:
            continue
        if has_price is True and item.price_vat_basis == PriceVatBasis.NO_PRICE:
            continue
        if has_price is False and item.price_vat_basis != PriceVatBasis.NO_PRICE:
            continue

        tier = _match_offer_query(
            item,
            q_nfc_tokens=q_nfc_tokens,
            q_fold_tokens=q_fold_tokens,
            use_accent_exact=use_accent_exact,
        )
        if tier is None:
            if use_accent_exact and q_fold_tokens:
                ftier = _match_offer_query(
                    item,
                    q_nfc_tokens=q_nfc_tokens,
                    q_fold_tokens=q_fold_tokens,
                    use_accent_exact=False,
                )
                if ftier is not None and not (scope_norm == "kitchen" and item.is_alcohol):
                    folded_fallback_count += 1
            continue
        pre_scope.append((item, tier))

    hidden_alcohol_count = 0
    matched: list[tuple[IndexedOffer, int]] = []
    alc_in_pre_scope = 0
    for item, tier in pre_scope:
        if item.is_alcohol:
            alc_in_pre_scope += 1
        if scope_norm == "kitchen" and item.is_alcohol:
            hidden_alcohol_count += 1
            continue
        if scope_norm == "alcohol" and not item.is_alcohol:
            continue
        matched.append((item, tier))

    alcohol_ratio = (alc_in_pre_scope / len(pre_scope)) if pre_scope else 0.0
    disambiguation_chips: list[dict[str, Any]] = []
    if q_clean and not q_has_diacritic and accent_mode != "exact":
        disambiguation_chips = _compute_disambiguation_chips([m[0] for m in matched], q_fold_tokens)

    # Sort / Group cleanly using exact Decimal.
    mixed_vat_warning = False
    excluded_no_comparable_price = 0
    grouped_lanes: dict[str, Any] | None = None
    items_out: list[dict[str, Any]] = []
    total_out = len(matched)

    if sort == "by_basis_grouped":
        lanes_raw: dict[str, list[tuple[IndexedOffer, int, Decimal | None, str | None]]] = {
            "excluded_vat": [],
            "included_vat": [],
            "unknown": [],
            "no_price": [],
        }
        for item, tier in matched:
            b = str(item.price_vat_basis)
            if b == "excluded_vat":
                sp, sf = item.unit_price, "unit_price"
            elif b == "included_vat":
                sp, sf = item.total_price, "total_price"
            elif b == "unknown":
                sp, sf = item.source_raw_price, "source.raw_price"
            else:
                sp, sf = None, None
            lanes_raw[b].append((item, tier, sp, sf))

        grouped_lanes = {}
        for lane_key in ("excluded_vat", "included_vat", "unknown", "no_price"):
            entries = lanes_raw[lane_key]
            if lane_key != "no_price":
                entries.sort(
                    key=lambda e: (
                        e[1],
                        0 if e[2] is not None else 1,
                        e[2] if e[2] is not None else Decimal("999999999999999"),
                        e[0].offer_id,
                    )
                )
            else:
                entries.sort(key=lambda e: (e[1], e[0].product_name.lower(), e[0].offer_id))
            lane_limit = 10 if lane_key != "no_price" else 6
            grouped_lanes[lane_key] = {
                "basis": lane_key,
                "total": len(entries),
                "items": [
                    _pack_lookup_item(
                        snap,
                        e[0],
                        preferred_basis=lane_key if lane_key in ("excluded_vat", "included_vat") else None,
                        sort_price=e[2],
                        sort_price_field=e[3],
                        match_tier=e[1],
                    )
                    for e in entries[:lane_limit]
                ],
            }

        # Also provide flat paginated items ordered by relevance then cheapest inside each basis bucket.
        bucket_order = {"excluded_vat": 0, "included_vat": 1, "unknown": 2, "no_price": 3}
        flat: list[tuple[int, int, Decimal, IndexedOffer, Decimal | None, str | None]] = []
        for lane_key in ("excluded_vat", "included_vat", "unknown", "no_price"):
            for item, tier, sp, sf in lanes_raw[lane_key]:
                flat.append(
                    (
                        bucket_order[lane_key],
                        tier,
                        sp if sp is not None else Decimal("999999999999999"),
                        item,
                        sp,
                        sf,
                    )
                )
        flat.sort(key=lambda x: (x[0], x[1], x[2], x[3].offer_id))
        total_out = len(flat)
        page = flat[offset : offset + limit]
        items_out = [
            _pack_lookup_item(
                snap,
                x[3],
                preferred_basis=str(x[3].price_vat_basis) if str(x[3].price_vat_basis) in ("excluded_vat", "included_vat") else None,
                sort_price=x[4],
                sort_price_field=x[5],
                match_tier=x[1],
            )
            for x in page
        ]

    elif sort in ("price_asc", "base_price_asc"):
        use_base = sort == "base_price_asc"
        if price_basis_target == "raw":
            mixed_vat_warning = True
        sortable: list[tuple[int, Decimal, IndexedOffer, Decimal, str]] = []
        for item, tier in matched:
            sp, sf = _price_key_for_basis(item, price_basis_target, use_base=use_base)
            if sp is None or sf is None:
                excluded_no_comparable_price += 1
                continue
            sortable.append((tier, sp, item, sp, sf))
        sortable.sort(key=lambda x: (x[0], x[1], x[2].offer_id))
        total_out = len(sortable)
        page = sortable[offset : offset + limit]
        pref = price_basis_target if price_basis_target in ("excluded_vat", "included_vat") else None
        items_out = [
            _pack_lookup_item(snap, x[2], preferred_basis=pref, sort_price=x[3], sort_price_field=x[4], match_tier=x[0])
            for x in page
        ]

    else:  # updated_desc
        matched.sort(
            key=lambda e: (
                e[1],
                -(e[0].updated_at.timestamp() if e[0].updated_at else 0.0),
                e[0].offer_id,
            )
        )
        total_out = len(matched)
        page = matched[offset : offset + limit]
        items_out = [
            _pack_lookup_item(
                snap,
                e[0],
                sort_price=e[0].unit_price or e[0].total_price or e[0].source_raw_price,
                sort_price_field=(
                    "unit_price"
                    if e[0].unit_price is not None
                    else ("total_price" if e[0].total_price is not None else ("source.raw_price" if e[0].source_raw_price is not None else None))
                ),
                match_tier=e[1],
            )
            for e in page
        ]

    return {
        "items": items_out,
        "grouped_lanes": grouped_lanes,
        "total": total_out,
        "total_all_bases": len(matched),
        "excluded_no_comparable_price": excluded_no_comparable_price,
        "hidden_alcohol_count": hidden_alcohol_count,
        "mixed_vat_warning": mixed_vat_warning,
        "sort": sort,
        "price_basis_target": price_basis_target,
        "city_code": city_norm,
        "scope": scope_norm,
        "query_meta": {
            "query": q_clean,
            "accent_used": "exact" if use_accent_exact else "folded",
            "query_has_diacritic": q_has_diacritic,
            "folded_fallback_count": folded_fallback_count,
            "disambiguation_chips": disambiguation_chips,
            "alcohol_ratio": round(alcohol_ratio, 3),
        },
        "limit": limit,
        "offset": offset,
    }


def _name_overlap_ratio(a: IndexedOffer, b: IndexedOffer) -> float:
    ta = set(_strip_noise_for_size(a.name_nfc_tokens))
    tb = set(_strip_noise_for_size(b.name_nfc_tokens))
    if a.brand_nfc_low:
        b_toks = set(tokenize_nfc(a.brand))
        ta -= b_toks
        tb -= b_toks
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    return len(inter) / min(len(ta), len(tb))


def _alternative_sort_key(cand: IndexedOffer) -> tuple[int, Decimal, str]:
    # Prefer derived comparable price, else listed price; keep deterministic tie-breaker.
    if cand.price_vat_basis == PriceVatBasis.EXCLUDED_VAT and cand.unit_price is not None:
        return (0, cand.derived_base_excl or cand.unit_price, cand.offer_id)
    if cand.price_vat_basis == PriceVatBasis.INCLUDED_VAT and cand.total_price is not None:
        return (1, cand.derived_base_incl or cand.total_price, cand.offer_id)
    if cand.price_vat_basis == PriceVatBasis.UNKNOWN and cand.source_raw_price is not None:
        return (2, cand.derived_base_raw or cand.source_raw_price, cand.offer_id)
    return (3, Decimal("999999999999999"), cand.offer_id)


def get_offer_alternatives(
    db: Session,
    offer_id: str,
    *,
    city_code: str | None = None,
    limit: int = 20,
) -> dict[str, Any] | None:
    snap = get_snapshot(db)
    target = snap.offers_by_id.get(offer_id)
    if target is None:
        return None
    city_norm = (city_code or target.city_code).upper()

    strong: list[tuple[float, IndexedOffer, str]] = []
    same_cat: list[tuple[Decimal, IndexedOffer, str]] = []
    seen_dedupe: set[str] = set()

    if city_norm == "ALL":
        seen_dedupe.add(target.dedupe_sku_key)

    pool_indices: set[int] = set()
    if target.brand_slug and target.category_code:
        pool_indices.update(snap.by_brand_cat.get((target.brand_slug, target.category_code), []))
    if target.category_code:
        pool_indices.update(snap.by_category.get(target.category_code, []))

    for idx in sorted(pool_indices):
        cand = snap.offers[idx]
        if cand.offer_id == target.offer_id:
            continue
        if city_norm != "ALL" and cand.city_code != city_norm:
            continue
        if city_norm == "ALL" and cand.dedupe_sku_key in seen_dedupe:
            continue

        same_brand = bool(target.brand_slug and cand.brand_slug == target.brand_slug)
        same_base_unit = bool(
            target.derived_base_unit and cand.derived_base_unit and target.derived_base_unit == cand.derived_base_unit
        )
        same_exact_qty = bool(
            same_base_unit and target.base_qty is not None and cand.base_qty is not None and target.base_qty == cand.base_qty
        )
        overlap = _name_overlap_ratio(target, cand)

        # Check conflicting variant qualifiers on same-brand offers (e.g., Anchor butter vs Anchor cheese, Monin dâu vs đào).
        t_quals = (set(target.name_nfc_tokens) & _VARIANT_QUALIFIERS)
        c_quals = (set(cand.name_nfc_tokens) & _VARIANT_QUALIFIERS)
        has_conflict = bool(t_quals and c_quals and t_quals != c_quals and overlap < 0.65)

        if same_brand and (same_exact_qty or same_base_unit) and overlap >= 0.55 and not has_conflict:
            note = "Cùng hãng & cùng quy cách" if same_exact_qty else "Cùng hãng (khác quy cách — xem giá/đv cơ sở)"
            strong.append((overlap, cand, note))
            if city_norm == "ALL":
                seen_dedupe.add(cand.dedupe_sku_key)
        elif cand.price_vat_basis != PriceVatBasis.NO_PRICE and (same_base_unit or (not target.derived_base_unit and cand.unit == target.unit)):
            if has_conflict and not same_brand:
                continue
            price_num = (
                cand.derived_base_excl
                or cand.derived_base_incl
                or cand.derived_base_raw
                or cand.unit_price
                or cand.total_price
                or cand.source_raw_price
                or Decimal("999999999999999")
            )
            note = (
                "Cùng hãng nhưng khác biến thể / hương vị — kiểm tra trước khi thay"
                if same_brand
                else "Cùng danh mục"
            )
            same_cat.append((price_num, cand, note))

    # Group strong matches safely by VAT basis compatibility with target
    strong.sort(key=lambda x: (-x[0], _alternative_sort_key(x[1])))
    same_cat.sort(key=lambda x: (0 if x[1].price_vat_basis == target.price_vat_basis else 1, x[0], x[1].offer_id))

    def _pack_alt(cand: IndexedOffer, note: str) -> dict[str, Any]:
        same_basis = cand.price_vat_basis == target.price_vat_basis and cand.price_vat_basis in (
            PriceVatBasis.EXCLUDED_VAT,
            PriceVatBasis.INCLUDED_VAT,
        )
        # Also allow excluded_vat with verified vat_rate vs included_vat via total_price!
        vat_ok = False
        cmp_basis: str | None = None
        delta_base: Decimal | None = None
        delta_pct: Decimal | None = None

        if target.derived_base_unit and cand.derived_base_unit == target.derived_base_unit:
            if target.price_vat_basis == PriceVatBasis.EXCLUDED_VAT and cand.price_vat_basis == PriceVatBasis.EXCLUDED_VAT:
                if target.derived_base_excl and cand.derived_base_excl:
                    vat_ok, cmp_basis = True, "excluded_vat"
                    delta_base = cand.derived_base_excl - target.derived_base_excl
                    delta_pct = (delta_base / target.derived_base_excl) * Decimal(100)
            elif target.derived_base_incl and cand.derived_base_incl and target.price_vat_basis in (
                PriceVatBasis.INCLUDED_VAT,
                PriceVatBasis.EXCLUDED_VAT,
            ) and cand.price_vat_basis in (PriceVatBasis.INCLUDED_VAT, PriceVatBasis.EXCLUDED_VAT):
                # Only compare included if BOTH are included OR verified total_price exists on both.
                if (
                    target.price_vat_basis == PriceVatBasis.INCLUDED_VAT
                    or target.vat_rate is not None
                ) and (
                    cand.price_vat_basis == PriceVatBasis.INCLUDED_VAT
                    or cand.vat_rate is not None
                ):
                    vat_ok, cmp_basis = True, "included_vat"
                    delta_base = cand.derived_base_incl - target.derived_base_incl
                    delta_pct = (delta_base / target.derived_base_incl) * Decimal(100)

        packed = _pack_lookup_item(snap, cand, preferred_basis=cmp_basis)
        packed["comparison"] = {
            "note_vi": note,
            "same_vat_basis": same_basis,
            "vat_compatible": vat_ok,
            "compared_basis": cmp_basis,
            "delta_per_base": format_decimal(delta_base.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)) if delta_base is not None else None,
            "delta_pct": format_decimal(delta_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if delta_pct is not None else None,
            "base_unit": target.derived_base_unit if vat_ok else None,
        }
        return packed

    return {
        "offer_id": target.offer_id,
        "city_code": city_norm,
        "target_vat_basis": str(target.price_vat_basis),
        "target_base_unit": target.derived_base_unit,
        "strong_matches": [_pack_alt(c, n) for _, c, n in strong[:limit]],
        "same_category_candidates": [_pack_alt(c, n) for _, c, n in same_cat[:limit]],
        "strong_total": len(strong),
        "same_category_total": len(same_cat),
    }


def _normalize_menu_unit(raw_unit: str | None) -> str | None:
    if not raw_unit:
        return None
    low = normalize_nfc_lower(raw_unit)
    if low in _EXTRA_UNIT_MAP:
        return _EXTRA_UNIT_MAP[low]
    try:
        return str(normalize_unit(low))
    except Exception:
        pass
    try:
        return str(normalize_net_content_unit(low))
    except Exception:
        return None


def _evaluate_vat_compatibility(menu_vat_basis: str, cand: IndexedOffer) -> tuple[bool, Decimal | None, str | None, str | None]:
    """Return (vat_ok, comparable_item_price, compared_basis, reason_vi)."""
    if cand.price_vat_basis == PriceVatBasis.NO_PRICE:
        return False, None, None, "NCC chưa công bố giá"
    if menu_vat_basis == "unknown":
        return False, None, None, "Chưa chọn cơ sở VAT của giá COGS hiện tại"
    if cand.price_vat_basis == PriceVatBasis.UNKNOWN:
        return False, None, None, "NCC chưa công bố giá đã/chưa gồm VAT"
    if menu_vat_basis == "excluded_vat":
        if cand.price_vat_basis == PriceVatBasis.EXCLUDED_VAT and cand.unit_price is not None:
            return True, cand.unit_price, "excluded_vat", None
        return False, None, None, "Menu chưa VAT · NCC ghi đã gồm VAT (không rõ %, không tự chia thuế)"
    if menu_vat_basis == "included_vat":
        if cand.price_vat_basis == PriceVatBasis.INCLUDED_VAT and cand.total_price is not None:
            note = "Cùng cơ sở đã gồm VAT (chưa rõ % thuế của NCC)" if cand.vat_rate is None else None
            return True, cand.total_price, "included_vat", note
        if cand.price_vat_basis == PriceVatBasis.EXCLUDED_VAT and cand.total_price is not None and cand.vat_rate is not None:
            return True, cand.total_price, "included_vat", f"Dùng tổng giá đã cộng VAT {cand.vat_rate}% từ API"
        return False, None, None, "Menu đã VAT · NCC ghi chưa VAT nhưng không rõ % thuế"
    return False, None, None, "Cơ sở VAT không tương thích"


def _evaluate_unit_compatibility(
    menu_qty: Decimal | None,
    menu_unit_norm: str | None,
    cand: IndexedOffer,
) -> tuple[str, Decimal | None, Decimal | None, str | None, str | None]:
    """Return (compat_kind, menu_base_qty, cand_base_qty, base_unit_label, reason_vi).

    compat_kind in {"exact_base", "same_container_unknown_size", "mismatch"}
    """
    if not menu_unit_norm or menu_qty is None or menu_qty <= 0:
        return "mismatch", None, None, None, "Thiếu số lượng hoặc đơn vị quy cách của món menu"

    if menu_unit_norm in (_MASS_UNITS | _VOL_UNITS):
        m_base, m_bu = _compute_base_qty(menu_unit_norm, float(menu_qty), menu_unit_norm)
        if m_base is None or m_bu is None:
            return "mismatch", None, None, None, "Không đọc được quy cách menu"
        if cand.base_qty is None or cand.derived_base_unit is None:
            return "mismatch", m_base, None, m_bu, f"Menu tính theo {m_bu} nhưng NCC chỉ ghi '{cand.unit}' (thiếu khối lượng/dung tích)"
        if m_bu != cand.derived_base_unit:
            return "mismatch", m_base, cand.base_qty, m_bu, f"Lệch hệ đo ({m_bu} vs {cand.derived_base_unit}) — không tự quy đổi tỷ trọng"
        return "exact_base", m_base, cand.base_qty, m_bu, None

    # Countable container unit (box, carton, bottle, pack, pcs, ...)
    if cand.unit == menu_unit_norm:
        if cand.base_qty is not None:
            # Menu gave no weight/volume inside container, so refuse fake saving.
            if cand.net_content_value is not None and cand.net_content_unit is not None:
                return (
                    "same_container_unknown_size",
                    menu_qty,
                    Decimal(1),
                    cand.unit,
                    f"Menu ghi '{menu_unit_norm}' không rõ dung tích · NCC bán {cand.net_content_value:g} {cand.net_content_unit}",
                )
        return (
            "same_container_unknown_size",
            menu_qty,
            Decimal(1),
            cand.unit,
            f"Cùng đơn vị đếm '{menu_unit_norm}' nhưng chưa rõ dung tích/quy cách — cần xác nhận",
        )
    return "mismatch", None, None, None, f"Lệch đơn vị ({menu_unit_norm} vs {cand.unit})"


def _variant_confidence(
    item_name: str,
    menu_nfc_core: tuple[str, ...],
    menu_fold_core: tuple[str, ...],
    menu_has_accent: bool,
    cand: IndexedOffer,
) -> tuple[str, str | None]:
    """Return ('high' | 'low', caution_note)."""
    if not menu_fold_core:
        return "low", "Tên món quá ngắn để xác nhận khớp biến thể"

    cand_nfc_set = cand.name_brand_nfc_set
    cand_fold_set = cand.name_brand_folded_set
    menu_nfc_set = set(menu_nfc_core)
    menu_fold_set = set(menu_fold_core)

    if menu_has_accent:
        if not menu_nfc_set.issubset(cand_nfc_set):
            return "low", "Không khớp đầy đủ dấu tiếng Việt với tên SP"
    else:
        if not menu_fold_set.issubset(cand_fold_set):
            return "low", "Không khớp đầy đủ từ khóa sản phẩm"
        # Detect tone collision when user typed ASCII like "bo" matching "bò" vs "bơ".
        if any(t in ("bo", "dau", "ca", "mo", "dao") for t in menu_fold_set):
            return "low", "Từ khóa không dấu dễ nhầm nghĩa (vd: bơ/bò, đậu/dầu) — hãy gõ có dấu để xác nhận"

    # Guard against derived/flavored products (e.g. searching "Bơ lạt" matching "Brownie Butter Syrup").
    extra_noise = (cand.name_brand_nfc_set & _DERIVED_NOISE_TOKENS) - menu_nfc_set
    if extra_noise:
        return "low", f"Sản phẩm có từ khóa biến thể khác ({', '.join(sorted(extra_noise)[:2])}) — cần kiểm tra tay"

    # Guard against extra flavor/qualifier words inside product name when user gave a specific product.
    cand_name_quals = (set(cand.name_nfc_tokens) & _VARIANT_QUALIFIERS) - menu_nfc_set
    menu_quals = menu_nfc_set & _VARIANT_QUALIFIERS
    # If menu explicitly stated a qualifier (e.g. "lạt") and product has an opposite/extra qualifier (e.g. "mặn", "tỏi").
    if menu_quals and cand_name_quals:
        return "low", f"Tên SP chứa thêm thuộc tính ({', '.join(sorted(cand_name_quals)[:2])}) — cần xác nhận cùng loại"

    # Check how much of candidate name matches menu (avoid overly short generic query like "sữa" auto-picking "sữa đặc").
    if len(menu_nfc_core) == 1 and len(cand.name_nfc_tokens) >= 4:
        return "low", "Từ khóa menu khá chung chung (1 từ) — cần xác nhận đúng loại/thương hiệu"

    return "high", None


def match_menu_items(
    db: Session,
    *,
    items: list[dict[str, Any]],
    city_code: str = "HCM",
    menu_vat_basis: str = "excluded_vat",
    approved_only: bool = True,
    include_alcohol: bool = False,
) -> dict[str, Any]:
    snap = get_snapshot(db)
    city_norm = city_code.upper()

    results: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    verified_total_saving = Decimal(0)
    total_current_cogs_matched = Decimal(0)

    for raw in items:
        row_id = str(raw.get("row_id", ""))
        item_name = str(raw.get("item_name", "")).strip()
        current_cogs = _to_dec(raw.get("current_cogs"))
        current_qty = _to_dec(raw.get("current_qty"))
        if current_qty is None:
            current_qty = Decimal(1)
        current_unit_raw = raw.get("current_unit")
        menu_unit_norm = _normalize_menu_unit(current_unit_raw)
        cat_filter = str(raw["category_code"]).lower() if raw.get("category_code") else None
        current_supplier = (str(raw.get("current_supplier")).strip() if raw.get("current_supplier") else None) or None

        menu_nfc_all = tokenize_nfc(item_name)
        menu_fold_all = tokenize_folded(item_name)
        menu_nfc_core = _strip_noise_for_size(menu_nfc_all) or menu_nfc_all
        menu_fold_core = _strip_noise_for_size(menu_fold_all) or menu_fold_all
        menu_has_accent = has_vi_diacritic(item_name)

        cand_indices = _candidate_indices_for_query(snap, menu_fold_core) if menu_fold_core else []

        # Also attempt soft fallback (drop non-essential tokens if 0 strict hits) so user sees why / gets leads.
        if not cand_indices and len(menu_fold_core) >= 3:
            # Recall by union of top rarest tokens present in inverted index.
            scored_hits: Counter[int] = Counter()
            for tok in menu_fold_core:
                postings = snap.folded_inverted.get(tok, [])
                if postings and len(postings) < 4000:
                    for idx in postings:
                        scored_hits[idx] += 1
            cand_indices = [idx for idx, cnt in scored_hits.most_common(150) if cnt >= max(2, len(menu_fold_core) - 1)]

        candidates_evaluated: list[dict[str, Any]] = []
        seen_dedupe: set[str] = set()

        for idx in cand_indices:
            cand = snap.offers[idx]
            if city_norm != "ALL" and cand.city_code != city_norm:
                continue
            if approved_only and cand.category_review_status != "approved":
                continue
            if not include_alcohol and cand.is_alcohol:
                continue
            if cat_filter and cand.category_code != cat_filter:
                continue
            tier = _match_offer_query(
                cand,
                q_nfc_tokens=menu_nfc_core,
                q_fold_tokens=menu_fold_core,
                use_accent_exact=menu_has_accent,
            )
            if tier is None:
                continue
            if city_norm == "ALL":
                if cand.dedupe_sku_key in seen_dedupe:
                    continue
                seen_dedupe.add(cand.dedupe_sku_key)

            v_conf, v_note = _variant_confidence(item_name, menu_nfc_core, menu_fold_core, menu_has_accent, cand)
            vat_ok, comp_item_price, comp_basis, vat_note = _evaluate_vat_compatibility(menu_vat_basis, cand)
            unit_kind, m_base_qty, c_base_qty, base_unit_lbl, unit_note = _evaluate_unit_compatibility(
                current_qty, menu_unit_norm, cand
            )

            cand_status = "comparable_only"
            saving_amount: Decimal | None = None
            saving_pct: Decimal | None = None
            cand_norm_price: Decimal | None = None
            cur_norm_price: Decimal | None = None
            reason_vi: str | None = None

            if current_cogs is None or current_cogs <= 0:
                cand_status = "comparable_only"
                reason_vi = "Chưa có giá COGS hợp lệ để tính chênh lệch"
            elif cand.price_vat_basis == PriceVatBasis.NO_PRICE:
                cand_status = "comparable_only"
                reason_vi = "NCC chưa công bố giá — liên hệ trực tiếp"
            elif not vat_ok or comp_item_price is None:
                cand_status = "ambiguous_vat"
                reason_vi = vat_note
            elif unit_kind == "mismatch" or m_base_qty is None or c_base_qty is None:
                cand_status = "unit_mismatch"
                reason_vi = unit_note
            elif unit_kind == "same_container_unknown_size":
                cand_status = "comparable_only"
                reason_vi = unit_note
            elif v_conf != "high":
                cand_status = "comparable_only"
                reason_vi = v_note
            else:
                # 100% verified apples-to-apples Decimal comparison (avoid premature intermediate rounding!).
                exact_offer_cost = (comp_item_price * m_base_qty) / c_base_qty
                saving_amount = (current_cogs - exact_offer_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
                cur_norm_price = (current_cogs / m_base_qty).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
                cand_norm_price = (comp_item_price / c_base_qty).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
                saving_pct = ((saving_amount / current_cogs) * Decimal(100)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if saving_amount > 0:
                    cand_status = "cheaper_found"
                    reason_vi = vat_note  # e.g. "Cùng cơ sở đã gồm VAT (chưa rõ % thuế)" if any
                elif saving_amount == 0:
                    cand_status = "comparable_only"
                    reason_vi = "Bằng giá COGS hiện tại"
                else:
                    cand_status = "higher_only"
                    reason_vi = "Cao hơn giá COGS hiện tại"

            packed = _pack_lookup_item(
                snap,
                cand,
                preferred_basis=comp_basis,
                sort_price=comp_item_price or cand.unit_price or cand.total_price or cand.source_raw_price,
            )
            packed["match_eval"] = {
                "status": cand_status,
                "vat_compatible": vat_ok,
                "compared_basis": comp_basis,
                "unit_compat_kind": unit_kind,
                "variant_confidence": v_conf,
                "base_unit": base_unit_lbl,
                "current_unit_price_per_base": format_decimal(cur_norm_price),
                "offer_unit_price_per_base": format_decimal(cand_norm_price),
                "saving_amount": format_decimal(saving_amount),
                "saving_pct": format_decimal(saving_pct),
                "reason_vi": reason_vi,
            }
            cand_is_no_price = cand.price_vat_basis == PriceVatBasis.NO_PRICE
            status_rank = (
                5
                if cand_is_no_price
                else {
                    "cheaper_found": 0,
                    "higher_only": 1,
                    "ambiguous_vat": 2,
                    "comparable_only": 3,
                    "unit_mismatch": 4,
                }[cand_status]
            )
            candidates_evaluated.append(
                {
                    "_rank": (
                        status_rank,
                        0 if v_conf == "high" else 1,
                        -(saving_amount if (cand_status == "cheaper_found" and saving_amount is not None) else Decimal(-999999999)),
                        cand_norm_price if cand_norm_price is not None else Decimal("999999999999"),
                        tier,
                        cand.offer_id,
                    ),
                    "data": packed,
                }
            )

        candidates_evaluated.sort(key=lambda x: x["_rank"])
        # Limit returned alternatives per row to top 8 so payloads stay lean while ALWAYS picking the cheapest across all 35,993 rows.
        top_cands = [x["data"] for x in candidates_evaluated[:8]]

        if not top_cands:
            row_status = "no_match"
            best = None
            row_reason = (
                f"Không tìm thấy sản phẩm khớp '{item_name}' tại {city_norm}"
                + ("" if include_alcohol else " (đang ẩn danh mục Rượu)")
            )
            saving_val: Decimal | None = None
            saving_pct_val: Decimal | None = None
        else:
            best = top_cands[0]
            ev = best["match_eval"]
            row_status = ev["status"]
            row_reason = ev["reason_vi"]
            if row_status == "cheaper_found" and ev["saving_amount"] is not None:
                saving_val = Decimal(ev["saving_amount"])
                saving_pct_val = Decimal(ev["saving_pct"]) if ev["saving_pct"] is not None else None
                verified_total_saving += saving_val
                if current_cogs is not None:
                    total_current_cogs_matched += current_cogs
            else:
                saving_val = None
                saving_pct_val = None

        status_counts[row_status] += 1
        results.append(
            {
                "row_id": row_id,
                "item_name": item_name,
                "current_cogs": format_decimal(current_cogs),
                "current_qty": format_decimal(current_qty),
                "current_unit": current_unit_raw,
                "current_unit_norm": menu_unit_norm,
                "current_supplier": current_supplier,
                "match_status": row_status,
                "reason_vi": row_reason,
                "verified_saving_amount": format_decimal(saving_val),
                "verified_saving_pct": format_decimal(saving_pct_val),
                "candidate_count_total": len(candidates_evaluated),
                "best_candidate": best,
                "candidates": top_cands,
            }
        )

    unverified_count = (
        status_counts.get("ambiguous_vat", 0)
        + status_counts.get("unit_mismatch", 0)
        + status_counts.get("comparable_only", 0)
    )
    return {
        "city_code": city_norm,
        "menu_vat_basis": menu_vat_basis,
        "approved_only": approved_only,
        "include_alcohol": include_alcohol,
        "summary": {
            "total_rows": len(results),
            "cheaper_found": status_counts.get("cheaper_found", 0),
            "comparable_only": status_counts.get("comparable_only", 0),
            "higher_only": status_counts.get("higher_only", 0),
            "ambiguous_vat": status_counts.get("ambiguous_vat", 0),
            "unit_mismatch": status_counts.get("unit_mismatch", 0),
            "no_match": status_counts.get("no_match", 0),
            "verified_total_saving": format_decimal(verified_total_saving),
            "verified_total_current_cogs": format_decimal(total_current_cogs_matched),
            "unverified_count": unverified_count,
        },
        "results": results,
    }
