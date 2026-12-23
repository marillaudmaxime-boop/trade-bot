#!/usr/bin/env python3
"""Rolimons trade-ad auto-poster + Roblox inbound-trade notifier.

Run it on something that stays on (VPS, Raspberry Pi, always-on PC):
    pip install requests
    python3 bot.py
Config comes from a .env file next to this script (see .env.example) and ads.json.
"""
import itertools
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
SEEN_FILE = HERE / "seen_trades.json"
ADS_FILE = HERE / "ads.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(HERE / "bot.log")],
)
log = logging.getLogger("bot")


def load_env():
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
USER_ID = int(os.environ["ROBLOX_USER_ID"])
ROBLOSECURITY = "".join(os.environ.get("ROBLOSECURITY", "").split())  # strip stray spaces/newlines from pasted secret
ROLI_VERIFICATION = "".join(os.environ["ROLI_VERIFICATION"].split())  # value of the _RoliVerification cookie
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")  # optional phone push via https://ntfy.sh
AD_INTERVAL = max(16 * 60, int(os.environ.get("AD_INTERVAL_SECONDS", 16 * 60)))  # Rolimons: 1 ad / 15 min
TRADE_POLL = max(30, int(os.environ.get("TRADE_POLL_SECONDS", 60)))

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (personal trade bot)"


def notify(title: str, body: str):
    if DISCORD_WEBHOOK:
        try:
            requests.post(DISCORD_WEBHOOK, json={"content": f"**{title}**\n{body}"}, timeout=15)
        except requests.RequestException as e:
            log.warning("Discord notify failed: %s", e)
    if NTFY_TOPIC:
        try:
            requests.post(
                f"https://ntfy.sh/{NTFY_TOPIC}",
                data=body.encode(),
                headers={"Title": title, "Priority": "high"},
                timeout=15,
            )
        except requests.RequestException as e:
            log.warning("ntfy notify failed: %s", e)


# ---------------------------------------------------------------- Rolimons ads
LAST_AD_ERROR = ""


def post_ad(ad: dict) -> bool:
    payload = {
        "player_id": USER_ID,
        "offer_item_ids": ad.get("offer_item_ids", []),
        "request_item_ids": ad.get("request_item_ids", []),
        "request_tags": ad.get("request_tags", []),
    }
    r = requests.post(
        "https://api.rolimons.com/tradeads/v1/createad",
        json=payload,
        headers={"Cookie": f"_RoliVerification={ROLI_VERIFICATION}"},
        timeout=20,
    )
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code in (200, 201) and data.get("success", True):
        log.info("Trade ad posted: %s", payload)
        return True
    log.warning("Ad failed (%s): %s", r.status_code, r.text[:200])
    global LAST_AD_ERROR
    LAST_AD_ERROR = f"HTTP {r.status_code}: {r.text[:150]}"
    return False


def ad_loop():
    import adgen
    while True:
        try:
            ok = post_ad(adgen.random_ad(USER_ID, ROBLOSECURITY))
        except Exception as e:
            log.warning("Ad error: %s", e)
            ok = False
        time.sleep(AD_INTERVAL if ok else 5 * 60)


# ---------------------------------------------------------------- Roblox trades
def rbx_get(url: str, **params):
    return session.get(url, params=params, cookies={".ROBLOSECURITY": ROBLOSECURITY}, timeout=20)


def describe_trade(trade_id: int) -> str:
    try:
        r = rbx_get(f"https://trades.roblox.com/v1/trades/{trade_id}")
        if r.status_code != 200:
            return ""
        offers = r.json().get("offers", [])
        lines = []
        for o in offers:
            names = ", ".join(i.get("name", "?") for i in o.get("userAssets", [])) or "nothing"
            robux = o.get("robux", 0)
            who = o.get("user", {}).get("name", "?")
            lines.append(f"{who} offers: {names}" + (f" + {robux} R$" if robux else ""))
        return "\n".join(lines)
    except Exception:
        return ""


def trade_loop():
    seen = set(json.loads(SEEN_FILE.read_text())) if SEEN_FILE.exists() else None
    while True:
        try:
            r = rbx_get("https://trades.roblox.com/v1/trades/Inbound", limit=25, sortOrder="Desc")
            if r.status_code == 401:
                notify("Roblox bot", "Your .ROBLOSECURITY cookie expired — update .env and restart.")
                log.error("Cookie expired")
                return
            if r.status_code == 200:
                trades = r.json().get("data", [])
                ids = {t["id"] for t in trades}
                if seen is None:  # first run: don't spam existing trades
                    seen = ids
                else:
                    for t in trades:
                        if t["id"] not in seen:
                            name = t.get("user", {}).get("name", "someone")
                            detail = describe_trade(t["id"])
                            notify(
                                f"New inbound trade from {name}",
                                f"{detail}\nhttps://www.roblox.com/trades",
                            )
                            log.info("Inbound trade %s from %s", t["id"], name)
                    seen |= ids
                SEEN_FILE.write_text(json.dumps(sorted(seen)))
            else:
                log.warning("Trades poll HTTP %s", r.status_code)
        except requests.RequestException as e:
            log.warning("Trades poll error: %s", e)
        time.sleep(TRADE_POLL)


if __name__ == "__main__":
    threading.Thread(target=ad_loop, daemon=True).start()
    notify("Trade bot", "Started: posting ads and watching inbound trades.")
    trade_loop()
