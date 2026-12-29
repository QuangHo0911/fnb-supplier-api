from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified public distributor contact details from https://kamereo.vn/lien-he-kamereo and product detailsV2.
KAMEREO_DISTRIBUTORS: dict[str, dict[str, Any]] = {
    "HCM": {
        "name": "KAMEREO",
        "supplier_role": "distributor",
        "city_code": "HCM",
        "address": "Tầng 1 - Tòa nhà The Manor Officetel, Số 89 đường Nguyễn Hữu Cảnh, Phường Thạnh Mỹ Tây, Thành phố Hồ Chí Minh",
        "phone": "+84812463727",
        "website_url": "https://kamereo.vn",
        "source_platform": "kamereo",
        "source_supplier_id": "654-HCM",
    },
    "HN": {
        "name": "KAMEREO",
        "supplier_role": "distributor",
        "city_code": "HAN",
        "address": "Tầng 13 - Tòa nhà Detech Tower II, 107 Nguyễn Phong Sắc, Phường Dịch Vọng Hậu, Quận Cầu Giấy, Hà Nội",
        "phone": "+84902163816",
        "secondary_phones": ["+84812463727"],
        "website_url": "https://kamereo.vn",
        "source_platform": "kamereo",
        "source_supplier_id": "654-HN",
    },
}

ORIGIN_TO_ISO2: dict[str, str] = {
    "Vietnam": "VN",
    "China": "CN",
    "Malaysia": "MY",
    "Thailand": "TH",
    "Italy": "IT",
    "USA": "US",
    "Australia": "AU",
    "New Zealand": "NZ",
    "Spain": "ES",
    "Japan": "JP",
    "Germany": "DE",
    "Indonesia": "ID",
    "India": "IN",
    "Cyprus": "CY",
    "Korea": "KR",
    "Belgium": "BE",
    "Poland": "PL",
    "Netherlands": "NL",
    "France": "FR",
    "Sri Lanka": "LK",
    "Singapore": "SG",
    "Philippines": "PH",
    "Russia": "RU",
    "Turkey": "TR",
    "South Africa": "ZA",
    "Norway": "NO",
    "Mexico": "MX",
    "Canada": "CA",
    "Brazil": "BR",
    "Ireland": "IE",
    "Morocco": "MA",
    "Chile": "CL",
    "Egypt": "EG",
    "Pakistan": "PK",
    "Denmark": "DK",
    "Greece": "GR",
    "Taiwan": "TW",
    "Hongkong": "HK",
    "Portugal": "PT",
}

KAMEREO_UOM_MAP: dict[str, str] = {
    "PACK": "pack",
    "PACK_LOC": "pack",
    "KILOGRAM": "kg",
    "CARTON": "carton",
    "CASE": "carton",
    "BOX": "box",
    "BOTTLE": "bottle",
    "CAN": "can",
    "TRAY": "tray",
    "JAR": "jar",
    "SACK": "bag",
    "BAG": "bag",
    "PAIL": "pail",
    "BLOCK": "block",
    "ROLL": "roll",
    "SET": "set",
    "PIECE_CAI": "pcs",
    "PIECES": "pcs",
    "PIECE_TRAI": "pcs",
}

KAMEREO_NET_UOM_MAP: dict[str, str] = {
    "NET_KILOGRAM": "kg",
    "NET_GRAM": "g",
    "NET_LITER": "l",
    "NET_MILLILITER": "ml",
}

