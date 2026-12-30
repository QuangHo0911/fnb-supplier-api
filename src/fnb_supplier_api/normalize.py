from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import ipaddress
import posixpath
import re
import unicodedata
from typing import Any
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from .enums import ALLOWED_VAT_RATES, CityCode, NetContentUnit, PriceVatBasis, UnitCode, VatStatus

# Exact money precision: exact math with no integer rounding; cap non-terminating division at 4 decimal places.
MONEY_QUANT = Decimal("0.0001")
MONEY_MAX = Decimal("999999999999999.9999")

TRACKING_QUERY_PARAMS: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "yclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "spm",
        "msclkid",
        "zarsrc",
        "ttclid",
        "igshid",
        "_ga",
        "_gl",
    }
)

SECRET_QUERY_PARAMS: frozenset[str] = frozenset(
    {
        "token",
        "access_token",
        "access-token",
        "auth_token",
        "auth-token",
        "id_token",
        "id-token",
        "refresh_token",
        "refresh-token",
        "session_token",
        "sessiontoken",
        "oauth_token",
        "api_key",
        "api-key",
        "apikey",
        "x-api-key",
        "x_api_key",
        "api_secret",
        "key",
        "secret",
        "client_secret",
        "private_key",
        "signature",
        "sig",
        "session",
        "session_id",
        "sessionid",
        "sid",
        "phpsessid",
        "jsessionid",
        "cookie",
        "password",
        "passwd",
        "pass",
        "pwd",
        "jwt",
        "bearer",
        "auth",
        "authorization",
        "csrf",
        "csrftoken",
        "x-amz-signature",
        "x-amz-security-token",
        "x-amz-credential",
        "x-goog-signature",
        "x-goog-credential",
    }
)

_SENSITIVE_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "api_key",
        "apikey",
        "token",
        "access_token",
        "refresh_token",
        "password",
        "secret",
        "headers",
    }
)

_CITY_ALIASES: dict[str, CityCode] = {
    "hcm": CityCode.HCM,
    "hcmc": CityCode.HCM,
    "tp hcm": CityCode.HCM,
    "tp.hcm": CityCode.HCM,
    "tp. hcm": CityCode.HCM,
    "tp-hcm": CityCode.HCM,
    "tphcm": CityCode.HCM,
    "ho chi minh": CityCode.HCM,
    "ho chi minh city": CityCode.HCM,
    "tp ho chi minh": CityCode.HCM,
    "tp. ho chi minh": CityCode.HCM,
    "thanh pho ho chi minh": CityCode.HCM,
    "sai gon": CityCode.HCM,
    "saigon": CityCode.HCM,
    "sg": CityCode.HCM,
    "han": CityCode.HAN,
    "hn": CityCode.HAN,
    "ha noi": CityCode.HAN,
    "tp ha noi": CityCode.HAN,
    "tp.ha noi": CityCode.HAN,
    "tp. ha noi": CityCode.HAN,
    "tp-ha noi": CityCode.HAN,
    "thanh pho ha noi": CityCode.HAN,
    "hanoi": CityCode.HAN,
    "hanoi city": CityCode.HAN,
    "dad": CityCode.DAD,
    "dn": CityCode.DAD,
    "da nang": CityCode.DAD,
    "tp da nang": CityCode.DAD,
    "tp.da nang": CityCode.DAD,
    "tp. da nang": CityCode.DAD,
    "tp-da nang": CityCode.DAD,
    "thanh pho da nang": CityCode.DAD,
    "danang": CityCode.DAD,
    "da nang city": CityCode.DAD,
}

