"""Downloads your collectible (limited) inventory to docs/inventory.json: [[assetId, name, count], ...]."""
import json
import os
import sys
import time

import requests

uid = os.environ["ROBLOX_USER_ID"].strip()
counts, names, rap, cursor = {}, {}, {}, ""
while True:
    for attempt in range(5):
        r = requests.get(
            f"https://inventory.roblox.com/v1/users/{uid}/assets/collectibles",
            params={"limit": 100, "sortOrder": "Asc", "cursor": cursor},
            timeout=30,
        )
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        break
    if r.status_code != 200:
        print("Inventory request failed:", r.status_code, r.text[:200])
        if r.status_code in (400, 403):
            print("Your inventory may be private. Roblox Settings > Privacy > Inventory.")
        sys.exit(0)  # keep the old file, don't fail the job
    data = r.json()
    for it in data.get("data", []):
        a = it["assetId"]
        counts[a] = counts.get(a, 0) + 1
        names[a] = it.get("name", "")
        rap[a] = it.get("recentAveragePrice") or 0
    cursor = data.get("nextPageCursor")
    if not cursor:
        break
out = [[a, names[a], counts[a], rap.get(a, 0)] for a in counts]
json.dump(out, open("docs/inventory.json", "w"), separators=(",", ":"))
print(len(out), "different items,", sum(counts.values()), "total")
