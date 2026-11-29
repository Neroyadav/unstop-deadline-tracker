import json
import os
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
DAYS_AHEAD = 3

def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload)
    with urllib.request.urlopen(req) as resp:
        return resp.status == 200

def main():
    # If running on GitHub Actions, recreate auth.json from the secret
    if not os.path.exists("auth.json") and os.environ.get("UNSTOP_AUTH_JSON"):
        with open("auth.json", "w", encoding="utf-8") as f:
            f.write(os.environ["UNSTOP_AUTH_JSON"])

    captured = None
    results = []

    with sync_playwright() as p:
        # Step 1: Grab live registered competitions
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state="auth.json")
        page = context.new_page()

        def grab_live_apps(response):
            nonlocal captured
            if "api/user/registered-opportunities" in response.url and response.status == 200:
                captured = response.json()

        page.on("response", grab_live_apps)
        page.goto("https://unstop.com/user/registrations/all/live", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(6000)
        browser.close()

        if not captured:
            send_telegram("⚠️ <b>Unstop Tracker:</b> Could not fetch live apps. Your <code>auth.json</code> session may have expired—run <code>refresh_auth.py</code> locally and update your GitHub Secret.")
            return

        apps = captured.get("data", {}).get("data", [])

        # Step 2: Fetch round deadlines for each live competition
        api_context = p.request.new_context(
            storage_state="auth.json",
            extra_http_headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            },
        )

        for app in apps:
            comp_id = app.get("id")
            title = app.get("title")
            url = f"https://unstop.com/{app.get('public_url')}"

            res = api_context.get(f"https://unstop.com/api/public/competition/{comp_id}")
            if res.status == 200:
                rounds = res.json().get("data", {}).get("competition", {}).get("rounds", [])
                round_list = []
                for r in rounds:
                    raw_details = r.get("details")
                    if isinstance(raw_details, dict):
                        d = raw_details
                    elif isinstance(raw_details, list) and len(raw_details) > 0 and isinstance(raw_details[0], dict):
                        d = raw_details[0]
                    else:
                        d = {}

                    round_list.append({
                        "round_title": d.get("title") or d.get("name") or r.get("subtype"),
                        "end": d.get("end_date") or d.get("end_time") or r.get("end_date"),
                    })
                results.append({"title": title, "url": url, "rounds": round_list})

    # Step 3: Filter rounds due in the next DAYS_AHEAD days
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    cutoff = now + timedelta(days=DAYS_AHEAD)
    upcoming = []

    for comp in results:
        for r in comp.get("rounds", []):
            end_str = r.get("end")
            if not end_str:
                continue
            end_dt = datetime.fromisoformat(end_str)
            if now <= end_dt <= cutoff:
                hours_left = int((end_dt - now).total_seconds() // 3600)
                upcoming.append({
                    "comp": comp["title"],
                    "round": r["round_title"],
                    "end_dt": end_dt,
                    "hours_left": hours_left,
                    "url": comp["url"],
                })

    upcoming.sort(key=lambda x: x["end_dt"])

    # Step 4: Send Telegram alert
    if not upcoming:
        message = "✅ <b>Unstop Tracker:</b> No rounds due in the next 3 days."
    else:
        lines = [f"🚨 <b>Upcoming Unstop Deadlines (Next {DAYS_AHEAD} Days)</b>\n"]
        for item in upcoming:
            due_formatted = item["end_dt"].strftime("%d %b, %I:%M %p IST")
            urgency = "🔥" if item["hours_left"] <= 24 else "⏳"
            lines.append(
                f"{urgency} <b>{item['comp']}</b>\n"
                f"   • Round: {item['round']}\n"
                f"   • Due: {due_formatted} ({item['hours_left']}h left)\n"
                f"   • <a href=\"{item['url']}\">Open on Unstop</a>\n"
            )
        message = "\n".join(lines)

    send_telegram(message)
    print("✅ Done! Alert sent to Telegram.")

if __name__ == "__main__":
    main()