# Tone-aware Vietnamese unit lookup FIRST so "cân" (kg) != "can" (can), "lô" (batch) != "lọ" (jar).
_UNIT_EXACT_VI: dict[str, UnitCode] = {
    "cân": UnitCode.KG,
    "lọ": UnitCode.JAR,
    "hũ": UnitCode.JAR,
    "hộp": UnitCode.BOX,
    "lon": UnitCode.CAN,
    "can": UnitCode.CAN,
    "bó": UnitCode.BUNCH,
    "mớ": UnitCode.BUNCH,
    "nải": UnitCode.BUNCH,
    "bình": UnitCode.BOTTLE,
    "chai": UnitCode.BOTTLE,
    "gói": UnitCode.PACK,
    "lốc": UnitCode.PACK,
    "túi": UnitCode.BAG,
    "bịch": UnitCode.BAG,
    "bao": UnitCode.BAG,
    "thùng": UnitCode.CARTON,
    "két": UnitCode.CARTON,
    "khay": UnitCode.TRAY,
    "vỉ": UnitCode.TRAY,
    "xô": UnitCode.PAIL,
    "khối": UnitCode.BLOCK,
    "cuộn": UnitCode.ROLL,
    "bộ": UnitCode.SET,
    "cái": UnitCode.PCS,
    "con": UnitCode.PCS,
    "quả": UnitCode.PCS,
    "trái": UnitCode.PCS,
    "ổ": UnitCode.PCS,
    "cây": UnitCode.PCS,
    "củ": UnitCode.PCS,
    "lít": UnitCode.L,
    "kí": UnitCode.KG,
    "ký": UnitCode.KG,
    "kg": UnitCode.KG,
    "g": UnitCode.G,
    "gr": UnitCode.G,
    "gam": UnitCode.G,
    "ml": UnitCode.ML,
    "l": UnitCode.L,
}

_UNIT_FALLBACK_ASCII: dict[str, UnitCode] = {
    "ml": UnitCode.ML,
    "milliliter": UnitCode.ML,
    "milliliters": UnitCode.ML,
    "millilitre": UnitCode.ML,
    "l": UnitCode.L,
    "lit": UnitCode.L,
    "liter": UnitCode.L,
    "liters": UnitCode.L,
    "litre": UnitCode.L,
    "litres": UnitCode.L,
    "g": UnitCode.G,
    "gr": UnitCode.G,
    "gam": UnitCode.G,
    "gram": UnitCode.G,
    "grams": UnitCode.G,
    "kg": UnitCode.KG,
    "kilogram": UnitCode.KG,
    "kilograms": UnitCode.KG,
    "ky": UnitCode.KG,
    "ki": UnitCode.KG,
    "can": UnitCode.CAN,
    "cans": UnitCode.CAN,
    "tin": UnitCode.CAN,
    "lon": UnitCode.CAN,
    "bottle": UnitCode.BOTTLE,
    "bottles": UnitCode.BOTTLE,
    "chai": UnitCode.BOTTLE,
    "binh": UnitCode.BOTTLE,
    "jar": UnitCode.JAR,
    "jars": UnitCode.JAR,
    "hu": UnitCode.JAR,
    "pack": UnitCode.PACK,
    "packs": UnitCode.PACK,
    "packet": UnitCode.PACK,
    "goi": UnitCode.PACK,
    "loc": UnitCode.PACK,
    "tui": UnitCode.BAG,
    "bich": UnitCode.BAG,
    "bag": UnitCode.BAG,
    "bags": UnitCode.BAG,
    "bao": UnitCode.BAG,
    "box": UnitCode.BOX,
    "boxes": UnitCode.BOX,
    "hop": UnitCode.BOX,
    "carton": UnitCode.CARTON,
    "cartons": UnitCode.CARTON,
    "case": UnitCode.CARTON,
    "cases": UnitCode.CARTON,
    "thung": UnitCode.CARTON,
    "ket": UnitCode.CARTON,
    "bunch": UnitCode.BUNCH,
    "bunches": UnitCode.BUNCH,
    "bo": UnitCode.BUNCH,
    "mo": UnitCode.BUNCH,
    "nai": UnitCode.BUNCH,
    "tray": UnitCode.TRAY,
    "trays": UnitCode.TRAY,
    "khay": UnitCode.TRAY,
    "vi": UnitCode.TRAY,
    "pail": UnitCode.PAIL,
    "pails": UnitCode.PAIL,
    "xo": UnitCode.PAIL,
    "block": UnitCode.BLOCK,
    "blocks": UnitCode.BLOCK,
    "khoi": UnitCode.BLOCK,
    "roll": UnitCode.ROLL,
    "rolls": UnitCode.ROLL,
    "cuon": UnitCode.ROLL,
    "set": UnitCode.SET,
    "sets": UnitCode.SET,
    "pcs": UnitCode.PCS,
    "pc": UnitCode.PCS,
    "piece": UnitCode.PCS,
    "pieces": UnitCode.PCS,
    "cai": UnitCode.PCS,
    "con": UnitCode.PCS,
    "qua": UnitCode.PCS,
    "trai": UnitCode.PCS,
    "cay": UnitCode.PCS,
    "cu": UnitCode.PCS,
}

