from __future__ import annotations

from sqlalchemy.orm import Session

from ..enums import BrandPolicy, ReviewStatus
from .models import Category

# 47 starter categories (extensible via POST /v1/categories — NOT a closed enum in code).
STARTER_CATEGORIES: tuple[dict[str, str], ...] = (
    # fresh_produce (5)
    {"category_code": "fresh_vegetable", "category_group": "fresh_produce", "display_name_vi": "Rau củ tươi", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "fresh_herb", "category_group": "fresh_produce", "display_name_vi": "Rau thơm & gia vị tươi", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "fresh_mushroom", "category_group": "fresh_produce", "display_name_vi": "Nấm tươi", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "fresh_fruit", "category_group": "fresh_produce", "display_name_vi": "Trái cây tươi", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "frozen_produce", "category_group": "fresh_produce", "display_name_vi": "Rau củ/trái cây cấp đông", "brand_policy": BrandPolicy.REQUIRED},
    # protein_meat (5)
    {"category_code": "fresh_meat", "category_group": "protein_meat", "display_name_vi": "Thịt tươi chưa đóng nhãn", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "fresh_poultry", "category_group": "protein_meat", "display_name_vi": "Gia cầm tươi chưa đóng nhãn", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "frozen_meat", "category_group": "protein_meat", "display_name_vi": "Thịt/gia cầm cấp đông", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "frozen_meat_bulk", "category_group": "protein_meat", "display_name_vi": "Thịt/gia cầm cấp đông cắt lẻ/nguyên cây không nhãn hãng", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "processed_meat", "category_group": "protein_meat", "display_name_vi": "Thịt chế biến", "brand_policy": BrandPolicy.REQUIRED},
    # protein_seafood (4)
    {"category_code": "fresh_seafood", "category_group": "protein_seafood", "display_name_vi": "Cá & hải sản tươi sống", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "frozen_seafood", "category_group": "protein_seafood", "display_name_vi": "Cá & hải sản cấp đông", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "frozen_seafood_bulk", "category_group": "protein_seafood", "display_name_vi": "Cá & hải sản cấp đông cắt lẻ/nguyên con không nhãn hãng", "brand_policy": BrandPolicy.OPTIONAL},
    {"category_code": "processed_seafood", "category_group": "protein_seafood", "display_name_vi": "Hải sản đóng hộp/chế biến", "brand_policy": BrandPolicy.REQUIRED},
    # eggs_dairy (3)
    {"category_code": "fresh_egg", "category_group": "eggs_dairy", "display_name_vi": "Trứng tươi", "brand_policy": BrandPolicy.CONDITIONAL},
    {"category_code": "milk_cream", "category_group": "eggs_dairy", "display_name_vi": "Sữa & kem", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "butter_cheese", "category_group": "eggs_dairy", "display_name_vi": "Bơ & phô mai", "brand_policy": BrandPolicy.REQUIRED},
    # oils_fats (3)
    {"category_code": "cooking_oil", "category_group": "oils_fats", "display_name_vi": "Dầu ăn", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "specialty_oil", "category_group": "oils_fats", "display_name_vi": "Dầu đặc sản (ô-liu, mè...)", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "shortening_lard", "category_group": "oils_fats", "display_name_vi": "Shortening & mỡ đóng gói", "brand_policy": BrandPolicy.REQUIRED},
    # seasonings_sauces (7)
    {"category_code": "salt", "category_group": "seasonings_sauces", "display_name_vi": "Muối", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "pepper", "category_group": "seasonings_sauces", "display_name_vi": "Tiêu", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "sugar_sweetener", "category_group": "seasonings_sauces", "display_name_vi": "Đường & chất tạo ngọt", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "spice_dry", "category_group": "seasonings_sauces", "display_name_vi": "Gia vị khô", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "seasoning_powder", "category_group": "seasonings_sauces", "display_name_vi": "Hạt nêm & bột ngọt", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "sauce_condiment", "category_group": "seasonings_sauces", "display_name_vi": "Nước chấm & sốt", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "vinegar_cooking_wine", "category_group": "seasonings_sauces", "display_name_vi": "Giấm & rượu nấu ăn", "brand_policy": BrandPolicy.REQUIRED},
    # canned_preserved (3)
    {"category_code": "canned_tomato", "category_group": "canned_preserved", "display_name_vi": "Cà chua hộp", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "canned_veg_fruit", "category_group": "canned_preserved", "display_name_vi": "Rau củ/trái cây đóng hộp", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "pickled_preserved", "category_group": "canned_preserved", "display_name_vi": "Thực phẩm ngâm/đóng hũ", "brand_policy": BrandPolicy.REQUIRED},
    # prepared_food (1)
    {"category_code": "frozen_prepared_food", "category_group": "prepared_food", "display_name_vi": "Thực phẩm chế biến đông lạnh", "brand_policy": BrandPolicy.REQUIRED},
    # dry_goods_staples (6)
    {"category_code": "rice_grain", "category_group": "dry_goods_staples", "display_name_vi": "Gạo & ngũ cốc", "brand_policy": BrandPolicy.CONDITIONAL},
    {"category_code": "noodle_pasta", "category_group": "dry_goods_staples", "display_name_vi": "Mì, pasta, bún/phở khô", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "flour_starch", "category_group": "dry_goods_staples", "display_name_vi": "Bột mì, tinh bột & men", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "dried_legume_nut", "category_group": "dry_goods_staples", "display_name_vi": "Đậu khô, hạt & nấm khô", "brand_policy": BrandPolicy.CONDITIONAL},
    {"category_code": "dried_seaweed", "category_group": "dry_goods_staples", "display_name_vi": "Rong biển & tảo bẹ khô", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "bread_bakery", "category_group": "dry_goods_staples", "display_name_vi": "Bánh mì & bakery", "brand_policy": BrandPolicy.CONDITIONAL},
    # beverage (5)
    {"category_code": "coffee_tea", "category_group": "beverage", "display_name_vi": "Cà phê & trà", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "beverage_rtd", "category_group": "beverage", "display_name_vi": "Đồ uống đóng chai/lon", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "syrup_puree", "category_group": "beverage", "display_name_vi": "Siro, puree & bột pha chế", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "topping_bubble_tea", "category_group": "beverage", "display_name_vi": "Topping, trân châu & thạch pha chế", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "alcohol_spirits", "category_group": "beverage", "display_name_vi": "Rượu & đồ uống có cồn", "brand_policy": BrandPolicy.REQUIRED},
    # non_food (4) — F&B kitchen supplies, equipment, cleaning, office/household
    {"category_code": "cleaning_supplies", "category_group": "non_food", "display_name_vi": "Sản phẩm tẩy rửa & giặt ủi", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "kitchen_consumable", "category_group": "non_food", "display_name_vi": "Vật tư & đồ dùng bếp tiêu hao", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "kitchen_equipment", "category_group": "non_food", "display_name_vi": "Dụng cụ & thiết bị bếp/pha chế", "brand_policy": BrandPolicy.REQUIRED},
    {"category_code": "office_household", "category_group": "non_food", "display_name_vi": "Văn phòng phẩm & gia dụng", "brand_policy": BrandPolicy.REQUIRED},
    # fallback (1) — fail-closed default
    {"category_code": "other_packaged", "category_group": "fallback", "display_name_vi": "Hàng đóng gói khác", "brand_policy": BrandPolicy.REQUIRED},
)


def seed_starter_categories(session: Session) -> int:
    inserted = 0
    for item in STARTER_CATEGORIES:
        existing = session.get(Category, item["category_code"])
        if existing is not None:
            continue
        session.add(
            Category(
                category_code=item["category_code"],
                category_group=item["category_group"],
                display_name_vi=item["display_name_vi"],
                brand_policy=str(item["brand_policy"]),
                review_status=str(ReviewStatus.APPROVED),
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted
