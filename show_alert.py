#!/usr/bin/env python3
"""Avengers: Doomsday show alert (Star Cineplex / kichole API).

Sends a Telegram message when a NEW show appears on or after FROM_DATE
(and is not cancelled). Uses the Telegram settings from config.json.

    python show_alert.py            # run forever
    python show_alert.py --test     # send a Telegram test message
    python show_alert.py --once     # check once and exit
    python show_alert.py --list     # print what the API returns now (no Telegram)
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

# ---- settings you may change -------------------------------------------------
API_URL = os.environ.get(
    "SHOWS_API_URL",
    "https://api.kichole.com/inventory/api/shows?movieId=644a3bb9-0dca-4b45-87b4-f86c90936dc5",
)
FROM_DATE = "2026-12-21"            # alert only for shows on/after this date (YYYY-MM-DD)
IGNORE_STATUSES = {"cancelled", "draft", "rejected"}   # shows with these statuses are ignored
INTERVAL_SECONDS = 90
MOVIE_NAME = "Avengers: Doomsday"
# ------------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "show_state.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def telegram_send(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=20) as r:
        return r.status == 200


def fetch_shows():
    req = urllib.request.Request(API_URL, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode("utf-8"))
    if isinstance(data, dict):  # in case the API wraps the list
        for k in ("data", "items", "shows", "results"):
            if isinstance(data.get(k), list):
                return data[k]
    return data


def qualifying(shows):
    out = []
    for s in shows:
        if str(s.get("date", "")) < FROM_DATE:
            continue
        if str(s.get("status", "")).lower() in IGNORE_STATUSES:
            continue
        out.append(s)
    return sorted(out, key=lambda s: (s.get("date", ""), s.get("time", "")))


def line(s):
    seats = s.get("availableSeats")
    seats_txt = f"{seats} seats" if seats is not None else "seats ?"
    return f"{s.get('date')} {s.get('time')}  {s.get('format', '')}  {seats_txt}  [{s.get('status')}]"


def run_once(notify, state):
    try:
        shows = fetch_shows()
    except Exception as e:
        print(f"[{time.strftime('%H:%M:%S')}] fetch failed: {e}")
        return
    seen = set(state.get("seen", []))
    cands = qualifying(shows)
    new = [s for s in cands if s.get("id") not in seen]
    print(f"[{time.strftime('%H:%M:%S')}] total shows: {len(shows)} | on/after {FROM_DATE}: {len(cands)} | new: {len(new)}")
    if new:
        lines = [line(s) for s in new[:15]]
        more = f"\n...and {len(new) - 15} more" if len(new) > 15 else ""
        notify(f"{MOVIE_NAME}: new shows open!\n" + "\n".join(lines) + more + "\nhttps://starcineplex.com/movies/avengers-doomsday")
        state["seen"] = sorted(seen | {s.get("id") for s in new})


def main():
    cfg = load_json(CONFIG_PATH, None) or {}
    tg = cfg.get("telegram", {})
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or tg.get("bot_token")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or tg.get("chat_id")
    if not token or not chat_id:
        sys.exit("No Telegram settings: add config.json, or set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")

    def notify(msg):
        print("NOTIFY:", msg.replace("\n", " | "))
        if "--dry" not in sys.argv:
            telegram_send(token, chat_id, msg)

    if "--test" in sys.argv:
        notify("Show alert bot is working.")
        return

    if "--list" in sys.argv:
        shows = fetch_shows()
        print("total:", len(shows))
        from collections import Counter
        print("by status:", dict(Counter(str(s.get("status")) for s in shows)))
        dates = sorted({s.get("date") for s in shows})
        print("dates:", dates[0], "->", dates[-1])
        for s in qualifying(shows)[:30]:
            print(" ", line(s))
        return

    state = load_json(STATE_PATH, {})
    while True:
        run_once(notify, state)
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f)
        if "--once" in sys.argv:
            break
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