# Disallow "lo" (could be "lô" = lot) from falling back to JAR.
_UNIT_BLOCKED_AMBIGUOUS: frozenset[str] = frozenset({"lô", "lạng", "tấn", "dozen"})

_NET_UNIT_ALIASES: dict[str, NetContentUnit] = {
    "ml": NetContentUnit.ML,
    "milliliter": NetContentUnit.ML,
    "milliliters": NetContentUnit.ML,
    "millilitre": NetContentUnit.ML,
    "l": NetContentUnit.L,
    "lit": NetContentUnit.L,
    "liter": NetContentUnit.L,
    "liters": NetContentUnit.L,
    "litre": NetContentUnit.L,
    "g": NetContentUnit.G,
    "gr": NetContentUnit.G,
    "gam": NetContentUnit.G,
    "gram": NetContentUnit.G,
    "grams": NetContentUnit.G,
    "kg": NetContentUnit.KG,
    "ky": NetContentUnit.KG,
    "ki": NetContentUnit.KG,
    "kilogram": NetContentUnit.KG,
    "kilograms": NetContentUnit.KG,
}

_PHONE_MOBILE_OR_LANDLINE_RE = re.compile(r"^\+84(?:[35789]\d{8}|2\d{9})$")
_PHONE_HOTLINE_RE = re.compile(r"^(?:1800|1900)(?:\d{4}|\d{6})$")
_PHONE_EXT_RE = re.compile(r"\s*(?:ext\.?|x|#|nhanh|so le)\s*\d+$", re.IGNORECASE)
_TAX_CODE_LABEL_RE = re.compile(r"\b(?:mst|mã\s*số\s*thuế|ma\s*so\s*thue|tax\s*(?:id|code))\b", re.IGNORECASE)
_TAX_CODE_DIGITS_RE = re.compile(r"^\d{10}(?:-\d{3})?$|^\d{13}$")
_CTRL_OR_SPACE_RE = re.compile(r"[\s\x00-\x1f\x7f\\]")
_WHITESPACE_RE = re.compile(r"\s+")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_INT_HOST_RE = re.compile(r"^(?:\d+|0x[0-9a-f]+)$", re.IGNORECASE)
_MATRIX_SECRET_RE = re.compile(r";([a-z0-9_\-]+)=", re.IGNORECASE)
_BRACKET_BASE_RE = re.compile(r"^([a-z0-9_\-]+)\[([a-z0-9_\-]+)\]$", re.IGNORECASE)

# Homoglyph map for Cyrillic / Greek lookalikes used in blocklist bypass attacks.
_CONFUSABLE_MAP = str.maketrans(
    {
        "\u0410": "A", "\u0430": "a",
        "\u0412": "B", "\u0432": "b",
        "\u0421": "C", "\u0441": "c",
        "\u0415": "E", "\u0435": "e",
        "\u041d": "H", "\u043d": "h",
        "\u041a": "K", "\u043a": "k",
        "\u041c": "M", "\u043c": "m",
        "\u041e": "O", "\u043e": "o",
        "\u0420": "P", "\u0440": "p",
        "\u0422": "T", "\u0442": "t",
        "\u0425": "X", "\u0445": "x",
        "\u0391": "A", "\u03b1": "a",
        "\u0395": "E", "\u03b5": "e",
        "\u039f": "O", "\u03bf": "o",
    }
)


class NormalizationError(ValueError):
    """Raised when a value cannot be normalized safely."""


