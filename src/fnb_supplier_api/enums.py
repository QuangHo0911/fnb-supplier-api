from enum import StrEnum


class CityCode(StrEnum):
    HCM = "HCM"
    HAN = "HAN"
    DAD = "DAD"


class SupplierRole(StrEnum):
    DISTRIBUTOR = "distributor"
    MANUFACTURER = "manufacturer"
    WHOLESALER = "wholesaler"
    RETAILER = "retailer"
    PRODUCER = "producer"


class UnitCode(StrEnum):
    ML = "ml"
    L = "l"
    G = "g"
    KG = "kg"
    CAN = "can"          # lon / thiếc / can dầu
    BOTTLE = "bottle"    # chai
    JAR = "jar"          # hũ / lọ
    PACK = "pack"        # gói / lốc
    BOX = "box"          # hộp giấy / hộp nhựa / thùng nhỏ
    CARTON = "carton"    # thùng carton / két / case
    BAG = "bag"          # túi / bịch / bao
    BUNCH = "bunch"      # bó / mớ / nải
    TRAY = "tray"        # khay / vỉ
    PAIL = "pail"        # xô / can nhựa lớn (5L–25kg)
    BLOCK = "block"      # khối / tấm / lốc
    ROLL = "roll"        # cuộn (màng bọc, băng keo, túi cuộn)
    SET = "set"          # bộ
    PCS = "pcs"          # cái / con / quả / trái / ổ / cây / củ


class NetContentUnit(StrEnum):
    ML = "ml"
    L = "l"
    G = "g"
    KG = "kg"


class BrandStatus(StrEnum):
    BRANDED = "branded"
    HOUSE_BRAND = "house_brand"
    UNBRANDED = "unbranded"


class BrandPolicy(StrEnum):
    REQUIRED = "REQUIRED"
    OPTIONAL = "OPTIONAL"
    CONDITIONAL = "CONDITIONAL"


class VatStatus(StrEnum):
    TAXABLE = "taxable"
    EXEMPT = "exempt"
    NO_DECLARATION = "no_declaration"


class PriceVatBasis(StrEnum):
    INCLUDED_VAT = "included_vat"  # Giá nguồn/giá cuối đã bao gồm VAT (vat_rate có thể null).
    EXCLUDED_VAT = "excluded_vat"  # Giá nguồn chưa bao gồm VAT (vat_rate có thể null).
    UNKNOWN = "unknown"            # Có giá niêm yết source.raw_price nhưng chưa rõ đã gồm VAT hay chưa.
    NO_PRICE = "no_price"          # Chưa có giá công khai ("Liên hệ").


class SourceType(StrEnum):
    PUBLIC_WEB_API = "public_web_api"
    PUBLIC_WEB_PAGE = "public_web_page"
    PUBLIC_CATALOG_PDF = "public_catalog_pdf"
    MANUAL_PUBLIC = "manual_public"


class ReviewStatus(StrEnum):
    APPROVED = "approved"
    PENDING_REVIEW = "pending_review"


class QuarantineStatus(StrEnum):
    PENDING = "pending"
    RESOLVED = "resolved"
    DISCARDED = "discarded"


ALLOWED_VAT_RATES: frozenset[int] = frozenset({0, 5, 8, 10})