# Approved Step 2 -> Step 3 Option A mapping.
# Ambiguous mixed categories ("Rau Củ Chế Biến", "Rau Củ Khác") remain unmapped (pending_review) fail-closed.
KAMEREO_CATEGORY_MAP: dict[str, str] = {
    "Bia Rượu > Bia Chai & Lon": "beverage_rtd",
    "Bơ Sữa > Bơ": "butter_cheese",
    "Bơ Sữa > Phô Mai": "butter_cheese",
    "Bơ Sữa > Kem Tươi": "milk_cream",
    "Bơ Sữa > Sữa": "milk_cream",
    "Bơ Sữa > Sữa Chua": "milk_cream",
    "Gạo, Mì, Đồ Khô > Bánh Mì": "bread_bakery",
    "Gạo, Mì, Đồ Khô > Bột Các Loại": "flour_starch",
    "Gạo, Mì, Đồ Khô > Gạo": "rice_grain",
    "Gạo, Mì, Đồ Khô > Mì, Nui": "noodle_pasta",
    "Gạo, Mì, Đồ Khô > Ngũ Cốc & Hạt": "dried_legume_nut",
    "Gạo, Mì, Đồ Khô > Nông Sản Khô": "dried_legume_nut",
    "Gạo, Mì, Đồ Khô > Thực Phẩm Khô Khác": "other_packaged",
    "Gạo, Mì, Đồ Khô > Đồ Hộp": "canned_veg_fruit",
    "Household > Giặt Ủi": "cleaning_supplies",
    "Household > Sản Phẩm Khác": "office_household",
    "Hải Sản > Bạch Tuộc": "fresh_seafood",
    "Hải Sản > Cá": "fresh_seafood",
    "Hải Sản > Mực": "fresh_seafood",
    "Hải Sản > Nghêu & Ốc": "fresh_seafood",
    "Hải Sản > Tôm": "fresh_seafood",
    "Hải Sản > Hải Sản Chế Biến": "processed_seafood",
    "Sốt, Gia Vị > Bột Gia Vị": "seasoning_powder",
    "Sốt, Gia Vị > Dầu Ăn": "cooking_oil",
    "Sốt, Gia Vị > Gia Vị": "spice_dry",
    "Sốt, Gia Vị > Gia Vị Khác": "spice_dry",
    "Sốt, Gia Vị > Giấm": "vinegar_cooking_wine",
    "Sốt, Gia Vị > Mật Ong": "sugar_sweetener",
    "Sốt, Gia Vị > Sirô": "syrup_puree",
    "Sốt, Gia Vị > Xốt": "sauce_condiment",
    "Thịt, Trứng > Bò": "fresh_meat",
    "Thịt, Trứng > Heo": "fresh_meat",
    "Thịt, Trứng > Gà": "fresh_poultry",
    "Thịt, Trứng > Vịt & Ngỗng": "fresh_poultry",
    "Thịt, Trứng > Trứng": "fresh_egg",
    "Thịt, Trứng > Thịt Chế Biến Khác": "processed_meat",
    "Thịt, Trứng > Xúc Xích & Thịt Nguội": "processed_meat",
    "Tiện Ích Nhà Bếp > Giấy Cuộn & Hộp Đựng": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Sản Phẩm Mang Đi": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Sản Phẩm Tẩy Rửa": "cleaning_supplies",
    "Tiện Ích Nhà Bếp > Văn Phòng Phẩm": "office_household",
    "Tiện Ích Nhà Bếp > Đũa, Muỗng, Nĩa": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Đồ Dùng Bếp": "kitchen_consumable",
    "Trái Cây, Rau Củ > Nguyên Liệu Xay Nhuyễn": "fresh_herb",
    "Trái Cây, Rau Củ > Nấm": "fresh_mushroom",
    "Trái Cây, Rau Củ > Rau Củ Tươi": "fresh_vegetable",
    "Trái Cây, Rau Củ > Trái Cây": "fresh_fruit",
    "Đồ Uống > Cà Phê": "coffee_tea",
    "Đồ Uống > Trà": "coffee_tea",
    "Đồ Uống > Nước Ngọt": "beverage_rtd",
    "Đồ Uống > Nước Suối": "beverage_rtd",
    "Đồ Uống > Nước Trái Cây": "beverage_rtd",
    "Đồ Uống > Đồ Uống Khác": "beverage_rtd",
    "Đồ Ăn Vặt > Đồ Ăn Vặt": "other_packaged",
    "Đồ Ăn Vặt > Nguyên Liệu Làm Bánh": "other_packaged",
}