class UrlValidationError(ValueError):
    """Raised when a URL fails hygiene or secret-leak checks."""


def strip_invisible_chars(text: str) -> str:
    """Remove Unicode format (Cf), control (Cc), and blank filler chars."""
    out: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Cc") or ch in ("\u3164", "\u2800", "\u115f", "\u1160", "\uffa0"):
            continue
        out.append(ch)
    return "".join(out)


def fold_for_blocklist(text: str) -> str:
    cleaned = strip_invisible_chars(unicodedata.normalize("NFKC", text))
    return cleaned.translate(_CONFUSABLE_MAP)


def normalize_vietnamese_search_text(text: str) -> str:
    nfc = strip_invisible_chars(unicodedata.normalize("NFC", text)).strip()
    replaced = nfc.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    ascii_ish = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", ascii_ish.lower()).strip()


def normalize_raw_category(raw_category: str) -> str:
    return _WHITESPACE_RE.sub(" ", strip_invisible_chars(unicodedata.normalize("NFC", raw_category))).strip()


def normalize_raw_category_key(raw_category: str) -> str:
    """Tone-PRESERVING lowercase NFC key so 'Bơ' != 'Bò' and 'Đậu' != 'Dầu'."""
    return normalize_raw_category(raw_category).lower()


def normalize_brand_slug(brand: str) -> str:
    cleaned = strip_invisible_chars(unicodedata.normalize("NFKC", brand)).strip()
    norm = normalize_vietnamese_search_text(cleaned)
    slug = _SLUG_NON_ALNUM_RE.sub("-", norm).strip("-")
    if slug:
        return slug
    # Deterministic non-empty slug for non-Latin brands (e.g., "味の素" -> "brand-xxxxxxxx").
    digest = hashlib.sha256(cleaned.lower().encode("utf-8")).hexdigest()[:8]
    return f"brand-{digest}"


def normalize_city_code(value: str) -> CityCode:
    raw = strip_invisible_chars(value).strip(" ,.;:")
    key = normalize_vietnamese_search_text(raw)
    city = _CITY_ALIASES.get(key)
    if city is None:
        raise NormalizationError(f"Unsupported city_code '{value}'. Expected HCM, HAN, or DAD.")
    return city


def looks_like_vn_tax_code(value: str) -> bool:
    """Detect Vietnamese tax codes (MST) accidentally supplied in a phone field."""
    raw = strip_invisible_chars(unicodedata.normalize("NFC", value)).strip()
    if not raw:
        return False
    if _TAX_CODE_LABEL_RE.search(raw):
        return True
    compact = re.sub(r"[\s.]", "", raw)
    return bool(_TAX_CODE_DIGITS_RE.match(compact))


def normalize_vn_phone(value: str) -> str:
    raw = strip_invisible_chars(unicodedata.normalize("NFC", value)).strip()
    if not raw:
        raise NormalizationError("Phone number is required.")
    if _TAX_CODE_LABEL_RE.search(raw):
        raise NormalizationError(f"Tax code (MST) is not a valid Vietnamese phone number '{value}'.")
    # Strip trailing extension markers (e.g. "ext 101", "#12").
    raw = _PHONE_EXT_RE.sub("", raw).strip()
    cleaned = re.sub(r"[\s.\-()]+", "", raw)
    if not cleaned:
        raise NormalizationError("Phone number is required.")
    if _PHONE_HOTLINE_RE.match(cleaned):
        return cleaned
    if cleaned.startswith("0084") and cleaned[4:].isdigit():
        cleaned = "+84" + cleaned[4:]
    elif cleaned.startswith("+840") and cleaned[4:].isdigit():
        cleaned = "+84" + cleaned[4:]
    elif cleaned.startswith("840") and cleaned[3:].isdigit():
        cleaned = "+84" + cleaned[3:]
    elif cleaned.startswith("0") and cleaned[1:].isdigit():
        cleaned = "+84" + cleaned[1:]
    elif cleaned.startswith("84") and cleaned.isdigit():
        cleaned = "+" + cleaned
    if not _PHONE_MOBILE_OR_LANDLINE_RE.match(cleaned):
        raise NormalizationError(f"Invalid Vietnamese phone number '{value}'.")
    return cleaned


