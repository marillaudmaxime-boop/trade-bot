#!/usr/bin/env python3
"""Records how busy Rolimons trade ads are right now: [unix time, ads returned, seconds they span].
Rate = ads / span, so it stays correct even when the list only holds the latest ads."""
import json
import sys
import time
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent / "docs" / "activity.json"
URLS = ["https://api.rolimons.com/tradeads/v1/getrecentads", "https://www.rolimons.com/tradeadsapi/getrecentads"]


def fetch():
    for u in URLS:
        try:
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0 (personal activity sampler)"}, timeout=30)
            if r.status_code == 200:
                ads = r.json().get("trade_ads") or []
                if ads:
                    return ads
            print(u, "->", r.status_code)
        except Exception as e:
            print(u, "failed:", e)
    return []


def main():
    ads = fetch()
    stamps = [a[1] for a in ads if isinstance(a, (list, tuple)) and len(a) > 1 and isinstance(a[1], (int, float))]
    if len(stamps) < 10:
        print("Not enough ads returned, nothing recorded.")
        return 0
    span = max(stamps) - min(stamps)
    if span <= 0:
        print("Zero time span, nothing recorded.")
        return 0
    data = json.loads(OUT.read_text()) if OUT.exists() else []
    now = int(time.time())
    data.append([now, len(stamps), int(span)])
    data = [s for s in data if s[0] > now - 45 * 86400]
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"Recorded {len(stamps)} ads over {int(span)} s ({len(stamps) / span * 3600:.0f} ads/hour)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
