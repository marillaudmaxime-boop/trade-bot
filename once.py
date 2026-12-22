#!/usr/bin/env python3
"""Single pass for scheduled runners (GitHub Actions): post one ad, check inbound trades once."""
import json
import time

import requests

import bot


def main():
    import adgen
    try:
        bot.post_ad(adgen.random_ad(bot.USER_ID, bot.ROBLOSECURITY))
    except Exception as e:
        bot.log.warning("Ad error: %s", e)

    seen = set(json.loads(bot.SEEN_FILE.read_text())) if bot.SEEN_FILE.exists() else None
    r = bot.rbx_get("https://trades.roblox.com/v1/trades/Inbound", limit=25, sortOrder="Desc")
    c = bot.ROBLOSECURITY
    bot.log.info("Cookie shape: length=%d, starts_with_warning=%s, ends_ok=%s", len(c), c.startswith("_|WARNING"), c.endswith("|_") is False)
    bot.log.info("Roblox inbound trades: HTTP %s", r.status_code)
    if r.status_code == 401:
        bot.log.warning("Roblox rejected the cookie (401): %s", r.text[:150])
        if int(time.time() // 3600) % 6 == 0:  # at most about once every 6 hours, not on every run
            bot.notify("Roblox bot", "Your .ROBLOSECURITY cookie expired. Update the GitHub secret.")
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