def normalize_unit(value: str) -> UnitCode:
    raw_vi = _WHITESPACE_RE.sub(" ", strip_invisible_chars(unicodedata.normalize("NFC", value))).strip().lower()
    if raw_vi in _UNIT_BLOCKED_AMBIGUOUS:
        raise NormalizationError(f"Ambiguous or unsupported unit '{value}'.")
    if raw_vi in _UNIT_EXACT_VI:
        return _UNIT_EXACT_VI[raw_vi]
    ascii_key = normalize_vietnamese_search_text(raw_vi)
    unit = _UNIT_FALLBACK_ASCII.get(ascii_key)
    if unit is None:
        raise NormalizationError(f"Unsupported unit '{value}'.")
    return unit


def normalize_net_content_unit(value: str) -> NetContentUnit:
    key = normalize_vietnamese_search_text(value)
    unit = _NET_UNIT_ALIASES.get(key)
    if unit is None:
        raise NormalizationError(f"Unsupported net_content_unit '{value}'. Expected ml, l, g, or kg.")
    return unit


def _is_secret_key(raw_key: str) -> bool:
    key = raw_key
    for _ in range(3):
        decoded = unquote(key)
        if decoded == key:
            break
        key = decoded
    kl = strip_invisible_chars(key).strip().lower()
    if kl in SECRET_QUERY_PARAMS:
        return True
    m = _BRACKET_BASE_RE.match(kl)
    if m and (m.group(1) in SECRET_QUERY_PARAMS or m.group(2) in SECRET_QUERY_PARAMS):
        return True
    return False


def _is_forbidden_host(hostname: str) -> bool:
    host = hostname.strip(".").lower()
    if not host or "." not in host and host != "localhost":
        if _INT_HOST_RE.match(host):
            return True
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    if _INT_HOST_RE.match(host):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified


def _check_query_secrets(query_str: str) -> None:
    if not query_str:
        return
    for k, v in parse_qsl(query_str, keep_blank_values=True):
        if _is_secret_key(k):
            raise UrlValidationError(f"URL query parameter '{k.strip()}' looks like a secret/token and is forbidden.")
        # Detect nested redirect URLs containing secrets.
        v_decoded = unquote(v)
        if "://" in v_decoded:
            nested = urlsplit(v_decoded)
            if nested.query:
                for nk, _nv in parse_qsl(nested.query, keep_blank_values=True):
                    if _is_secret_key(nk):
                        raise UrlValidationError(f"Nested URL parameter '{nk.strip()}' contains a forbidden secret.")


