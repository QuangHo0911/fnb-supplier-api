"""Build a verified read-only offer_id -> real product image URL index outside Git.

Reads ONLY existing sealed raw snapshots in ~/Artifacts/fnb-supplier-api/ and
matches strictly by exact SKU, supplierInternalCode, product/variant ID, or
canonicalized product URL/path against master.db (mode=ro). Never fabricates
or fuzzy-guesses images and never mutates master.db.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import sqlite3
from typing import Any
from urllib.parse import urlsplit

DEFAULT_BASE = Path.home() / "Artifacts" / "fnb-supplier-api"
DEFAULT_DB = DEFAULT_BASE / "master.db"
DEFAULT_OUT = DEFAULT_BASE / "offer_images_index.json"

SLUG_RAW_FILES: dict[str, str] = {
    "kamereo": "kamereo_latest_raw.json",
    "foodlife": "foodlife/foodlife_latest_raw.json",
    "topvietfood": "topvietfood/topvietfood_latest_raw.json",
    "cloudmart": "cloudmart/cloudmart_latest_raw.json",
    "hifood": "hifood/hifood_latest_raw.json",
    "vinbar": "vinbar/vinbar_latest_raw.json",
    "phuocvihoian": "phuocvihoian/phuocvihoian_latest_raw.json",
    "tamvietsupply": "tamvietsupply/tamvietsupply_latest_raw.json",
    "hlfoods": "hlfoods/hlfoods_latest_raw.json",
    "haisan24h": "haisan24h/haisan24h_latest_raw.json",
    "tongkhonuockhoang": "tongkhonuockhoang/tongkhonuockhoang_latest_raw.json",
    "hutrapack": "hutrapack/hutrapack_latest_raw.json",
    "anbinhphat": "anbinhphat/anbinhphat_latest_raw.json",
    "biogreen": "biogreen/biogreen_latest_raw.json",
    "bactom": "bactom/bactom_latest_raw.json",
    "labanfood": "labanfood/labanfood_latest_raw.json",
    "queenpack": "queenpack/queenpack_latest_raw.json",
    "kotavn": "kotavn/kotavn_latest_raw.json",
    "mrrocoffee": "mrrocoffee/mrrocoffee_latest_raw.json",
    "zinfood": "zinfood/zinfood_latest_raw.json",
    "organica": "organica/organica_latest_raw.json",
    "thucphamvietnam": "thucphamvietnam/thucphamvietnam_latest_raw.json",
    "redapron": "redapron/redapron_raw.json",
    "lsplace": "lsplace/lsplace_raw.json",
    "qkawine": "qkawine/qkawine_raw.json",
    "winecellar": "winecellar/winecellar_raw.json",
    "ruouvn": "ruouvn/ruouvn_raw.json",
}

_PLATFORM_TO_SLUG = {
    "kamereo_hcm": "kamereo",
    "kamereo_hn": "kamereo",
    "anbinhphat_hcm": "anbinhphat",
    "bactom_han": "bactom",
    "biogreen_dad": "biogreen",
    "biogreen_hcm": "biogreen",
    "cloudmart_dad": "cloudmart",
    "cloudmart_hcm": "cloudmart",
    "foodlife_dad": "foodlife",
    "haisan24h_han": "haisan24h",
    "hifood_hn": "hifood",
    "hlfoods_dad": "hlfoods",
    "hutrapack_dad": "hutrapack",
    "hutrapack_han": "hutrapack",
    "hutrapack_hcm": "hutrapack",
    "kotavn_hcm": "kotavn",
    "labanfood_dad": "labanfood",
    "labanfood_han": "labanfood",
    "labanfood_hcm": "labanfood",
    "lsplace_hn": "lsplace",
    "mrrocoffee_dad": "mrrocoffee",
    "organica_hcm": "organica",
    "phuocvihoian_dad": "phuocvihoian",
    "qkawine_hn": "qkawine",
    "queenpack_han": "queenpack",
    "queenpack_hcm": "queenpack",
    "redapron_dad": "redapron",
    "redapron_hcm": "redapron",
    "redapron_hn": "redapron",
    "ruouvn_dad": "ruouvn",
    "ruouvn_hcm": "ruouvn",
    "ruouvn_hn": "ruouvn",
    "tamvietsupply_hcm": "tamvietsupply",
    "thucphamvietnam_hn": "thucphamvietnam",
    "tongkhonuockhoang_han": "tongkhonuockhoang",
    "topvietfood_dad": "topvietfood",
    "vinbar_hcm": "vinbar",
    "winecellar_dad": "winecellar",
    "winecellar_hcm": "winecellar",
    "winecellar_hn": "winecellar",
    "zinfood_dad": "zinfood",
    "zinfood_hcm": "zinfood",
    "zinfood_hn": "zinfood",
}

_TRAILING_ID_RE = re.compile(r"(\d+)")
_VARIANT_SKU_RE = re.compile(r"-V(\d+)$")
_DASH_NUM_PAIR_RE = re.compile(r"-(\d+)-(\d+)$")


def _safe_img_url(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    u = raw.strip()
    if u.startswith("//"):
        u = "https:" + u
    if not u.startswith(("https://", "http://")):
        return None
    try:
        p = urlsplit(u)
        if not p.hostname:
            return None
        # Reject WooCommerce/Shopify obvious placeholder SVGs or blank gif data URIs
        low = p.path.lower()
        if "woocommerce-placeholder" in low or "no-image" in low or "default-image" in low:
            return None
        # Prefer https to avoid mixed content
        if u.startswith("http://"):
            u = "https://" + u[7:]
        return u
    except ValueError:
        return None


def _canon_path(url: str | None) -> str | None:
    if not url:
        return None
    try:
        p = urlsplit(url.strip())
        path = p.path.rstrip("/").lower()
        return path or None
    except ValueError:
        return None


def _pick_image(item: dict[str, Any]) -> str | None:
    # Kamereo
    if item.get("imageUrl"):
        u = _safe_img_url(item["imageUrl"])
        if u:
            return u
    # WooCommerce / Haravan images list
    imgs = item.get("images")
    if isinstance(imgs, list) and imgs:
        first = imgs[0]
        if isinstance(first, dict):
            # Prefer thumbnail on WooCommerce for fast lightweight scanning (247-450px)
            for key in ("thumbnail", "src", "url"):
                u = _safe_img_url(first.get(key))
                if u:
                    return u
        elif isinstance(first, str):
            u = _safe_img_url(first)
            if u:
                return u
    # Haravan / Sapo featured image objects/strings
    for key in ("image", "featured_image", "thumbnail"):
        val = item.get(key)
        if isinstance(val, dict):
            for sub in ("src", "thumbnail", "url"):
                u = _safe_img_url(val.get(sub))
                if u:
                    return u
        elif isinstance(val, str):
            u = _safe_img_url(val)
            if u:
                return u
    return None


def _extract_lookup_maps(slug: str, data: Any) -> dict[str, dict[str, str]]:
    by_sku: dict[str, str] = {}
    by_id: dict[str, str] = {}
    by_var_id: dict[str, str] = {}
    by_path: dict[str, str] = {}
    by_handle: dict[str, str] = {}

    if slug == "kamereo":
        for region_data in (data.get("regions") or {}).values():
            for it in (region_data.get("items") or []):
                img = _pick_image(it)
                if not img:
                    continue
                code = str(it.get("supplierInternalCode") or "").strip()
                if code:
                    by_sku.setdefault(code.upper(), img)
                pid = str(it.get("id") or "").strip()
                if pid:
                    by_id.setdefault(pid, img)
        return {"sku": by_sku, "id": by_id, "var_id": by_var_id, "path": by_path, "handle": by_handle}

    items: list[dict[str, Any]] = []
    if isinstance(data, dict):
        raw_items = data.get("items")
        if isinstance(raw_items, list):
            items.extend(x for x in raw_items if isinstance(x, dict))
        regions = data.get("regions")
        if isinstance(regions, dict):
            for rv in regions.values():
                if isinstance(rv, list):
                    items.extend(x for x in rv if isinstance(x, dict))
                elif isinstance(rv, dict) and isinstance(rv.get("items"), list):
                    items.extend(x for x in rv["items"] if isinstance(x, dict))
        elif isinstance(regions, list):
            for rv in regions:
                if isinstance(rv, dict) and isinstance(rv.get("items"), list):
                    items.extend(x for x in rv["items"] if isinstance(x, dict))
        raw_vars = data.get("variations")
        if isinstance(raw_vars, dict):
            for parent_id, vlist in raw_vars.items():
                if not isinstance(vlist, list):
                    continue
                for v in vlist:
                    if not isinstance(v, dict):
                        continue
                    vimg = _pick_image(v)
                    if vimg:
                        if v.get("id") is not None:
                            by_var_id.setdefault(str(v["id"]), vimg)
                        if v.get("sku"):
                            by_sku.setdefault(str(v["sku"]).strip().upper(), vimg)
        elif isinstance(raw_vars, list):
            for v in raw_vars:
                if not isinstance(v, dict):
                    continue
                vimg = _pick_image(v)
                if vimg:
                    if v.get("id") is not None:
                        by_var_id.setdefault(str(v["id"]), vimg)
                    if v.get("sku"):
                        by_sku.setdefault(str(v["sku"]).strip().upper(), vimg)

    for it in items:
        img = _pick_image(it)
        if not img:
            continue
        pid = it.get("id")
        if pid is not None:
            by_id.setdefault(str(pid), img)
        sku = it.get("sku")
        if sku:
            by_sku.setdefault(str(sku).strip().upper(), img)
        permalink = it.get("permalink")
        if permalink:
            cp = _canon_path(str(permalink))
            if cp:
                by_path.setdefault(cp, img)
        handle = it.get("handle") or it.get("alias")
        if handle:
            h = str(handle).strip().lower().strip("/")
            if h:
                by_handle.setdefault(h, img)
                by_path.setdefault(f"/products/{h}", img)
                by_path.setdefault(f"/{h}", img)
        # Variant-level images on Haravan/Sapo
        variants = it.get("variants")
        if isinstance(variants, list):
            # Also map image_id -> src when Haravan variants carry image_id
            img_by_img_id: dict[str, str] = {}
            for im in (it.get("images") or []):
                if isinstance(im, dict) and im.get("id") is not None:
                    iu = _safe_img_url(im.get("src") or im.get("url"))
                    if iu:
                        img_by_img_id[str(im["id"])] = iu
            for v in variants:
                if not isinstance(v, dict):
                    continue
                vimg = None
                if v.get("image_id") is not None:
                    vimg = img_by_img_id.get(str(v["image_id"]))
                if not vimg and v.get("featured_image"):
                    fi = v["featured_image"]
                    vimg = _safe_img_url(fi.get("src") if isinstance(fi, dict) else fi)
                vimg = vimg or img
                if v.get("id") is not None:
                    by_var_id.setdefault(str(v["id"]), vimg)
                if v.get("sku"):
                    by_sku.setdefault(str(v["sku"]).strip().upper(), vimg)

    return {"sku": by_sku, "id": by_id, "var_id": by_var_id, "path": by_path, "handle": by_handle}


def _match_offer_image(
    maps: dict[str, dict[str, str]],
    sku: str | None,
    url: str | None,
) -> str | None:
    if sku:
        sku_s = sku.strip()
        up = sku_s.upper()
        if up in maps["sku"]:
            return maps["sku"][up]
        # Variant suffix like BGR-17967-V17969, ZF-1078588726-V1178906382, 00318582-V1179460292
        m_var = _VARIANT_SKU_RE.search(sku_s)
        if m_var:
            vid = m_var.group(1)
            if vid in maps["var_id"]:
                return maps["var_id"][vid]
        # Pair suffix like VB-1078337053-1178375766, HF-99722183-242691786
        m_pair = _DASH_NUM_PAIR_RE.search(sku_s)
        if m_pair:
            pid, vid = m_pair.group(1), m_pair.group(2)
            if vid in maps["var_id"]:
                return maps["var_id"][vid]
            if pid in maps["id"]:
                return maps["id"][pid]
        # Prefix-ID like ABP-7453, CM-18618, WCL-111891, FL-4444
        parts = sku_s.split("-")
        for part in reversed(parts):
            if part.isdigit() and part in maps["id"]:
                return maps["id"][part]
    if url:
        cp = _canon_path(url)
        if cp:
            if cp in maps["path"]:
                return maps["path"][cp]
            last_seg = cp.rsplit("/", 1)[-1]
            if last_seg in maps["handle"]:
                return maps["handle"][last_seg]
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    slug_maps: dict[str, dict[str, dict[str, str]]] = {}
    for slug, rel in SLUG_RAW_FILES.items():
        fp = args.base / rel
        if not fp.is_file():
            print(f"[WARN] Missing raw snapshot: {fp}")
            slug_maps[slug] = {"sku": {}, "id": {}, "var_id": {}, "path": {}, "handle": {}}
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        slug_maps[slug] = _extract_lookup_maps(slug, data)

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT offer_id, source_platform, source_sku, source_url FROM offers ORDER BY offer_id"
    ).fetchall()
    con.close()

    images: dict[str, str] = {}
    hit_by_slug: Counter[str] = Counter()
    tot_by_slug: Counter[str] = Counter()

    for offer_id, platform, sku, url in rows:
        slug = _PLATFORM_TO_SLUG.get(platform)
        if not slug:
            continue
        tot_by_slug[slug] += 1
        img = _match_offer_image(slug_maps.get(slug, {}), sku, url)
        if img:
            images[offer_id] = img
            hit_by_slug[slug] += 1

    print(f"TOTAL MATCHED: {len(images)} / {len(rows)} ({(len(images)/len(rows)*100) if rows else 0:.2f}%)")
    for slug in sorted(tot_by_slug):
        h = hit_by_slug[slug]
        t = tot_by_slug[slug]
        print(f"  {slug:20s}: {h:6d} / {t:6d} ({h/t*100:5.1f}%)")

    payload = {
        "meta": {
            "built_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "db_path": args.db.name,
            "total_offers": len(rows),
            "matched_offers": len(images),
            "coverage_pct": round((len(images) / len(rows) * 100), 2) if rows else 0.0,
            "by_slug": {s: {"matched": hit_by_slug[s], "total": tot_by_slug[s]} for s in sorted(tot_by_slug)},
        },
        "images": images,
    }
    tmp = args.out.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(args.out)
    print(f"WROTE: {args.out} ({args.out.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
