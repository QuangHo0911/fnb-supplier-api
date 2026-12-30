from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, is_empty_container_or_machine

# Verified from https://ruouvn.com/lien-he/ (VAT policy on /huong-dan-thanh-toan/ only says
# "cần xuất hóa đơn thì báo thông tin công ty khi đặt hàng" -> price_includes_vat=None, vat_rate=None).
# License shown in footer: Giấy Phép Bán Lẻ Rượu 88/GP-PKT (NOT stored in phone).
RUOUVN_SUPPLIERS: dict[str, dict[str, Any]] = {
    "HAN": {
        "name": "Rượu VN (ruouvn.com) — Hà Nội",
        "supplier_role": "retailer",
        "city_code": "HAN",
        "address": "Số 21a - 51/5 Lãng Yên, Hai Bà Trưng, Hà Nội",
        "phone": "+84946680186",
        "secondary_phones": ["+84946218166"],
        "website_url": "https://ruouvn.com",
        "source_platform": "ruouvn",
        "source_supplier_id": "ruouvn-hn",
    },
    "HCM": {
        "name": "Rượu VN (ruouvn.com) — TP. Hồ Chí Minh",
        "supplier_role": "retailer",
        "city_code": "HCM",
        "address": "62 Lê Lư, P. Phú Thọ Hòa, TP. Hồ Chí Minh",
        "phone": "+84946680186",
        "secondary_phones": ["+84946218166"],
        "website_url": "https://ruouvn.com",
        "source_platform": "ruouvn",
        "source_supplier_id": "ruouvn-hcm",
    },
    "DAD": {
        "name": "Rượu VN (ruouvn.com) — Đà Nẵng",
        "supplier_role": "retailer",
        "city_code": "DAD",
        "address": "109 Cầu Giuộc, P. An Khê, Đà Nẵng",
        "phone": "+84946680186",
        "secondary_phones": ["+84946218166"],
        "website_url": "https://ruouvn.com",
        "source_platform": "ruouvn",
        "source_supplier_id": "ruouvn-dad",
    },
}

_REGION_PLATFORMS = {"HAN": "ruouvn_hn", "HCM": "ruouvn_hcm", "DAD": "ruouvn_dad"}

# SP-04 source corruption guard: ruouvn.com live WooCommerce storefront renders truncated admin values
# like 1 ₫ (Glenfiddich 12 Sherry Cask) and 127 ₫ (Macallan 30 Double Cask). Never multiply/fabricate;
# store raw_price=None for 0 < p < 100_000 and log verbatim values to ruouvn_price_anomalies.json.
CORRUPTED_LOW_PRICE_FLOOR_VND = Decimal("100000")

# Verified canonical brands aligned with the 26 active peer DBs (0 generic words).
_PEER_VERIFIED_BRANDS: tuple[str, ...] = tuple(
    sorted(
        [
            "Baron Philippe de Rothschild", "Château Larrivet Haut Brion", "The Winery of Good Hope",
            "Château Fleur Cardinale", "Chateau Cantenac Brown", "Château Léoville Poyferré",
            "Château Lafleur du Roy", "Domaine Michel Noellat", "Château Troplong Mondot",
            "Couvent des Jacobins", "Château Croix Mouton", "Château Lynch Moussas",
            "Château Lafon Rochet", "Château Pavie Macquin", "Château Calon Ségur",
            "Finca La Escondida", "Luis Felipe Edwards", "Château Beychevelle",
            "Bonneau du Martray", "Hubert de Boüard", "Château Lascombes",
            "Chateau La Lagune", "Château Montrose", "Château Lagrange",
            "Dal Forno Romano", "Domaine Leflaive", "Rawson's Retreat",
            "Château Olivier", "Château Margaux", "Château Palmer",
            "Louis Eschenauer", "Georges Duboeuf", "Schola Sarmenti",
            "Domaine Drouhin", "Olivier Leflaive", "The Beach House",
            "Clos du Marquis", "Hauts Du Tertre", "Laurent-Perrier",
            "Queen Adelaide", "Columbia Crest", "Rapaura Springs",
            "Rocca Dei Forti", "Château Dauzac", "Château du Tertre",
            "Johnnie Walker", "Joseph Drouhin", "The Glenlivet",
            "Deakin Estate", "Feudo Arancio", "Moët & Chandon",
            "Veuve Clicquot", "Braes of Glenlivet", "Royal Salute",
            "Craggy Range", "Radford Dale", "Mezzacorona",
            "Glenfiddich", "Van Loveren", "Vega Sicilia",
            "Allan Scott", "Ramos Pinto", "Collefrisio",
            "Rémy Martin", "Ventisquero", "Lapis Luna",
            "Porto Cruz", "Pessegueiro", "Freschello",
            "Bellingham", "Radio Boka", "Mont Perat",
            "De Dauzac", "Plaimont", "Hennessy",
            "Edmeades", "Velenosi", "Tedeschi",
            "Rib Shack", "Macallan", "Penfolds",
            "Prunotto", "Opus One", "Marcati",
            "Riunite", "Fantini", "Montes",
            "Calvet", "Zenato", "Chivas",
            "Leroy", "Martell", "ABK6",
            "Gavioli", "Torley", "Senac", "Zanin",
            "Flori", "Deau", "Reviseur",
        ],
        key=len,
        reverse=True,
    )
)