def sanitize_and_validate_url(url: str) -> str:
    raw = strip_invisible_chars(url).strip()
    if not raw:
        raise UrlValidationError("URL cannot be empty.")
    if _CTRL_OR_SPACE_RE.search(raw):
        raise UrlValidationError("URL must not contain whitespace, backslashes, or control characters.")
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise UrlValidationError(f"URL scheme '{scheme or 'none'}' is forbidden; use http or https.")
    if "@" in parts.netloc:
        raise UrlValidationError("URL must not embed credentials.")
    hostname = parts.hostname
    if not hostname or hostname in (".", ".."):
        raise UrlValidationError("URL must include a valid hostname.")
    try:
        port = parts.port
    except ValueError as exc:
        raise UrlValidationError("URL contains an invalid port.") from exc

    # Reject internal/loopback/SSRF hostnames or IPs.
    if _is_forbidden_host(hostname):
        raise UrlValidationError(f"URL hostname '{hostname}' is not a public host.")

    # Punycode-normalize international domain names.
    try:
        ascii_host = hostname.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise UrlValidationError("URL hostname cannot be IDNA-encoded.") from exc

    if port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = f"[{ascii_host}]" if ":" in ascii_host else ascii_host
    else:
        host_fmt = f"[{ascii_host}]" if ":" in ascii_host else ascii_host
        netloc = f"{host_fmt}:{port}"

    # Reject semicolon matrix params that match secrets.
    decoded_path = unquote(parts.path)
    for m in _MATRIX_SECRET_RE.finditer(decoded_path):
        if _is_secret_key(m.group(1)):
            raise UrlValidationError(f"URL path parameter '{m.group(1)}' looks like a secret/token and is forbidden.")

    # Reject secret tokens embedded in #fragment.
    if parts.fragment:
        frag_decoded = unquote(parts.fragment)
        if "=" in frag_decoded:
            for fk, _fv in parse_qsl(frag_decoded, keep_blank_values=True):
                if _is_secret_key(fk):
                    raise UrlValidationError(f"URL fragment parameter '{fk}' looks like a secret/token and is forbidden.")

    _check_query_secrets(parts.query)

    kept_params: list[tuple[str, str]] = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        kl = k.strip().lower()
        if kl.startswith("utm_") or kl in TRACKING_QUERY_PARAMS:
            continue
        kept_params.append((k, v))
    kept_params.sort(key=lambda kv: (kv[0].lower(), kv[0], kv[1]))

    # Canonicalize path: collapse double slashes, resolve dot segments, unify "" with "/".
    collapsed = re.sub(r"/{2,}", "/", parts.path or "/")
    norm_path = posixpath.normpath(collapsed)
    if not norm_path.startswith("/"):
        norm_path = "/" + norm_path
    if norm_path != "/" and norm_path.endswith("/"):
        norm_path = norm_path.rstrip("/")

    query = urlencode(kept_params, doseq=True)
    return urlunsplit((scheme, netloc, norm_path, query, ""))


def redact_sensitive_payload(obj: Any) -> Any:
    """Recursively redact secrets/URL query params before storing raw_payload in quarantine."""
    if isinstance(obj, dict):
        redacted: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).strip().lower()
            if kl in _SENSITIVE_FIELD_NAMES:
                redacted[k] = "[REDACTED]"
            elif kl in ("url", "api_endpoint", "website_url") and isinstance(v, str):
                try:
                    redacted[k] = sanitize_and_validate_url(v)
                except UrlValidationError:
                    redacted[k] = "[REDACTED_URL]"
            else:
                redacted[k] = redact_sensitive_payload(v)
        return redacted
    if isinstance(obj, list):
        return [redact_sensitive_payload(item) for item in obj]
    return obj


def compute_source_key(source_sku: str | None, normalized_url: str | None, max_len: int = 160) -> str | None:
    if source_sku is not None and source_sku.strip():
        sku = strip_invisible_chars(unicodedata.normalize("NFC", source_sku)).strip()
        if sku:
            key = f"sku:{sku}"
            if len(key) > max_len:
                digest = hashlib.sha256(sku.encode("utf-8")).hexdigest()[:24]
                return f"sku_sha:{digest}"
            return key
    if normalized_url is not None and normalized_url.strip():
        digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:32]
        return f"url:{digest}"
    return None


def compute_supplier_dedupe_key(city_code: CityCode | str, name: str, phone: str | None) -> str:
    payload = f"{city_code}|{normalize_vietnamese_search_text(name)}|{phone or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _to_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise NormalizationError(f"Invalid decimal value '{value}'.") from exc


def quantize_money(value: Decimal) -> Decimal:
    """Keep exact decimal up to 4 places (only rounds non-terminating division beyond 4dp)."""
    if not value.is_finite():
        raise NormalizationError("Monetary value must be finite.")
    if value < 0 or value > MONEY_MAX:
        raise NormalizationError("Monetary value out of supported bounds.")
    # Only quantize if exponent has more than 4 fractional digits.
    exp = value.as_tuple().exponent
    if isinstance(exp, int) and exp < -4:
        return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    return value


def compute_price_vat_basis(
    *,
    unit_price: Decimal | None,
    total_price: Decimal | None,
    source_raw_price: Decimal | None,
    source_price_includes_vat: bool | None,
) -> PriceVatBasis:
    if unit_price is None and total_price is None and source_raw_price is None:
        return PriceVatBasis.NO_PRICE
    if source_price_includes_vat is True:
        return PriceVatBasis.INCLUDED_VAT
    if source_price_includes_vat is False:
        return PriceVatBasis.EXCLUDED_VAT
    return PriceVatBasis.UNKNOWN


