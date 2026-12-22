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

counts, names, rap = {}, {}, {}
for it in owned.values():
    a = it["assetId"]
    counts[a] = counts.get(a, 0) + 1
    names[a] = it.get("name", "")
    rap[a] = it.get("recentAveragePrice") or 0
out = [[a, names[a], counts[a], rap[a]] for a in counts]
json.dump(out, open("docs/inventory.json", "w"), separators=(",", ":"))
print(len(out), "different items,", sum(counts.values()), "total")