_BRAND_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (b, re.compile(r"(?<!\w)" + re.escape(unicodedata.normalize("NFC", b).replace("\u2019", "'").lower()) + r"(?!\w)"))
    for b in _PEER_VERIFIED_BRANDS
]

# Category-level brand fallback (skip generic/conflicting titles like Braes of Glenlivet).
_CATEGORY_BRAND_MAP: tuple[tuple[str, str], ...] = (
    ("rượu macallan", "Macallan"),
    ("rượu hennessy", "Hennessy"),
    ("rượu glenfiddich", "Glenfiddich"),
    ("rượu johnnie walker", "Johnnie Walker"),
    ("rượu chivas", "Chivas"),
    ("rượu the glenlivet", "The Glenlivet"),
)

# Strict estate-prefix extractor for wine titles lacking structured brand metadata.
_ESTATE_STOP = (
    r"\b(?:cabernet|merlot|pinot|sauvignon|chardonnay|shiraz|syrah|malbec|riesling|carmen[eè]re|"
    r"grenache|zinfandel|sangiovese|nebbiolo|tempranillo|primitivo|negroamaro|moscato|prosecco|"
    r"blanc|rouge|ros[eé]|red|white|sweet|dry|brut|extra|reserve|reserva|riserva|gran|grand|"
    r"premier|1er|cru|class[eé]|superieur|sup[eé]rieur|bordeaux|pauillac|margaux|pomerol|"
    r"saint[- ]|st[- ]|haut[- ]m[eé]doc|m[eé]doc|pessac|sauternes|graves|chianti|barolo|"
    r"barbaresco|brunello|amarone|valpolicella|ripasso|docg|doc|igt|aoc|aop|appassimento|"
    r"cuve[eé]|cuv[eé]e|vintage|edition|limited|collection|private|special|old|years?|năm|"
    r"20\d{2}|19\d{2}|\d+(?:[.,]\d+)?\s*(?:ml|cl|l|lít|lit)|pháp|ý|chile|tây\s+ban\s+nha|mỹ|úc|"
    r"chính\s+hãng|cao\s+cấp|hộp\s+quà|giá\s+tốt|thơm\s+ngon|không\s+cồn|tặng|vùng|les)\b"
)

