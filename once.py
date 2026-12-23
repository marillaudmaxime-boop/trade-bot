#!/usr/bin/env python3
"""Single pass for scheduled runners (GitHub Actions): post one ad, check inbound trades once."""
import json
import os
import time

import requests

import bot


def in_window():
    """ACTIVE_HOURS like "16-7" (Paris time, start-end, may wrap past midnight). Empty = always on."""
    spec = os.environ.get("ACTIVE_HOURS", "").strip()
    if not spec:
        return True
    from datetime import datetime
    from zoneinfo import ZoneInfo
    start, end = (int(x) for x in spec.split("-"))
    h = datetime.now(ZoneInfo("Europe/Paris")).hour
    return start <= h < end if start < end else (h >= start or h < end)


def main():
    import adgen
    n = int(os.environ.get("ADS_PER_RUN", "1"))
    if not in_window():
        bot.log.info("Outside the active hours, no ad this time.")
        return
    for i in range(n):
        if not in_window():
            bot.log.info("Active hours are over.")
            return
        problem = ""
        try:
            if not bot.post_ad(adgen.random_ad(bot.USER_ID, bot.ROBLOSECURITY)):
                problem = bot.LAST_AD_ERROR or "Rolimons refused the ad"
        except Exception as e:
            bot.log.warning("Ad error: %s", e)
            problem = str(e)
        # Discord alert at most about once every 3 hours while the problem lasts (stateless: one 15-min slot in 12)
        if problem and int(time.time() // 900) % 12 == 0:
            who = os.environ.get("ACCOUNT_LABEL", "main account")
            bot.notify("Trade ads are failing", f"{who}: {problem}")
        if n > 1:
            time.sleep(15 * 60 + 15)  # Rolimons allows one ad per 15 minutes

    seen = set(json.loads(bot.SEEN_FILE.read_text())) if bot.SEEN_FILE.exists() else None
    if not bot.ROBLOSECURITY:  # accounts without a Roblox cookie only post ads
        return
    r = bot.rbx_get("https://trades.roblox.com/v1/trades/Inbound", limit=25, sortOrder="Desc")
    c = bot.ROBLOSECURITY
    bot.log.info("Cookie shape: length=%d, starts_with_warning=%s, ends_ok=%s", len(c), c.startswith("_|WARNING"), c.endswith("|_") is False)
    bot.log.info("Roblox inbound trades: HTTP %s", r.status_code)
    if r.status_code == 401:
        bot.log.warning("Roblox rejected the cookie (401): %s", r.text[:150])
        return
    if r.status_code != 200:
        bot.log.warning("Trades poll HTTP %s: %s", r.status_code, r.text[:150])
        return
    trades = r.json().get("data", [])
    ids = {t["id"] for t in trades}
    if seen is not None:
        for t in trades:
            if t["id"] not in seen:
                name = t.get("user", {}).get("name", "someone")
                bot.notify(
                    f"New inbound trade from {name}",
                    f"{bot.describe_trade(t['id'])}\nhttps://www.roblox.com/trades",
                )
        seen |= ids
    else:
        seen = ids
    bot.SEEN_FILE.write_text(json.dumps(sorted(seen)))


if __name__ == "__main__":
    main()
