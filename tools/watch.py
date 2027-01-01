"""Offline alert for the mushroom chamber.

Runs on GitHub every ~15 min. Signs in to Firebase as a read-only
"watcher" user, reads when the board last wrote /chamber/live, and sends
one Telegram message when the board goes quiet for 20 min and one when it
is back. Prints no secrets or chat IDs: the repository is public, so its
run logs are public too.

Secrets it expects (GitHub > Settings > Secrets and variables > Actions):
  FB_API_KEY       Firebase web API key (same one the website uses)
  WATCH_EMAIL      the watcher user's email
  WATCH_PASS       the watcher user's password
  TG_BOT_TOKEN     the same bot the board uses
  TG_CHAT_IDS      comma-separated chat IDs to alert (owner first)
"""
import json, os, sys, time, urllib.request, urllib.parse

DB = "https://kukku-chamber-default-rtdb.asia-southeast1.firebasedatabase.app"
QUIET_MIN = 20

def req(url, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.loads(f.read() or b"null")

def tg(text):
    tok = os.environ["TG_BOT_TOKEN"]
    for cid in [c.strip() for c in os.environ["TG_CHAT_IDS"].split(",") if c.strip()]:
        try:
            req(f"https://api.telegram.org/bot{tok}/sendMessage", {"chat_id": cid, "text": text})
        except Exception as e:
            print("Telegram send failed:", type(e).__name__)   # no URL: it holds the token

def ist(ms):
    return time.strftime("%-I:%M %p", time.gmtime(ms / 1000 + 5.5 * 3600))

def main():
    sign = req("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key="
               + os.environ["FB_API_KEY"],
               {"email": os.environ["WATCH_EMAIL"], "password": os.environ["WATCH_PASS"],
                "returnSecureToken": True})
    auth = "?auth=" + urllib.parse.quote(sign["idToken"])
    ts = req(f"{DB}/chamber/live/ts.json{auth}")
    state = req(f"{DB}/watch.json{auth}") or {}
    now = time.time() * 1000
    quiet = ts is None or now - ts > QUIET_MIN * 60000
    was_down = bool(state.get("down"))
    if quiet and not was_down:
        tg(f"Mushroom chamber board is OFFLINE: no reading since {ist(ts) if ts else 'unknown'}. "
           "If it doesn't come back in 20 min, switch its power off for 10 s and on again.")
        req(f"{DB}/watch.json{auth}", {"down": True, "since": ts or 0}, "PUT")
    elif not quiet and was_down:
        mins = int((ts - state.get("since", ts)) / 60000)
        tg(f"Mushroom chamber board is back online (was quiet about {mins} min).")
        req(f"{DB}/watch.json{auth}", {"down": False, "since": 0}, "PUT")
    if os.environ.get("TEST") == "1":
        req(f"{DB}/watch/tested.json{auth}", {".sv": "timestamp"}, "PUT")
        tg("Test: the offline alert is set up. The board last reported at "
           + (ist(ts) if ts else "unknown") + (" and is quiet now." if quiet else " and is online."))
    print("board", "quiet" if quiet else "ok")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("check failed:", type(e).__name__); sys.exit(1)
