from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, is_empty_container_or_machine, resolve_manufacturing_origin_iso2

# Verified from https://kotavn.com/lien-he/ (GPKD 0314452896 excluded from phone per HG-CONTACT-01).
KOTAVN_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Thương Mại Dịch Vụ ANN (KOTA)",
    "supplier_role": "distributor",
    "city_code": "HCM",
    "address": "152/15 Nguyễn Văn Thương, P. Thạnh Mỹ Tây, TP. Hồ Chí Minh",
    "phone": "+84909420881",
    "secondary_phones": ["+84779592999", "+84917381705", "+84983297999"],
    "website_url": "https://kotavn.com",
    "source_platform": "kotavn",
    "source_supplier_id": "kotavn-hcm",
}

# Canonical brand spellings aligned with the 17 active peer DBs (HG-BRAND-06/07).
_BRAND_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bandros\s+professional\b", re.I), "Andros Professional"),
    (re.compile(r"\bth\s+true\s+milk\b", re.I), "TH True Milk"),
    (re.compile(r"\bngôi\s+sao\s+phương\s+nam\b|\bnspn\b", re.I), "Ngôi Sao Phương Nam"),
    (re.compile(r"\b(?:ông\s+thọ|ong\s+tho)\b", re.I), "ÔNG THỌ"),
    (re.compile(r"\bgolden\s*farm\b", re.I), "Golden Farm"),
    (re.compile(r"\bmama\s+rosa\b", re.I), "Mama Rosa"),
    (re.compile(r"\btrung\s+nguyên\b", re.I), "Trung Nguyên"),
    (re.compile(r"\bphúc\s+long\b", re.I), "Phúc Long"),
    (re.compile(r"\bmilk\s+secret\b", re.I), "Milk Secret"),
    (re.compile(r"\bcacao\s+talk\b", re.I), "CACAO TALK"),
    (re.compile(r"\bding\s*fong\b", re.I), "Ding Fong"),
    (re.compile(r"\blong\s*beach\b", re.I), "LongBeach"),
    (re.compile(r"\bbakers['’]?\s+choice\b|\bbaker\s+choice\b", re.I), "Bakers' Choice"),
    (re.compile(r"\bclassy\s*foods?\b|\bclassy\b", re.I), "Classy Food"),
    (re.compile(r"\btân\s+thanh\s+ngọc\b", re.I), "Tân Thanh Ngọc"),
    (re.compile(r"\btân\s+nam\s+bắc\b", re.I), "Tân Nam Bắc"),
    (re.compile(r"\bnhất\s+hương\b", re.I), "Nhất Hương"),
    (re.compile(r"\bthuận\s+phát\b", re.I), "Thuận Phát"),
    (re.compile(r"\bhùng\s+chương\b", re.I), "Hùng Chương"),
    (re.compile(r"\bđại\s+đồng\s+tiến\b", re.I), "Đại Đồng Tiến"),
    (re.compile(r"\bgood\s+heart\b", re.I), "Good Heart"),
    (re.compile(r"\bhappy\s+barn\b", re.I), "Happy Barn"),
    (re.compile(r"\bable\s+farm\b", re.I), "Able Farm"),
    (re.compile(r"\bmochi\s+jelly\b", re.I), "Mochi Jelly"),
    (re.compile(r"\bsea\s+jelly\b", re.I), "Sea Jelly"),
    (re.compile(r"\bcon\s+cá\s+dẻo\b", re.I), "Con Cá Dẻo"),
    (re.compile(r"\bxuân\s+thịnh\b", re.I), "Xuân Thịnh"),
    (re.compile(r"\blộc\s+phát\b", re.I), "Lộc Phát"),
    (re.compile(r"\bngọc\s+trân\b", re.I), "Ngọc Trân"),
    (re.compile(r"\btấn\s+lộc\b", re.I), "Tấn Lộc"),
    (re.compile(r"\bxuân\s+lộc\b", re.I), "Xuân Lộc"),
    (re.compile(r"\bsóc\s+vàng\b", re.I), "Sóc Vàng"),
    (re.compile(r"\blong\s+an\b", re.I), "Long An"),
    (re.compile(r"\bosterberg\b", re.I), "Osterberg"),
    (re.compile(r"\bteisseire\b", re.I), "Teisseire"),
    (re.compile(r"\bvinamilk\b", re.I), "Vinamilk"),
    (re.compile(r"\bcallebaut\b", re.I), "Callebaut"),
    (re.compile(r"\bprésident\b|\bpresident\b", re.I), "Président"),
    (re.compile(r"\bhershey['’]?s?\b", re.I), "Hershey's"),
    (re.compile(r"\brich['’]?s\b|\brichs\b|\brich\s+base\b", re.I), "Rich's"),
    (re.compile(r"\bicehot\b", re.I), "Icehot"),
    (re.compile(r"\bdavinci\b", re.I), "DaVinci"),
    (re.compile(r"\beurodeli\b", re.I), "Eurodeli"),
    (re.compile(r"\bberrino\b", re.I), "Berrino"),
    (re.compile(r"\bgiffard\b", re.I), "Giffard"),
    (re.compile(r"\bchunky\b", re.I), "Chunky"),
    (re.compile(r"\btorani\b", re.I), "Torani"),
    (re.compile(r"\bhestia\b", re.I), "Hestia"),
    (re.compile(r"\bmaulin\b", re.I), "Maulin"),
    (re.compile(r"\bpomona\b", re.I), "Pomona"),
    (re.compile(r"\bdou\s*x\s*ian\b|\bdouxian\b", re.I), "DOUXIAN"),
    (re.compile(r"\blermao\b|\blemao\b", re.I), "Lermao"),
    (re.compile(r"\bmilklab\b", re.I), "Milklab"),
    (re.compile(r"\bmlekovita\b", re.I), "Mlekovita"),
    (re.compile(r"\bcocoxim\b", re.I), "COCOXIM"),
    (re.compile(r"\boatside\b", re.I), "Oatside"),
    (re.compile(r"\bwonderfarm\b", re.I), "Wonderfarm"),
    (re.compile(r"\bwonderful\b", re.I), "Wonderful"),
    (re.compile(r"\bcarnation\b", re.I), "Carnation"),
    (re.compile(r"\bdaesang\b", re.I), "Daesang"),
    (re.compile(r"\bfavorich\b", re.I), "Favorich"),
    (re.compile(r"\bglofood\b", re.I), "Glofood"),
    (re.compile(r"\bchaokoh\b", re.I), "Chaokoh"),
    (re.compile(r"\bzelachi\b", re.I), "Zelachi"),
    (re.compile(r"\bversatie\b", re.I), "Versatie"),
    (re.compile(r"\bhoneyboy\b", re.I), "Honeyboy"),
    (re.compile(r"\bpurejoy\b", re.I), "Purejoy"),
    (re.compile(r"\bheston\b", re.I), "Heston"),
    (re.compile(r"\bboddob\b", re.I), "Boddob"),
    (re.compile(r"\bprefer\b", re.I), "Prefer"),
    (re.compile(r"\bfrima\b", re.I), "Frima"),
    (re.compile(r"\bnovia\b", re.I), "Novia"),
    (re.compile(r"\bnaita\b", re.I), "Naita"),
    (re.compile(r"\bdpfood\b", re.I), "DPFood"),
    (re.compile(r"\bprince\b", re.I), "Prince"),
    (re.compile(r"\bl[uú]ave\b", re.I), "Lúave"),
    (re.compile(r"\blotus\b", re.I), "Lotus"),
    (re.compile(r"\bhosen\b", re.I), "Hosen"),
    (re.compile(r"\bkronos\b", re.I), "Kronos"),
    (re.compile(r"\bkunhan\b", re.I), "Kunhan"),
    (re.compile(r"\bb-one\b", re.I), "B-one"),
    (re.compile(r"\btrendy\b", re.I), "Trendy"),
    (re.compile(r"\bkerry\b", re.I), "Kerry"),
    (re.compile(r"\brhodes\b", re.I), "Rhodes"),
    (re.compile(r"\baumis\b", re.I), "AUMIS"),
    (re.compile(r"\bciel\b", re.I), "CIEL"),
    (re.compile(r"\bdedu\b", re.I), "Dedu"),
    (re.compile(r"\bzion\b", re.I), "Zion"),
    (re.compile(r"\boreo\b", re.I), "Oreo"),
    (re.compile(r"\bdole\b", re.I), "Dole"),
    (re.compile(r"\bsumi\b", re.I), "Sumi"),
    (re.compile(r"\btcp\b", re.I), "TCP"),
    (re.compile(r"\btim\b", re.I), "TIM"),
    (re.compile(r"\bandros\b", re.I), "Andros"),
    (re.compile(r"\banchor\b", re.I), "Anchor"),
    (re.compile(r"\bemborg\b", re.I), "Emborg"),
    (re.compile(r"\bpuratos\b", re.I), "Puratos"),
    (re.compile(r"\bsun[\s-]*up\b", re.I), "SunUp"),
    (re.compile(r"\bmonin\b", re.I), "Monin"),
    (re.compile(r"\bboduo\b", re.I), "Boduo"),
    (re.compile(r"\btatua\b", re.I), "Tatua"),
    (re.compile(r"\bewald\b", re.I), "Ewald"),
    (re.compile(r"\bnestl[eé]\b", re.I), "Nestlé"),
    (re.compile(r"\bdilmah\b", re.I), "Dilmah"),
    (re.compile(r"\blipton\b", re.I), "Lipton"),
    (re.compile(r"\bmeiji\b", re.I), "Meiji"),
    (re.compile(r"\bnissi\b", re.I), "Nissi"),
    (re.compile(r"\bmosa\b", re.I), "Mosa"),
    (re.compile(r"\bcozy\b", re.I), "Cozy"),
    (re.compile(r"\bdans\b", re.I), "Dans"),
    (re.compile(r"\bmilo\b", re.I), "Milo"),
    (re.compile(r"\bcasadio\b", re.I), "Casadio"),
    (re.compile(r"\bkuvings\b", re.I), "Kuvings"),
    (re.compile(r"\bbreville\b", re.I), "Breville"),
    (re.compile(r"\bnuova\s+simonelli\b|\bnuova\b", re.I), "Nuova Simonelli"),
    (re.compile(r"\bcarimali\b", re.I), "Carimali"),
    (re.compile(r"\bpromix\b", re.I), "Promix"),
    (re.compile(r"\bomniblend\b", re.I), "Omniblend"),
    (re.compile(r"\bgemilai\b", re.I), "Gemilai"),
    (re.compile(r"\bheycaf[eé]\b", re.I), "HeyCafé"),
    (re.compile(r"\blucky\s+thailand\b", re.I), "Lucky Thailand"),
    (re.compile(r"\bpaysan\s+breton\b", re.I), "Paysan Breton"),
    (re.compile(r"\byubann\b", re.I), "Yubann"),
    (re.compile(r"\baslor\b", re.I), "Aslor"),
    (re.compile(r"\byami\b", re.I), "Yami"),
    (re.compile(r"\b1883\b", re.I), "1883"),
    (re.compile(r"\bisi\b", re.I), "iSi"),
)

