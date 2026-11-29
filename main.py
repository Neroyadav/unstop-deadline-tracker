import json
import os
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["9103421091:AAElKTGvQMjfG8aJadHeuWX9EAlq6t2caBk"]
CHAT_ID = os.environ["1435523860"]
DAYS_AHEAD = 3
NEW_COMP_HOURS = 48  # Alert for management comps posted in the last 48 hours

MGMT_KEYWORDS = [
    "case", "strategy", "marketing", "finance", "consulting",
    "management", "business", "b-plan", "analytics", "mba",
    "product", "operations", "supply chain", "brand", "pitch"
]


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
    if not os.path.exists("auth.json") and os.environ.get("UNSTOP_AUTH_JSON"):
        with open("auth.json", "w", encoding="utf-8") as f:
            f.write(os.environ["UNSTOP_AUTH_JSON"])

    captured = None
    results = []
    registered_ids = set()

    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)

    with sync_playwright() as p:
        # --- PART 1: VERIFY SESSION & GRAB ALL REGISTERED COMPETITIONS ---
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
            send_telegram(
                "⚠️ <b>Unstop Tracker:</b> Could not fetch live apps. Your <code>auth.json</code> "
                "session may have expired—run <code>refresh_auth.py</code> locally and update your GitHub Secret."
            )
            return

        api_context = p.request.new_context(
            storage_state="auth.json",
            extra_http_headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            },
        )

        # Loop through all pages so nothing past Page 1 is ever missed
        def fetch_all_pages(status_filter):
            items = []
            page_num = 1
            while True:
                res = api_context.get(
                    f"https://unstop.com/api/user/registered-opportunities?page={page_num}&per_page=20&filterName=type,status&filterValue=all,{status_filter}"
                )
                if res.status != 200:
                    break
                payload = res.json().get("data", {})
                batch = payload.get("data", [])
                if not batch:
                    break
                items.extend(batch)
                if not payload.get("next_page_url") or page_num >= 20:
                    break
                page_num += 1
            return items

        apps = fetch_all_pages("live") or captured.get("data", {}).get("data", [])

        # Collect IDs of every competition you've ever joined (live + past/draft)
        for item in fetch_all_pages("all"):
            if item.get("id"):
                registered_ids.add(item["id"])

        for app in apps:
            comp_id = app.get("id")
            if comp_id:
                registered_ids.add(comp_id)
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

        # --- PART 2: NEWLY POSTED MANAGEMENT CASE COMPETITIONS ---
        new_comps = []
        discover_url = "https://unstop.com/api/public/opportunity/search-result?opportunity=competitions&per_page=25&oppstatus=open&domain=2"
        disc_res = api_context.get(discover_url)

        if disc_res.status == 200:
            items = disc_res.json().get("data", {}).get("data", [])
            recent_cutoff = now - timedelta(hours=NEW_COMP_HOURS)

            for item in items:
                cid = item.get("id")
                # Skip anything you've already joined
                if cid in registered_ids or item.get("is_registered"):
                    continue

                title = item.get("title", "")
                org = (item.get("organisation") or {}).get("name", "Unknown Org")
                public_url = f"https://unstop.com/{item.get('public_url', '')}"
                created_str = item.get("created_at") or item.get("start_date")
                reg_end_str = item.get("end_date")

                is_recent = False
                if created_str:
                    try:
                        created_dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
                        if created_dt.tzinfo is None:
                            created_dt = created_dt.replace(tzinfo=ist)
                        if created_dt >= recent_cutoff:
                            is_recent = True
                    except ValueError:
                        pass

                title_lower = title.lower()
                is_mgmt = any(kw in title_lower for kw in MGMT_KEYWORDS)

                if is_recent and is_mgmt:
                    reg_due = "Check link"
                    if reg_end_str:
                        try:
                            reg_dt = datetime.fromisoformat(reg_end_str.replace("Z", "+00:00"))
                            reg_due = reg_dt.astimezone(ist).strftime("%d %b")
                        except ValueError:
                            pass

                    new_comps.append({
                        "title": title,
                        "org": org,
                        "reg_due": reg_due,
                        "url": public_url,
                    })

    # --- SEND ALERT 1: UPCOMING DEADLINES ---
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

    if not upcoming:
        deadline_msg = "✅ <b>Unstop Tracker:</b> No rounds due in the next 3 days."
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
        deadline_msg = "\n".join(lines)

    send_telegram(deadline_msg)

    # --- SEND ALERT 2: NEW MANAGEMENT CASE COMPETITIONS ---
    if new_comps:
        disc_lines = ["🆕 <b>New Management & Case Competitions on Unstop</b>\n"]
        for c in new_comps[:8]:
            disc_lines.append(
                f"📌 <b>{c['title']}</b>\n"
                f"   • Org: {c['org']}\n"
                f"   • Reg. Closes: {c['reg_due']}\n"
                f"   • <a href=\"{c['url']}\">View & Register</a>\n"
            )
        send_telegram("\n".join(disc_lines))

    print(f"✅ Done! Checked {len(apps)} live apps, excluded {len(registered_ids)} joined IDs, sent {len(new_comps)} new comps.")


if __name__ == "__main__":
    main()