# Canonical brand spellings aligned with all 26 active peer DBs and trimmed estate names.
_BRAND_CANONICAL: dict[str, str] = {
    "château branaire ducru": "Château Branaire-Ducru",
    "château citran": "Chateau Citran",
    "château cos d'estournel": "Château Cos d'Estournel",
    "château d armailhac": "Château d'Armailhac",
    "château d'armailhac": "Château d'Armailhac",
    "château durfort vivens": "Château Durfort-Vivens",
    "château gruaud larose": "Château Gruaud-Larose",
    "château haut brion": "Château Haut-Brion",
    "château la mission haut brion": "Château la Mission Haut-Brion",
    "château magnan la gaffeliere": "Château Magnan La Gaffelière",
    "château malescot st. exupery": "Château Malescot St Exupery",
    "château malescot st exupery": "Château Malescot St Exupery",
    "château pédesclaux": "Château Pedesclaux",
    "château pedesclaux": "Château Pedesclaux",
    "château ste. michelle": "Château Ste Michelle",
    "château ste michelle": "Château Ste Michelle",
    "château ste michelle artist series": "Château Ste Michelle",
    "château gassiot vùng": "Château Gassiot",
    "château lauriga hommage giorgio grai": "Château Lauriga",
    "château leret monpezat icon cahors": "Château Leret Monpezat",
    "château peychaud cotes de bourg": "Château Peychaud",
    "château rousselle not 4u": "Château Rousselle",
    "château de pibarnon bando": "Château de Pibarnon",
    "domaine ste. michelle michelle": "Domaine Ste. Michelle",
    "domaine henri gouges les": "Domaine Henri Gouges",
    "domaine thomas sancerre le perrier": "Domaine Thomas",
    "domaine de montille beaune": "Domaine de Montille",
    "domaine de montille puligny montrachet": "Domaine de Montille",
    "domaine de montille volnay": "Domaine de Montille",
    "domaine alain patriarche meursault poruzot": "Domaine Alain Patriarche",
    "domaine les verrières pierre plantée": "Domaine les Verrières",
    "maison bouey les parcelles n°1": "Maison Bouey",
    "tenuta polvaro polvaro gold": "Tenuta Polvaro",
    "tenuta garetto barbera d'asti superiore": "Tenuta Garetto",
    "tenuta garetto fava nizza": "Tenuta Garetto",
    "tenuta garetto rosina barbera d'asti": "Tenuta Garetto",
    "tenuta rapitalà hugonis sicilia": "Tenuta Rapitalà",
    "tenuta rapitalà maritari nero d'avola": "Tenuta Rapitalà",
    "tenuta rapitalà nero d'avola sicilia": "Tenuta Rapitalà",
    "domaine bruno clair marsannay": "Domaine Bruno Clair",
    "château belles eaux languedoc": "Château Belles Eaux",
    "château d'astros moon": "Château d'Astros",
    "clos pegase hommage": "Clos Pegase",
    "château de fesles la chapelle": "Château de Fesles",
    "domaine thomas et fils sancerre": "Domaine Thomas",
    "domaine de montille pommard": "Domaine de Montille",
    "maison bouey erravimus": "Maison Bouey",
    "tenuta rapitalà nadir": "Tenuta Rapitalà",
    "clos du chateau de bligny": "Château de Bligny",
    "clos vougeot chateau de latour": "Château de Latour",
    "château cheval": "Chateau Cheval Blanc",
    "château cheval blanc": "Chateau Cheval Blanc",
    "château de meursault": "Chateau de Meursault",
    "tour neuve": "Château Tour Neuve",
    "château tour neuve": "Château Tour Neuve",
    "tenuta di corte giacobbe runcata": "Tenuta di Corte Giacobbe",
    "tenuta di corte giacobbe soave": "Tenuta di Corte Giacobbe",
}

_GRAPE_WORDS = (
    "cabernet", "merlot", "pinot", "sauvignon", "chardonnay", "shiraz", "syrah",
    "malbec", "riesling", "carmenere", "carmenère", "grenache", "zinfandel",
    "sangiovese", "nebbiolo", "tempranillo", "primitivo", "negroamaro", "moscato",
)
_VINEYARD_ONLY_SLUGS = {
    "clos de la bressande monopole",
    "clos des meix monopole",
    "clos vougeot",
    "clos de bèze",
    "clos de beze",
}
_ESTATE_RE = re.compile(
    r"(?<!\w)((?:ch[aâ]teau|domaine|tenuta|cantina|bodegas?|maison|clos)\s+[A-ZÀ-Ỵ][^\-,:|()]+?)(?=\s+" + _ESTATE_STOP + r"|[,:|()]|$)",
    re.I,
)
_DESC_BRAND_RE = re.compile(
    r"(?:Thương\s+hiệu|Nhà\s+sản\s+xuất|Hãng\s+sản\s+xuất)\s*[:\-–]\s*([^\n\r;|•☑️<>]+)",
    re.I,
)
_DESC_VOL_RE = re.compile(r"(?:Dung\s+tích|Thể\s+tích)\s*[:\-–]\s*(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit)(?!\w)", re.I)
_DESC_ORIGIN_RE = re.compile(r"(?:Xuất\s+xứ|Quốc\s+gia)\s*[:\-–]\s*([^\n\r;|•☑️,]+)", re.I)
_TITLE_VOL_RE = re.compile(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit)(?!\w)", re.I)