_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*:\s*([^\n.;]+)", re.I)
_SINGLE_MEASURE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|lít|lit|l|kg|gr|g)(?=$|[\s).,;/|*×x+\-])", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def expand_kotavn_skus(
    items: list[dict[str, Any]],
    variations: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    by_parent: dict[int, list[dict[str, Any]]] = {}
    for v in variations:
        pid = v.get("parent")
        if pid is not None:
            by_parent.setdefault(int(pid), []).append(v)

    expanded: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for parent in items:
        pid = int(parent["id"])
        pvars = by_parent.get(pid)
        if pvars:
            for v in pvars:
                expanded.append((parent, v))
        elif parent.get("type") != "variable":
            expanded.append((parent, None))
    return expanded


def _classify_category(name: str, cat_names: list[str]) -> str:
    low = name.lower()
    cats_low = " | ".join(cat_names).lower()

    # Ingredients BEFORE equipment so "Cà Phê Phin" is coffee_tea, not kitchen_equipment!
    # Check Menu A4/A5 -> office_household, and "túi bắt kem" -> kitchen_consumable BEFORE "dụng cụ làm bánh".
    if re.search(r"^\s*menu\s+a[345]\b", low):
        return "office_household"
    # Unambiguous durable machines/tools/racks FIRST (BEFORE "ly nhựa" consumable and food keywords!).
    # "Cà Phê Phin ..." does NOT match here and routes cleanly to coffee_tea below.
    if re.search(
        r"(?:^máy\s|\bmáy\s+(?:pha|xay|ép|đánh|đóng|dập|làm|nấu|đun)|bình\s+(?:tạo\s+soda|xịt\s+kem|thủy\s+tinh|ủ|đựng)|ca\s+(?:đong|đánh\s+sữa|nhựa)|cân\s+điện\s+tử|cây\s+cán\s+bột|cây\s+đánh\s+bột|cây\s+khuấy\s+cà\s+phê\s+(?:inox|dùng\s+pin)|cọ\s+vệ\s+sinh|cối\s+omniblend|dao\s+cắt|ghim\s+tre|hộp\s+đập\s+bã|hũ\s+rắc\s+bột|khuôn|kệ\s+úp\s+ly|ly\s+(?:euro\s+tumbler|thủy\s+tinh|đong)|miếng\s+vét\s+bột|^phin\s|shaker|tamper|tay\s+cầm\s+đơn|thau\s+trộn|đui\s+bắt\s+kem|đui\s+đúc|vòi\s+pump|bơm\s+siro)",
        low,
    ):
        return "kitchen_equipment"
    if re.search(r"(?:túi\s+bắt\s+kem|giấy\s+chống\s+tràn|túi\s+nylon|túi\s+zip|túi\s+chữ\s+t|túi\s+[12]\s+ly|túi\s+vải\s+lọc|túi\s+lọc\s+trà|ống\s+hút|cây\s+khuấy\s+cà\s+phê\s+nhựa|muỗng\s+nhựa|bình\s+gas|viên\s+gas|isi\s+gas|nắp\s+ly|ly\s+nhựa|ly\s+giấy)", low) or any(
        kw in cats_low for kw in ("giấy chống tràn", "túi bắt kem", "túi nylon, túi zip", "túi vải lọc trà", "ly, túi, hộp", "ống hút")
    ):
        return "kitchen_consumable"

    # Food & beverage categories (most specific -> general).
    if re.search(r"(?:trân\s+châu|\bthạch\b|hạt\s+th[ủu]y\s+tinh|hạt\s+nổ|pudding|vụn\s+bánh\s+quy|topping(?!\s+cream))", low) or "thạch - trân châu" in cats_low:
        return "topping_bubble_tea"
    if re.search(r"(?:syrup|siro|sinh\s+tố|\bmứt\b|nước\s+cốt\s+chanh|nước\s+ép\s+cô\s+đặc|nước\s+trái\s+cây\s+cô\s+đặc|\bsauce\b|sốt\s+pha|chunky|berrino|đá\s+me|tắc\s+xí\s+muội|xí\s+muội\s+mơ|cốt\s+trà\s+bí\s+đao|\btorani\b|\bmonin\b|\bteisseire\b|\bgiffard\b)", low) or any(
        kw in cats_low for kw in ("sinh tố - mứt", "sauce (sốt)", "nước trái cây cô đặc", "syrup + sauce + đường", "syrup 1883")
    ):
        if re.search(r"(?:mật\s+ong|nước\s+đường\s+bắp|nước\s+đường\s+glofood|đường\s+tinh\s+luyện|đường\s+que|đường\s+nâu|đường\s+cát|đường\s+phèn|đường\s+đen\s+gói)", low) and not re.search(r"(?:syrup|siro)", low):
            return "sugar_sweetener"
        return "syrup_puree"
    if re.search(r"(?:bột\s+milo\b)", low):
        return "syrup_puree"
    if re.search(r"(?:bột\s+váng\s+sữa\s+phô\s+mai|phô\s*mai|cream\s+cheese|mascarpone|\bbơ\s+lạt\b|\bbơ\s+mặn\b|\bbơ\s+động\s+vật\b|\bbơ\s+thực\s+vật\b)", low):
        return "butter_cheese"
    if re.search(r"(?:milk\s+foam|whipping|topping\s+cream|kem\s+xịt|kem\s+béo|kem\s+lỏng|kem\s+nấu|kem\s+sữa\s+pb|kem\s+đa\s+năng|kem\s+pha\s+chế|sữa\s+tươi|sữa\s+đặc|sữa\s+yến\s+mạch|tài\s+lộc\s+sữa|sữa\s+béo|sữa\s+chua|carnation)", low) or any(
        kw in cats_low for kw in ("sữa tươi", "sữa đặc", "kem pha chế")
    ):
        return "milk_cream"
    if re.search(r"(?:cà\s+phê|\bcafe\b|quế\s+hoa\s+sấy|\btrà\s+(?:đen|xanh|ô\s+long|oolong|nhài|lài|túi\s+lọc|lá|đào|vải|bắc|thái|gạo\s+rang|hồng\s+trà|gừng)|hồng\s+trà|\bann\s+500gr\b)", low) or "trà & cà phê" in cats_low:
        return "coffee_tea"
    if re.search(r"(?:nước\s+dừa\s+(?:tươi|xiêm))", low):
        return "beverage_rtd"
    if re.search(r"(?:muối\s+hồng\s+himalaya|\bmuối\s+hầm|\bmuối\s+biển\s+tinh)", low) or (
        re.search(r"\bmuối\b", low) and "mứt" not in low and "milk foam" not in low
    ):
        return "salt"
    if re.search(r"(?:trái\s+cây\s+đóng\s+hộp|đào\s+ngâm|vải\s+(?:thiều\s+)?ngâm|nhãn\s+ngâm|dứa\s+ngâm|cherry\s+ngâm|hạt\s+sen\s+(?:đóng\s+lon|ngâm)|củ\s+năng\s+ngâm|quýt\s+ngâm|hoa\s+atiso\s+đỏ|dâu\s+tằm|thốt\s+nốt|chè\s+đậu\s+đỏ|nước\s+cốt\s+dừa)", low) or "trái cây đóng hộp" in cats_low:
        return "canned_veg_fruit"
    if re.search(r"(?:mật\s+ong|\bđường\s)", low) or cats_low == "đường":
        return "sugar_sweetener"
    if re.search(r"(?:bột\s+kem\s+béo|bột\s+kem\s+sữa|bột\s+sữa\b|bột\s+kem\s+trứng|bột\s+khoai\s+môn|bột\s+frappe|bột\s+chanh|bột\s+matcha)", low):
        return "syrup_puree"
    if re.search(r"(?:bột\s+|gelatin|cacao|ca\s+cao|chocolate|socola)", low) or any(
        kw in cats_low for kw in ("bột pha chế", "bột làm bánh", "các loại chocolate")
    ):
        return "flour_starch"
    if re.search(r"(?:hạt\s+chia|hạnh\s+nhân|vụn\s+dừa)", low) or "quả & hạt khô" in cats_low:
        return "dried_legume_nut"
    if "phô mai" in cats_low and not re.search(r"\b(?:sữa|whipping|kem\s+béo|kem\s+lỏng|kem\s+nấu)\b", low):
        return "butter_cheese"

    # Durable kitchen/barware equipment (safe: coffee/syrup/topping already caught above!).
    if is_empty_container_or_machine(name) or re.search(
        r"(?:bar\s*spoon|bàn\s+xoay|bình\s+tạo\s+soda|bình\s+xịt\s+kem|bình\s+thủy\s+tinh|bình\s+ủ|bình\s+đựng|ca\s+đong|ca\s+đánh\s+sữa|ca\s+nhựa|cân\s+điện\s+tử|cây\s+khuấy\s+cà\s+phê\s+(?:inox|dùng\s+pin)|chuông\s+phục\s+vụ|chày\s+cán|cọ\s+quét|cối\s+omniblend|\bdao\b|ghim\s+tre|khuôn|kéo\s|kệ\s+úp\s+ly|ly\s+euro\s+tumbler|ly\s+thủy\s+tinh|ly\s+đong|máy\s|\bmâm\b|phin\s|shaker|tamper|tay\s+cầm\s+đơn|thau\s|thìa\s+đong|muỗng\s+(?:đong|lường|xúc)|thớt|vét\s+bột|vòi\s+pump|vợt\s|xô\s+đá|xúc\s+đá|gắp\s+đá|đui\s+bắt\s+kem|đui\s+đúc|bơm\s+siro|pump\s+)",
        low,
    ) or any(kw in cats_low for kw in ("ly thủy tinh", "kệ úp ly", "máy móc thiết bị", "dụng cụ làm bánh", "dụng cụ phục vụ", "dụng cụ pha chế")):
        return "kitchen_equipment"
    return "other_packaged"


