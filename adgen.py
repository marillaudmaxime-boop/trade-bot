"""Builds a random trade ad from your own inventory, honouring for_trade / not_for_trade."""
import json
import os
import random
import time
from pathlib import Path

import requests

CONFIG_FILE = Path(__file__).resolve().parent / os.environ.get("CONFIG_FILE", "config.json")
_cache = {"t": 0.0, "items": []}


def _inventory(user_id: int, cookie: str):
    """All collectible (limited) items you own: [{'id': assetId, 'name': str}, ...]."""
    if time.time() - _cache["t"] < 600 and _cache["items"]:
        return _cache["items"]
    items, cursor = {}, ""
    while True:
        r = requests.get(
            f"https://inventory.roblox.com/v1/users/{user_id}/assets/collectibles",
            params={"limit": 100, "sortOrder": "Asc", "cursor": cursor},
            cookies={".ROBLOSECURITY": cookie},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        for it in data.get("data", []):
            items[it["assetId"]] = it.get("name", "")
        cursor = data.get("nextPageCursor")
        if not cursor:
            break
    _cache["t"], _cache["items"] = time.time(), [{"id": k, "name": v} for k, v in items.items()]
    return _cache["items"]


def _load_config() -> dict:
    """Always use the latest saved ads: a run can last 45 minutes, so re-read the repo's file before each ad."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        try:
            r = requests.get(
                f"https://api.github.com/repos/{repo}/contents/{CONFIG_FILE.name}",
                headers={"Accept": "application/vnd.github.raw+json", "Cache-Control": "no-cache"},
                timeout=20,
            )
            if r.status_code == 200:
                return json.loads(r.text)
        except Exception as e:
            print("Could not fetch the latest config, using the checked-out one:", e)
    return json.loads(CONFIG_FILE.read_text())


INV_FILE = Path(__file__).resolve().parent / os.environ.get("INV_FILE", "docs/inventory.json")


def _owned_counts():
    """{item id: copies owned} from the inventory file the update-items job refreshes. None if unavailable."""
    try:
        data = json.loads(INV_FILE.read_text())
        counts = {int(row[0]): int(row[2]) for row in data}
        return counts or None  # an empty file means the download failed: do not filter
    except Exception:
        return None


def _owns(ad: dict, counts: dict) -> bool:
    need = {}
    for i in ad.get("offer_item_ids", []):
        need[i] = need.get(i, 0) + 1
    return all(counts.get(i, 0) >= n for i, n in need.items())


def random_ad(user_id: int, cookie: str) -> dict:
    """Dispatcher: config 'mode' is 'fixed' (your own ads), 'random', or 'mixed'."""
    cfg = _load_config()
    mode = cfg.get("mode", "random")
    ads = [a for a in cfg.get("ads", []) if not a.get("disabled")]
    banned = set(cfg.get("not_for_trade", []))
    ads = [a for a in ads if not banned & set(a.get("offer_item_ids", []))]  # never offer banned items
    counts = _owned_counts()
    if counts is not None:
        owned = [a for a in ads if _owns(a, counts)]
        if len(owned) < len(ads):
            print(f"Skipping {len(ads) - len(owned)} ad(s) offering items not in your inventory")
        ads = owned
    if mode == "fixed" and not ads:
        raise RuntimeError("mode is fixed but config.json has no usable ads yet")
    if mode == "fixed":
        ad = ads[int(time.time() // 900) % len(ads)]  # rotate in order, one per 15-min slot
        return {k: ad.get(k, []) for k in ("offer_item_ids", "request_item_ids", "request_tags")}
    if mode == "mixed" and ads and random.random() < 0.5:
        ad = random.choice(ads)
        return {k: ad.get(k, []) for k in ("offer_item_ids", "request_item_ids", "request_tags")}
    return _random_ad(user_id, cookie, cfg)


def _random_ad(user_id: int, cookie: str, cfg: dict) -> dict:
    banned_ids = set(cfg.get("not_for_trade", []))
    banned_words = [w.lower() for w in cfg.get("not_for_trade_names", [])]
    allowed_ids = set(cfg.get("for_trade", []))  # empty = every owned item that isn't banned

    pool = []
    for it in _inventory(user_id, cookie):
        if it["id"] in banned_ids:
            continue
        if any(w in it["name"].lower() for w in banned_words):
            continue
        if allowed_ids and it["id"] not in allowed_ids:
            continue
        pool.append(it["id"])
    if not pool:
        raise RuntimeError("No tradable items left after filtering (check config.json / inventory)")

    lo, hi = cfg.get("offer_count", [1, 2])
    offer = random.sample(pool, min(len(pool), random.randint(lo, min(hi, 4))))

    wanted = [i for i in cfg.get("wanted_item_ids", []) if i not in offer]
    lo, hi = cfg.get("request_count", [0, 2])
    request = random.sample(wanted, min(len(wanted), random.randint(lo, min(hi, 4)))) if wanted else []

    tag_sets = cfg.get("request_tags_pool", [["any"]])
    tags = random.choice(tag_sets) if (not request or random.random() < 0.5) else []
    if not request and not tags:
        tags = ["any"]
    return {"offer_item_ids": offer, "request_item_ids": request, "request_tags": tags}