def format_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def _validate_vat_rate(vat_rate: int | None) -> int:
    if vat_rate is None or vat_rate not in ALLOWED_VAT_RATES:
        raise NormalizationError(f"vat_rate must be one of {sorted(ALLOWED_VAT_RATES)}.")
    return vat_rate


def compute_total_price(
    unit_price: Decimal | int | str | None,
    vat_status: VatStatus | str | None,
    vat_rate: int | None,
) -> Decimal | None:
    if unit_price is None or vat_status is None:
        return None
    price = _to_decimal(unit_price)
    status = VatStatus(vat_status)
    if status == VatStatus.TAXABLE:
        rate = _validate_vat_rate(vat_rate)
        # Exact decimal multiplication: e.g. 10010 * 1.05 = 10510.5 (NO integer rounding!)
        return quantize_money(price * (Decimal(1) + Decimal(rate) / Decimal(100)))
    if vat_rate is not None:
        raise NormalizationError("vat_rate must be null when vat_status is not 'taxable'.")
    return quantize_money(price)


def derive_unit_price_excl_vat(
    raw_price: Decimal | int | str,
    price_includes_vat: bool,
    vat_status: VatStatus | str | None,
    vat_rate: int | None,
) -> Decimal | None:
    price = _to_decimal(raw_price)
    if not price_includes_vat:
        return quantize_money(price)
    if vat_status is None:
        return None
    status = VatStatus(vat_status)
    if status == VatStatus.TAXABLE:
        rate = _validate_vat_rate(vat_rate)
        divisor = Decimal(1) + Decimal(rate) / Decimal(100)
        exact = price / divisor
        return exact.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP) if _has_more_than_4dp(price, divisor) else quantize_money(exact)
    if vat_rate is not None:
        raise NormalizationError("vat_rate must be null when vat_status is not 'taxable'.")
    return quantize_money(price)


def _has_more_than_4dp(numerator: Decimal, denominator: Decimal) -> bool:
    scaled = (numerator * Decimal(10000)) / denominator
    return scaled != scaled.to_integral_value()


