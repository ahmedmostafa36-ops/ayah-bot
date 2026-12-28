#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
TARGET = os.environ["TARGET_CHANNEL"].strip()
OWNER = "Ahmed_M_Elshaer"

CFG = json.load(open("config.json", encoding="utf-8"))
TZ = ZoneInfo(CFG.get("timezone", "Africa/Cairo"))
SLOTS = [tuple(s) for s in CFG["times"]]
WINDOW = int(CFG.get("window_minutes", 6))
WRAP = bool(CFG.get("wrap", True))


def api(method, **p):
    url = "https://api.telegram.org/bot%s/%s" % (BOT_TOKEN, method)
    req = urllib.request.Request(url, urllib.parse.urlencode(p).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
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
    return bool(ref) and (str(chat.get("id")) == ref or "@" + str(chat.get("username") or "") == ref)


def reply(cid, text):
    try:
        api("sendMessage", chat_id=cid, text=text, link_preview_options='{"is_disabled":true}')
    except Exception as e:
        print("reply failed:", e)


def handle_command(text, cid, verses):
    parts = text.split()
    cmd = parts[0].lower().split("@")[0]
    if cmd == "/list":
        if not verses:
            return reply(cid, "مفيش آيات متخزنة لسه.")
        out = "\n".join(["الآيات (%d):" % len(verses)] + ["%d. %s" % (i, v) for i, v in enumerate(verses, 1)])
        reply(cid, out[:3500])
    elif cmd == "/count":
        reply(cid, "عدد الآيات: %d" % len(verses))
    elif cmd == "/del":
        if len(parts) < 2 or not parts[1].isdigit():
            return reply(cid, "اكتب كده: /del 3")
        n = int(parts[1])
        if 1 <= n <= len(verses):
            removed = verses.pop(n - 1)
            write_verses(verses)
            reply(cid, "مسحت رقم %d: %s" % (n, removed))
        else:
            reply(cid, "مفيش رقم %d. عندك %d." % (n, len(verses)))
    else:
        reply(cid, "/list\n/count\n/del 3")


state = load("state.json", {"offset": 0, "index": 0, "last_slot": ""})
verses = read_verses()

try:
    res = api("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates='["channel_post","message"]')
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
    s = post.get("from") or {}
    if OWNER and (s.get("username") or "").lower() != OWNER.lower():
        print("ignored sender:", s.get("username"))
        continue
    text = (post.get("text") or post.get("caption") or "").strip()
    if not text:
        continue
    if text.startswith("/"):
        handle_command(text, chat.get("id"), verses)
        continue
    if text not in verses:
        verses.append(text)
        added += 1

if added:
    write_verses(verses)
    print("added", added, "total", len(verses))

now = datetime.now(TZ)
due = None
for h, m in SLOTS:
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if 0 <= (now - t).total_seconds() / 60.0 < WINDOW:
        due = "%s %02d:%02d" % (now.date(), h, m)
        break

if "--test" in sys.argv:
    due = "test %s" % now.isoformat()

if due and due != state.get("last_slot"):
    if not verses:
        print("no verses yet")
    else:
        idx = int(state.get("index", 0)) % len(verses)
        text = verses[idx]
        body = text if (not WRAP or "﴿" in text) else "﴿ %s ﴾" % text
        try:
            api("sendMessage", chat_id=TARGET, text=body, link_preview_options='{"is_disabled":true}')
            state["index"] = (idx + 1) % len(verses)
            state["last_slot"] = due
            print("posted verse", idx + 1, "of", len(verses))
        except Exception as e:
            print("send failed:", e)

json.dump(state, open("state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("done")