def _extract_brand(name: str, cat_names: list[str], desc_text: str = "") -> str | None:
    # HG-BRAND-07: verified brand in product title always wins over WP category.
    norm_name = name.replace("\u2019", "'")
    low_name = norm_name.lower()
    low_desc = desc_text.lower()
    for pat, canonical in _BRAND_RULES:
        # Guard "TIM" against Vietnamese "Khuôn Tim" (heart-shaped cake mold).
        if canonical == "TIM" and "khuôn tim" in low_name:
            continue
        if pat.search(norm_name):
            return canonical
    # Safe title-typo / shorthand resolutions explicitly verified in description.
    # Note: ANN 500gr shares distributor legal name ("Công ty TNHH TMDV ANN") while KOTA only
    # lists "Prefer" as its house label -> keep brand=None per SP-01.
    if "tuatua" in low_name and "tatua" in low_desc:
        return "Tatua"
    if "tài lộc" in low_name and "vinamilk" in low_desc:
        return "Vinamilk"
    if "kem sữa pb" in low_name and "paysan breton" in low_desc:
        return "Paysan Breton"
    if "hạt thủy tinh yogurt" in low_name and "hùng chương" in low_desc:
        return "Hùng Chương"
    if "crm 3200b" in low_name and "gemilai" in low_desc:
        return "Gemilai"
    if "hc600" in low_name and re.search(r"heycaf[eé]", low_desc):
        return "HeyCafé"
    if re.search(r"brand\s*:\s*lucky\s+thailand", low_desc):
        return "Lucky Thailand"
    cats_joined = " | ".join(cat_names)
    for pat, canonical in _BRAND_RULES:
        if canonical == "TIM" and "khuôn tim" in low_name:
            continue
        if pat.search(cats_joined):
            return canonical
    return None