def compute_price_per_base_unit(
    unit_price: Decimal | int | str | None,
    unit: UnitCode | str | None,
    net_content_value: Decimal | float | str | None,
    net_content_unit: NetContentUnit | str | None,
) -> tuple[Decimal | None, str | None]:
    if unit_price is None:
        return None, None
    price = _to_decimal(unit_price)
    if net_content_value is not None and net_content_unit is not None:
        qty = _to_decimal(net_content_value)
        if not qty.is_finite() or qty <= 0:
            return None, None
        n_unit = NetContentUnit(net_content_unit)
    elif unit is not None and str(unit) in ("g", "kg", "ml", "l"):
        qty = Decimal(1)
        n_unit = NetContentUnit(str(unit))
    else:
        return None, None

    if n_unit == NetContentUnit.G:
        base_qty, base_unit = qty / Decimal(1000), "kg"
    elif n_unit == NetContentUnit.KG:
        base_qty, base_unit = qty, "kg"
    elif n_unit == NetContentUnit.ML:
        base_qty, base_unit = qty / Decimal(1000), "l"
    else:
        base_qty, base_unit = qty, "l"

    if base_qty <= 0:
        return None, None
    result = price / base_qty
    if result > MONEY_MAX:
        return None, None
    return result.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP), base_unit


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Word-boundary tone-aware suggestion rules (suggestion-only — NEVER auto-approves!).
# Keeps Vietnamese diacritics so "nấm tươi" != "năm tuổi" and "dầu cải" != "đậu cải".
# Packaged/seasoning rules are checked FIRST to avoid traps like "dầu cải", "muối rau củ", "hạt nêm vị thịt".
_SUGGESTION_RULES: tuple[tuple[str, str, str], ...] = (
    (r"(?<!\w)(?:dầu ăn|dầu đậu nành|dầu cải|dầu hướng dương|dầu chiên|dầu nành|dầu thực vật|cooking oil)(?!\w)", "cooking_oil", "REQUIRED"),
    (r"(?<!\w)(?:dầu ô liu|dầu oliu|olive oil|dầu mè|truffle oil)(?!\w)", "specialty_oil", "REQUIRED"),
    (r"(?<!\w)(?:cà chua hộp|tomato paste|peeled tomato|diced tomato|crushed tomato)(?!\w)", "canned_tomato", "REQUIRED"),
    (r"(?<!\w)(?:muối|salt)(?!\w)", "salt", "REQUIRED"),
    (r"(?<!\w)(?:tiêu đen|tiêu trắng|tiêu xay|hạt tiêu|black pepper|white pepper)(?!\w)", "pepper", "REQUIRED"),
    (r"(?<!\w)(?:hạt nêm|bột ngọt|bột canh|seasoning powder)(?!\w)", "seasoning_powder", "REQUIRED"),
    (r"(?<!\w)(?:nước mắm|nước tương|dầu hào|tương ớt|tương cà|mayonnaise|teriyaki|soy sauce|miso|sốt)(?!\w)", "sauce_condiment", "REQUIRED"),
    (r"(?<!\w)(?:nước ngọt|soda|nước khoáng|nước suối|espresso|cà phê|trà)(?!\w)", "beverage_rtd", "REQUIRED"),
    (r"(?<!\w)(?:socola|sô cô la|chocolate|biscuit|curry)(?!\w)", "other_packaged", "REQUIRED"),
    (r"(?<!\w)(?:rau củ đông lạnh|rau đông lạnh|trái cây đông lạnh|frozen veg)(?!\w)", "frozen_produce", "REQUIRED"),
    (r"(?<!\w)(?:cá đông lạnh|tôm đông lạnh|hải sản đông lạnh|frozen seafood)(?!\w)", "frozen_seafood", "REQUIRED"),
    (r"(?<!\w)(?:thịt đông lạnh|đông lạnh|cấp đông|frozen)(?!\w)", "frozen_meat", "REQUIRED"),
    (r"(?<!\w)(?:hoa quả|trái cây)(?!\w)", "fresh_fruit", "OPTIONAL"),
    (r"(?<!\w)(?:rau câu)(?!\w)", "other_packaged", "REQUIRED"),
    (r"(?<!\w)(?:nấm tươi|nấm rơm|nấm kim châm|nấm bào ngư|nấm hương tươi)(?!\w)", "fresh_mushroom", "OPTIONAL"),
    (r"(?<!\w)(?:thịt heo|thịt bò|thịt dê|thịt cừu|thịt tươi)(?!\w)", "fresh_meat", "OPTIONAL"),
    (r"(?<!\w)(?:cá tươi|tôm tươi|mực tươi|hải sản tươi|cua biển|nghêu|sò điệp|sò huyết)(?!\w)", "fresh_seafood", "OPTIONAL"),
    (r"(?<!\w)(?:rau ăn lá|rau củ|rau tươi|cải thìa|xà lách|rau thơm|rau muống|cải xanh)(?!\w)", "fresh_vegetable", "OPTIONAL"),
)

_COMPILED_SUGGESTIONS = tuple((re.compile(pat), code, pol) for pat, code, pol in _SUGGESTION_RULES)


def suggest_category_from_text(
    raw_category_path: str | None, product_name: str | None = None
) -> tuple[str | None, str | None]:
    # Preserve Vietnamese diacritics (NFC lowercase) to avoid tone collisions like "nấm tươi" vs "năm tuổi".
    joined = strip_invisible_chars(unicodedata.normalize("NFC", f"{raw_category_path or ''} {product_name or ''}"))
    haystack = _WHITESPACE_RE.sub(" ", joined.lower()).strip()
    if not haystack:
        return None, None
    for regex, category_code, brand_policy in _COMPILED_SUGGESTIONS:
        if regex.search(haystack):
            return category_code, brand_policy
    return None, None