_CATEGORY_ORIGIN_ISO2: dict[str, tuple[str, str]] = {
    "rượu vang pháp": ("FR", "Pháp"),
    "rượu champagne": ("FR", "Pháp"),
    "rượu cognac": ("FR", "Pháp"),
    "rượu vang ý": ("IT", "Ý"),
    "rượu vang chile": ("CL", "Chile"),
    "rượu vang tây ban nha": ("ES", "Tây Ban Nha"),
    "rượu vang mỹ": ("US", "Mỹ"),
    "rượu vang úc": ("AU", "Úc"),
    "rượu vang nam phi": ("ZA", "Nam Phi"),
    "rượu vang argentina": ("AR", "Argentina"),
    "rượu vang new zealand": ("NZ", "New Zealand"),
    "rượu vang bồ đào nha": ("PT", "Bồ Đào Nha"),
    "rượu vang hungary": ("HU", "Hungary"),
    "rượu vang trung quốc": ("CN", "Trung Quốc"),
    "rượu vang moldova": ("MD", "Moldova"),
    "rượu vang maroc": ("MA", "Maroc"),
    "rượu vang hy lạp": ("GR", "Hy Lạp"),
    "blended scotch whisky": ("GB", "Scotland"),
}
_TEXT_ORIGIN_ISO2: dict[str, str] = {
    "pháp": "FR", "france": "FR", "ý": "IT", "italy": "IT", "chile": "CL",
    "tây ban nha": "ES", "spain": "ES", "mỹ": "US", "usa": "US", "úc": "AU",
    "nam phi": "ZA", "argentina": "AR", "new zealand": "NZ", "bồ đào nha": "PT",
    "hungary": "HU", "trung quốc": "CN", "moldova": "MD", "maroc": "MA",
    "hy lạp": "GR", "scotland": "GB", "anh": "GB", "đức": "DE", "ireland": "IE",
    "nhật bản": "JP", "mexico": "MX", "canada": "CA",
}


def _clean_text(raw: str | None) -> str:
    txt = unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", txt).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return _clean_text(re.sub(r"<[^>]+>", " ", raw))


