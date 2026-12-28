#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بوت الآيات: ياخد الآيات من رسايل البوت نفسه وينشرها في القناة في المواعيد."""
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
TARGET = os.environ["TARGET_CHANNEL"].strip()
SOURCE = os.environ.get("SOURCE_CHANNEL", "").strip()

# الحساب الوحيد المسموح له يضيف آيات (اسم المستخدم على تليجرام، بدون @)
OWNER_USERNAME = "Ahmed_M_Elshaer"

with open("config.json", encoding="utf-8") as f:
    CFG = json.load(f)

TZ = ZoneInfo(CFG.get("timezone", "Africa/Cairo"))
SLOTS = [tuple(s) for s in CFG["times"]]
WINDOW = int(CFG.get("window_minutes", 6))
WRAP = bool(CFG.get("wrap", True))


def api(method, **params):
    url = "https://api.telegram.org/bot%s/%s" % (BOT_TOKEN, method)
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def read_verses():
    try:
        with open("ayat.txt", encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]
    except FileNotFoundError:
        return []


def write_verses(v):
    with open("ayat.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(v) + ("\n" if v else ""))


def same_chat(chat, ref):
    if not ref:
        return False
    return str(chat.get("id")) == ref or ("@" + str(chat.get("username") or "")) == ref


state = load("state.json", {"offset": 0, "index": 0, "last_slot": ""})
verses = read_verses()

# 1) تجميع الآيات من رسايل البوت (أو من قناة مصدر لو اتحددت)
try:
    res = api("getUpdates", offset=state.get("offset", 0), timeout=0,
              allowed_updates='["channel_post","message"]')
except Exception as e:
    print("getUpdates failed:", e)
    res = {}

added = 0
for u in res.get("result", []):
    state["offset"] = u["update_id"] + 1
    post = u.get("channel_post") or u.get("message")
    if not post:
        continue
    chat = post.get("chat", {})
    if same_chat(chat, TARGET):
        continue
    if SOURCE and not same_chat(chat, SOURCE):
        continue
    if OWNER_USERNAME and not (SOURCE and same_chat(chat, SOURCE)):
        sender = post.get("from") or {}
        if (sender.get("username") or "").lower() != OWNER_USERNAME.lower():
            print("ignored sender:", sender.get("username"), sender.get("id"))
            continue
    text = (post.get("text") or post.get("caption") or "").strip()
    if not text or text.startswith("/"):
        continue
    if text not in verses:
        verses.append(text)
        added += 1

if added:
    write_verses(verses)
    print("added", added, "verses; total", len(verses))

# 2) النشر في الميعاد
force = "--test" in sys.argv
now = datetime.now(TZ)
due = None
for h, m in SLOTS:
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    delta = (now - t).total_seconds() / 60.0
    if 0 <= delta < WINDOW:
        due = "%s %02d:%02d" % (now.date(), h, m)
        break

if force:
    due = "test %s" % now.isoformat()

if due and due != state.get("last_slot"):
    if not verses:
        print("no verses yet")
    else:
        idx = int(state.get("index", 0)) % len(verses)
        text = verses[idx]
        body = text if (not WRAP or "﴿" in text) else "﴿ %s ﴾" % text
        try:
            api("sendMessage", chat_id=TARGET, text=body,
                link_preview_options='{"is_disabled":true}')
            state["index"] = (idx + 1) % len(verses)
            state["last_slot"] = due
            print("posted verse", idx + 1, "of", len(verses))
        except Exception as e:
            print("send failed:", e)

with open("state.json", "w", encoding="utf-8") as f:
    json.dump(state, f, ensure_ascii=False, indent=2)
print("done")