def _parse_unit_and_content(name: str, category_code: str, desc_text: str = "") -> tuple[str, str | None, str | None]:
    # HG-PACK-01: equipment & empty consumables NEVER map vessel capacity into net_content.
    if category_code in ("kitchen_equipment", "kitchen_consumable", "office_household") or is_empty_container_or_machine(name):
        return "pcs", None, None
    # Strip "túi lọc", inner tea-bag counts ("25 Túi"), and "tàu hũ" before matching units.
    safe = re.sub(r"trà\s+túi\s+lọc|túi\s+lọc|tàu\s+h[ủũ]", "", name, flags=re.I)
    if re.search(r"túi\s+lọc", name, re.I):
        safe = re.sub(r"\b\d+\s*túi\b", "", safe, flags=re.I)
    low = safe.lower()
    if "thùng" in low and "(phân loại: thùng)" in low:
        return "carton", None, None
    if "(phân loại: lẻ)" in low:
        unit = "pack"
    elif re.search(r"\b(?:chai|bottle)\b", low):
        unit = "bottle"
    elif re.search(r"\blon\b", low):
        unit = "can"
    elif re.search(r"\bhũ\b|\blọ\b", low):
        unit = "jar"
    elif re.search(r"\bhộp\b", low):
        unit = "box"
    elif re.search(r"\bgói\b", low):
        unit = "pack"
    elif re.search(r"\btúi\b|\bbịch\b", low):
        unit = "bag"
    elif re.search(r"\bthùng\b", low):
        unit = "carton"
    else:
        unit = "pcs"

    # Guard range weights.
    if re.search(r"\d+(?:[.,]\d+)?\s*-\s*\d+(?:[.,]\d+)?\s*(?:ml|l|kg|gr|g)\b", safe, re.I):
        return unit, None, None
    # Multi-sachet jelly/powder boxes: e.g. "(10 gói/hộp x 12gr)" -> 120 g total box weight.
    mbox = re.search(r"(\d+)\s*gói\s*/\s*hộp\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|g)\b", safe, re.I)
    if mbox and "trà" not in low:
        from decimal import Decimal
        total = Decimal(mbox.group(1)) * Decimal(mbox.group(2).replace(",", "."))
        nc_u = "kg" if mbox.group(3).lower() == "kg" else "g"
        return "box", format(total.normalize(), "f"), nc_u
    mm = _SINGLE_MEASURE_RE.search(safe)
    if mm:
        qty = mm.group(1).replace(",", ".")
        raw_u = mm.group(2).lower()
        nc_u = "ml" if raw_u == "ml" else ("l" if raw_u in ("l", "lit", "lít") else ("kg" if raw_u == "kg" else "g"))
        return unit, qty, nc_u
    # Fallback ONLY for truncated "700m" title typo verified in structured description ("Dung tích: 700ml").
    if re.search(r"\b(\d{3,4})m\b", safe, re.I):
        dm = re.search(r"(?:thể\s*tích|dung\s*tích)\s*:\s*(\d+(?:[.,]\d+)?)\s*ml\b", desc_text, re.I)
        if dm:
            return unit, dm.group(1).replace(",", "."), "ml"
    return unit, None, None


class KotavnAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://kotavn.com (HCM)."""

    source_platform = "kotavn"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified verbatim on /quy-dinh-gia-ban-va-hinh-thuc-thanh-toan/: "Giá trên website chưa bao gồm VAT."
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any], variation: dict[str, Any] | None = None) -> dict[str, Any]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        if variation is not None:
            vid = str(variation["id"])
            var_label = _clean_text(variation.get("variation"))
            name = f"{base_name} ({var_label})" if var_label else base_name
            raw_sku = _clean_text(variation.get("sku"))
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"KOTA-{pid}-V{vid}"
            prices = variation.get("prices") or {}
            url = variation.get("permalink") or raw_record.get("permalink")
        else:
            name = base_name
            raw_sku = _clean_text(raw_record.get("sku"))
            sku = f"{raw_sku}-P{pid}" if raw_sku else f"KOTA-{pid}"
            prices = raw_record.get("prices") or {}
            url = raw_record.get("permalink")

        full_txt = _strip_html(raw_record.get("short_description")) + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        category_code = _classify_category(base_name, cat_names)
        brand = _extract_brand(base_name, cat_names, full_txt)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, category_code, full_txt)

        origin_iso = None
        origin_region = None
        om = _ORIGIN_LINE_RE.search(full_txt)
        if om:
            cand = _clean_text(om.group(1)).split("|")[0].split(", thành phần")[0].strip(" .,;")
            code = resolve_manufacturing_origin_iso2(cand)
            if code is not None:
                origin_iso = code
                origin_region = cand

        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": KOTAVN_SUPPLIER,
            "distributor": KOTAVN_SUPPLIER,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": True if brand is not None else None,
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
                "platform": "kotavn_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://kotavn.com/wp-json/wc/store/v1/products",
                # Verified verbatim on https://kotavn.com/quy-dinh-gia-ban-va-hinh-thuc-thanh-toan/:
                # "Giá trên website chưa bao gồm VAT." (VAT % rate not disclosed).
                "price_includes_vat": False,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
