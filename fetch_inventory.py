"""Downloads your collectible (limited) inventory to docs/inventory.json: [[assetId, name, count, rap], ...].
Asks Roblox once without a filter, then once per item type (faces, heads, accessories...) and merges by userAssetId."""
import json
import os
import sys
import time

import requests

uid = os.environ["ROBLOX_USER_ID"].strip()
TYPES = [None, "Face", "Head", "Hat", "Gear", "HairAccessory", "FaceAccessory", "NeckAccessory",
         "ShoulderAccessory", "FrontAccessory", "BackAccessory", "WaistAccessory", "Shirt", "Pants",
         "TShirt", "Package", "Torso", "RightArm", "LeftArm", "LeftLeg", "RightLeg",
         "DynamicHead", "EyebrowAccessory", "EyelashAccessory", "EmoteAnimation", "MoodAnimation"]
owned = {}  # userAssetId -> item
fatal = False


def get_url(url, params):
    for attempt in range(6):
        r = requests.get(url, params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        return r
    return r


def get(params):
    for attempt in range(6):
        r = requests.get(f"https://inventory.roblox.com/v1/users/{uid}/assets/collectibles", params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        return r
    return r


for t in TYPES:
    cursor = ""
    while True:
        params = {"limit": 100, "sortOrder": "Asc", "cursor": cursor}
        if t:
            params["assetType"] = t
        r = get(params)
        if r.status_code != 200:
            if t is None:
                print("Inventory request failed:", r.status_code, r.text[:200])
                if r.status_code in (400, 403):
                    print("Your inventory may be private. Roblox Settings > Privacy > Inventory.")
                fatal = True
            else:
                print("Type", t, "skipped:", r.status_code)
            break
        data = r.json()
        for it in data.get("data", []):
            owned[it["userAssetId"]] = it
        cursor = data.get("nextPageCursor")
        if not cursor:
            break
        time.sleep(0.5)
    if fatal:
        sys.exit(0)  # keep the old file, don't fail the job
    time.sleep(0.5)


# Newer item types (dynamic heads...) are not in the legacy collectibles list. Read the general inventory
# for those types and keep only items that Rolimons knows as limiteds.
import re

try:
    listing = json.load(open("docs/items.json"))
except Exception:
    listing = []
known = {i[0] for i in listing}
by_name = {}
for i in listing:
    by_name.setdefault(i[1].strip().lower(), []).append(i)


def match_by_name(name):
    """Dynamic heads have new asset IDs. Match them to the Rolimons item with the same name (unique names only)."""
    clean = re.sub(r"\s*-\s*(dynamic head|head)\s*$", "", name.strip(), flags=re.I).strip().lower()
    hits = by_name.get(clean, [])
    return hits[0] if len(hits) == 1 else None
for kind in ("DynamicHead", "Head", "Face"):
    cursor, found = "", 0
    while True:
        r = get_url(f"https://inventory.roblox.com/v2/users/{uid}/inventory", {"assetTypes": kind, "limit": 100, "sortOrder": "Asc", "cursor": cursor})
        if r.status_code != 200:
            print("v2 inventory", kind, "status", r.status_code, r.text[:120])
            break
        data = r.json()
        rows = data.get("data", [])
        if rows and found == 0:
            print("v2 inventory", kind, "sample keys:", sorted(rows[0].keys()))
        for n, it in enumerate(rows):
            aid = it.get("assetId") or it.get("id")
            nm = it.get("assetName") or it.get("name", "")
            if aid not in known and kind == "DynamicHead":
                m = match_by_name(nm)
                if m:
                    aid, nm = m[0], m[1].strip()
            if aid in known:
                key = it.get("userAssetId") or it.get("instanceId") or it.get("collectibleItemInstanceId") or f"{kind}-{aid}-{found}-{n}"
                if key not in owned:
                    owned[key] = {"assetId": aid, "name": nm, "recentAveragePrice": 0}
        found += len(rows)
        cursor = data.get("nextPageCursor")
        if not cursor:
            break
        time.sleep(0.5)
    print("v2 inventory", kind, ":", found, "items scanned;", len(known), "known limiteds")
    time.sleep(0.5)

counts, names, rap = {}, {}, {}
for it in owned.values():
    a = it["assetId"]
    counts[a] = counts.get(a, 0) + 1
    names[a] = it.get("name", "")
    rap[a] = it.get("recentAveragePrice") or 0
out = [[a, names[a], counts[a], rap[a]] for a in counts]
json.dump(out, open(os.environ.get("INV_OUT", "docs/inventory.json"), "w"), separators=(",", ":"))
print(len(out), "different items,", sum(counts.values()), "total")