def _fmt_dec(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _canon_brand(raw: str | None) -> str | None:
    if not raw:
        return None
    s = _clean_text(raw).replace("\u2019", "'")
    if not s:
        return None
    return _BRAND_CANONICAL.get(s.lower(), s)


def _extract_brand(name: str, cats: list[str], desc_text: str) -> str | None:
    nl = name.replace("\u2019", "'").lower()
    cat_low = {c.lower() for c in cats}

    # Special protections against substring/estate/producer collisions.
    if "braes of glenlivet" in nl:
        return "Braes of Glenlivet"
    if "montes de lá" in nl or "montes de la" in nl:
        return "Montes De Lá"
    if "château cheval blanc" in nl or "chateau cheval blanc" in nl:
        return "Chateau Cheval Blanc"
    if "bourgone du chateau" in nl or "bourgogne du chateau" in nl:
        if "château de meursault" in desc_text.lower() or "chateau de meursault" in desc_text.lower():
            return "Chateau de Meursault"
        return None
    if re.search(r"\bpatriarche\b", nl):
        return "Patriarche"
    if "château tour neuve" in nl or "chateau tour neuve" in nl:
        return "Château Tour Neuve"

    # 1. Verified peer-DB brand dictionary (word-boundary match, longest first).
    for brand, pat in _BRAND_PATTERNS:
        if pat.search(nl):
            return _canon_brand(brand)

    # 2. Structured brand categories on ruouvn.com (only if no title conflict above).
    for ck, canonical in _CATEGORY_BRAND_MAP:
        if ck in cat_low:
            return _canon_brand(canonical)

    # 3. Iterate ALL "Thương hiệu:" / "Nhà sản xuất:" matches (skip leading "Rượu VN").
    for mb in _DESC_BRAND_RE.finditer(desc_text):
        cand = mb.group(1)
        cand = re.split(
            r"\b(?:Nhà\s+sản\s+xuất|Hãng\s+sản\s+xuất|Dung\s+tích|Thể\s+tích|Nồng\s+độ|Độ\s+cồn|Xuất\s+xứ|Nho|Giống\s+nho|Phân\s+hạng|Loại|Vùng|Màu\s+sắc|Hương\s+vị|Quy\s+cách|Món\s+ăn|Nhiệt\s+độ|Thương\s+hiệu)\b",
            cand,
            flags=re.I,
        )[0]
        cand = _clean_text(cand).strip(" .,:-–'\"")
        cl = cand.lower()
        if (
            2 <= len(cand) <= 45
            and "rượu vn" not in cl
            and "ruouvn" not in cl
            and cl not in {"château", "chateau", "domaine", "maison", "tenuta", "cantina", "khác", "n/a"}
            and cl not in _VINEYARD_ONLY_SLUGS
            and not any(g in cl for g in _GRAPE_WORDS)
            and not re.search(r"(?:tôn trọng|di sản|mang đến|phục vụ|được biết|nổi tiếng|nhập khẩu|chính hãng|đến từ|thưởng thức|tinh túy)", cl)
        ):
            return _canon_brand(cand)

    # 4. Strict estate prefix in wine title (reject grape names & bare vineyard parcels).
    me = _ESTATE_RE.search(name.replace("\u2019", "'"))
    if me:
        cand = _clean_text(me.group(1)).strip(" .,:-–")
        if re.match(r"^chateau\s+", cand, flags=re.I):
            cand = "Château " + cand[8:].strip()
        cand = _canon_brand(cand) or cand
        cl = cand.lower()
        words = cand.split()
        if (
            2 <= len(words) <= 5
            and len(cand) <= 45
            and cl not in _VINEYARD_ONLY_SLUGS
            and not any(re.search(rf"(?<!\w){g}(?!\w)", cl) for g in _GRAPE_WORDS)
        ):
            return cand

    return None


def _extract_origin(name: str, cats: list[str], desc_text: str) -> tuple[str | None, str | None]:
    # 1. Explicit Italian appellation guard (fixes Dal Forno Romano / Rocca Amarone mis-tagged FR/CL by source).
    nl = name.lower()
    if re.search(r"(?:amarone\s+della\s+valpolicella|valpolicella\s+ripasso|barolo\s+docg|brunello\s+di\s+montalcino|chianti\s+classico)", nl):
        return "IT", "Ý"

    # 2. HG-ORIGIN-01: explicit "Xuất xứ:" / "Quốc gia:" in description wins over source WooCommerce categories.
    for mo in _DESC_ORIGIN_RE.finditer(desc_text):
        cand = re.split(r"\b(?:Phân\s+hạng|Giống\s+nho|Dung\s+tích|Nồng\s+độ|Độ\s+cồn|Loại|Vùng|Màu\s+sắc|Hương\s+vị|Quy\s+cách)\b", mo.group(1), flags=re.I)[0]
        cand = _clean_text(cand).strip(" .,:-–")
        cand_norm = re.sub(r"^(?:rượu\s+)?vang\s+(?:đỏ|trắng|hồng|nổ|sủi|ngọt)?\s*", "", cand, flags=re.I).strip()
        cl = cand_norm.lower()
        if cl in _TEXT_ORIGIN_ISO2:
            return _TEXT_ORIGIN_ISO2[cl], cand_norm

    # 3. Category fallback.
    cat_low = {c.lower() for c in cats}
    for ck, (iso2, label) in _CATEGORY_ORIGIN_ISO2.items():
        if ck in cat_low:
            return iso2, label

    # 4. Explicit title prefix country when category is missing (e.g. "Rượu vang Pháp ...").
    for label, iso2 in (("pháp", "FR"), ("ý", "IT"), ("chile", "CL"), ("tây ban nha", "ES"), ("úc", "AU"), ("mỹ", "US"), ("nam phi", "ZA"), ("argentina", "AR"), ("new zealand", "NZ"), ("bồ đào nha", "PT")):
        if re.search(rf"(?:rượu\s+)?vang\s+(?:đỏ|trắng|hồng|nổ|sủi|ngọt)?\s*{label}(?!\w)", nl):
            return iso2, label.title()

    return None, None


def _to_ml(qty: Decimal, raw_unit: str) -> str:
    ru = raw_unit.lower()
    if ru == "cl":
        return _fmt_dec(qty * Decimal("10"))
    if ru in ("l", "lít", "lit"):
        return _fmt_dec(qty * Decimal("1000"))
    return _fmt_dec(qty)


def _classify_category(name: str, cats: list[str]) -> str:
    low = name.lower()
    cat_low = {c.lower() for c in cats}
    if (
        "rượu vang không cồn" in cat_low
        or re.search(r"(?:không\s+cồn|nước\s+ép|\b0(?:\.0)?%\b|non[- ]alcohol)", low)
    ):
        return "beverage_rtd"
    return "alcohol_spirits"


def _parse_unit_and_content(raw_record: dict[str, Any], name: str, cats: list[str], desc_text: str) -> tuple[str, str | None, str | None]:
    low = name.lower()
    cat_low = {c.lower() for c in cats}
    if is_empty_container_or_machine(name):
        return "pcs", None, None

    if "giỏ quà tết" in cat_low or low.startswith("giỏ quà"):
        return "set", None, None
    if "hộp quà tết" in cat_low or "quà tết" in cat_low or low.startswith(("hộp quà", "quà tết")):
        return "box", None, None
    if "rượu vang bịch" in cat_low or "bịch" in low:
        unit = "bag"
    else:
        unit = "bottle"

    # 1. Attribute pa_dung-tich (rare: 1 item on ruouvn.com).
    for attr in raw_record.get("attributes") or []:
        if attr.get("taxonomy") == "pa_dung-tich" and attr.get("terms"):
            m = _TITLE_VOL_RE.search(_clean_text(attr["terms"][0].get("name")))
            if m and Decimal(m.group(1).replace(",", ".")) >= Decimal("0.001"):
                return unit, _to_ml(Decimal(m.group(1).replace(",", ".")), m.group(2)), "ml"

    # 2. Unambiguous single volume in product title.
    tm = _TITLE_VOL_RE.findall(name)
    if len(tm) == 1:
        qty = Decimal(tm[0][0].replace(",", "."))
        if qty >= Decimal("0.001"):
            return unit, _to_ml(qty, tm[0][1]), "ml"

    # 3. Explicit "Dung tích:" / "Thể tích:" in description.
    dm = _DESC_VOL_RE.search(desc_text)
    if dm:
        qty = Decimal(dm.group(1).replace(",", "."))
        if qty >= Decimal("0.001"):
            return unit, _to_ml(qty, dm.group(2)), "ml"

    return unit, None, None


class RuouvnAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://ruouvn.com (HAN, HCM, DAD)."""

    source_platform = "ruouvn"
    source_type = SourceType.PUBLIC_WEB_API
    # /huong-dan-thanh-toan/ only says "cần xuất hóa đơn thì báo thông tin công ty khi đặt hàng" (no incl/excl/% stated).
    source_price_includes_vat = None

    def __init__(self, *, region: str = "HAN", fetched_at: datetime | None = None) -> None:
        self.region = region.upper()
        if self.region not in RUOUVN_SUPPLIERS:
            raise ValueError(f"Unsupported region for RuouvnAdapter: {region!r}")
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        desc_text = _strip_html(str(raw_record.get("short_description") or "") + " " + str(raw_record.get("description") or ""))
        brand = _extract_brand(name, cats, desc_text)
        origin_iso, origin_region = _extract_origin(name, cats, desc_text)
        category_code = _classify_category(name, cats)
        unit, nc_val, nc_unit = _parse_unit_and_content(raw_record, name, cats, desc_text)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price: str | None = None
        if p_str:
            p_dec = Decimal(p_str) / (Decimal(10) ** minor)
            if p_dec >= CORRUPTED_LOW_PRICE_FLOOR_VND:
                raw_price = _fmt_dec(p_dec)

        raw_sku = _clean_text(raw_record.get("sku"))
        sku = raw_sku if raw_sku else f"RVN-{pid}"
        url = _clean_text(raw_record.get("permalink")) or "https://ruouvn.com"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        supplier = RUOUVN_SUPPLIERS[self.region]
        platform = _REGION_PLATFORMS[self.region]

        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": True,
            "brand_status": "branded" if brand else "unbranded",
            "brand": brand,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": " > ".join(cats[:2]) if cats else None,
                "url": url,
                "api_endpoint": "https://ruouvn.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
