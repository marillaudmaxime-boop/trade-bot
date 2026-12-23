#!/usr/bin/env python3
"""Pings you on Discord when you receive a Roblox trade. Meant to run from home (a phone with Termux, a PC, a Pi).
Settings come from a file next to this script called trade.env:
    ROBLOSECURITY=...        (your .ROBLOSECURITY cookie, kept only in that file)
    DISCORD_WEBHOOK_URL=...  (where the alerts go)
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
SEEN = HERE / "seen_trades.json"
POLL = 60  # seconds between checks


def load_env():
    f = HERE / "trade.env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
COOKIE = "".join(os.environ.get("ROBLOSECURITY", "").split())
WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
if not COOKIE or not WEBHOOK:
    sys.exit("Missing ROBLOSECURITY or DISCORD_WEBHOOK_URL in trade.env")

S = requests.Session()
S.headers.update({"Cookie": f".ROBLOSECURITY={COOKIE}", "User-Agent": "Mozilla/5.0"})


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def discord(text):
    try:
        requests.post(WEBHOOK, json={"content": text[:1900]}, timeout=15)
    except requests.RequestException as e:
        log("Discord failed:", e)


def side(o):
    items = [f"{a.get('name', '?')} (RAP {a.get('recentAveragePrice') or 0:,})" for a in o.get("userAssets", [])]
    if o.get("robux"):
        items.append(f"{o['robux']:,} Robux")
    return ", ".join(items) or "nothing"


def describe(tid):
    try:
        r = S.get(f"https://trades.roblox.com/v1/trades/{tid}", timeout=20)
        if r.status_code != 200:
            return ""
        offers = r.json().get("offers", [])
        if len(offers) == 2:  # [0] is what you give, [1] is what you get
            return f"\nYou give: {side(offers[0])}\nYou get: {side(offers[1])}"
    except Exception:
        pass
    return ""


def main():
    seen = set(json.loads(SEEN.read_text())) if SEEN.exists() else None
    warned = False
    log("Watching your inbound trades. Leave this running.")
    while True:
        try:
            r = S.get("https://trades.roblox.com/v1/trades/Inbound", params={"limit": 25, "sortOrder": "Desc"}, timeout=20)
            if r.status_code == 401:
                if not warned:
                    discord("Your .ROBLOSECURITY cookie was rejected. Put a fresh one in trade.env and restart the script.")
                    warned = True
                log("401: cookie rejected")
            elif r.status_code == 200:
                warned = False
                trades = r.json().get("data", [])
                ids = {t["id"] for t in trades}
                if seen is not None:
                    for t in trades:
                        if t["id"] not in seen:
                            who = t.get("user", {}).get("name", "someone")
                            discord(f"New Roblox trade from {who}{describe(t['id'])}\nhttps://www.roblox.com/trades")
                            log("New trade from", who)
                    seen |= ids
                else:
                    seen = ids  # first run: remember what is already there, no alerts
                    discord("Trade watcher is running. You will be pinged here when a trade arrives.")
                SEEN.write_text(json.dumps(sorted(seen)))
            else:
                log("HTTP", r.status_code)
        except requests.RequestException as e:
            log("Network problem:", e)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