class KamereoAdapter(BaseSourceAdapter):
    """Normalize raw Kamereo GraphQL product records into canonical ingest payloads."""

    source_platform = "kamereo"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified across all 4,155 live rows: Kamereo priceV2.price is excl-VAT (vatIncluded == False).
    source_price_includes_vat = False

    def __init__(
        self,
        *,
        region_code: str,
        sitemap_urls: dict[str, str] | None = None,
        fetched_at: datetime | None = None,
    ) -> None:
        rc = region_code.upper()
        if rc not in KAMEREO_DISTRIBUTORS:
            raise ValueError(f"Unsupported Kamereo region '{region_code}'. Expected HCM or HN.")
        self.region_code = rc
        self.sitemap_urls = sitemap_urls or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any], detail: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a raw dict suitable for `POST /v1/ingest/offers` (quarantine-safe on gate failures)."""
        d = detail or {}
        sku = str(raw_record.get("supplierInternalCode") or "").strip()
        dist = KAMEREO_DISTRIBUTORS[self.region_code]
        platform = f"kamereo_{self.region_code.lower()}"

        cat_obj = d.get("category") or raw_record.get("category") or {}
        parent_vi = (cat_obj.get("parent") or {}).get("nameLocal") or (cat_obj.get("parent") or {}).get("name") or ""
        child_vi = cat_obj.get("nameLocal") or cat_obj.get("name") or ""
        raw_cat = f"{parent_vi} > {child_vi}" if parent_vi and child_vi else (child_vi or parent_vi or None)

        brand_name = ((d.get("brand") or {}).get("name") or "").strip() or None
        if brand_name is None:
            brand_status = "unbranded"
        elif brand_name.lower() == "kamereo":
            brand_status = "house_brand"
        else:
            brand_status = "branded"

        raw_uom = str(raw_record.get("uom") or "").strip()
        unit = KAMEREO_UOM_MAP.get(raw_uom, raw_uom.lower())

        net_uom = raw_record.get("netUom")
        net_val: float | None = None
        net_unit: str | None = None
        if net_uom in KAMEREO_NET_UOM_MAP:
            bu = raw_record.get("baseUnit") or 0
            nu = raw_record.get("netUnit") or 0
            if bu > 0 and nu > 0:
                net_val = float(Decimal(str(bu)) * Decimal(str(nu)))
                net_unit = KAMEREO_NET_UOM_MAP[net_uom]

        pv2 = raw_record.get("priceV2") or {}
        vat_rate = pv2.get("vat")
        vat_incl = pv2.get("vatIncluded")
        raw_price = pv2.get("price")

        origin_raw = (d.get("origin") or raw_record.get("origin") or "").strip() or None
        origin_iso = ORIGIN_TO_ISO2.get(origin_raw) if origin_raw else None

        url = self.sitemap_urls.get(sku.upper()) or d.get("detail_url") or (
            f"https://kamereo.vn/market?q={sku}" if sku else None
        )

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        product_name = (d.get("nameLocal") or {}).get("vi") or raw_record.get("name")

        return {
            "supplier": dist,
            "distributor": dist,
            "category_code": KAMEREO_CATEGORY_MAP.get(raw_cat) if raw_cat else None,
            "product_name": product_name,
            "is_packaged": None,
            "brand_status": brand_status,
            "brand": brand_name,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": "taxable" if vat_rate is not None else None,
            "vat_rate": vat_rate,
            "origin_country": origin_iso,
            "origin_region": origin_raw,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku or None,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://buyer-graphql.prod.kamereo.vn",
                "price_includes_vat": bool(vat_incl) if raw_price is not None else None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any], detail: dict[str, Any] | None = None) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record, detail=detail))
