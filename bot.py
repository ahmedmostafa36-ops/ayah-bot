#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, re, sys, urllib.request, urllib.parse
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

DIAC = re.compile("[\u0610-\u061a\u0640\u064b-\u065f\u0670\u06d6-\u06ed\u08f0-\u08ff\ufe70-\ufeff]")
NORM = str.maketrans({"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627",
                      "\u0671": "\u0627", "\u0649": "\u064a"})


def clean_ar(s):
    return DIAC.sub("", s).translate(NORM)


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


def read_posts():
    try:
        raw = open("posts.txt", encoding="utf-8").read()
    except FileNotFoundError:
        return []
    out = []
    for b in raw.split("\n---\n"):
        b = b.strip()
        if b:
            out.append(b)
    return out


def write_posts(items):
    with open("posts.txt", "w", encoding="utf-8") as f:
        f.write("\n---\n".join(items) + "\n")


def same_chat(chat, ref):
    return bool(ref) and (str(chat.get("id")) == ref or "@" + str(chat.get("username") or "") == ref)


def reply(cid, text):
    try:
        api("sendMessage", chat_id=cid, text=text, link_preview_options='{"is_disabled":true}')
    except Exception as e:
        print("reply failed:", e)


QURAN = load("quran.json", [])


def akey(s):
    """يحوّل النص لمفتاح مقارنة: حروف عربية بس، من غير تشكيل ولا مسافات."""
    return re.sub("[^\u0621-\u064a]", "", clean_ar(s))


QLIST = [(q[0].replace("\u0640", ""), q[1], akey(q[2])) for q in QURAN]
QIDX = {}
for _n, _a, _k in QLIST:
    QIDX.setdefault(_k, (_n, _a))


def lookup_surah(text):
    text = text.replace("\ufd3f", "").replace("\ufd3e", "").strip()
    if not text or not QURAN:
        return ""
    qn = akey(text)
    if not qn:
        return ""
    if qn in QIDX:
        name, ayah = QIDX[qn]
        return "%s|%s" % (name, ayah)
    for frac in (1.0, 0.75, 0.55, 0.4):
        q = qn[:max(8, int(len(qn) * frac))]
        best = None
        for name, ayah, t in QLIST:
            if q in t:
                if best is None or len(t) < best[2]:
                    best = (name, ayah, len(t))
        if best:
            return "%s|%s" % (best[0], best[1])
    return ""


def label_verses(block):
    out = []
    for line in block.split("\n"):
        out.append(line)
        s = line.strip()
        if s.startswith("\ufd3f"):
            tag = lookup_surah(s)
            if tag:
                name, ayah = (tag.split("|") + ["", ""])[:2]
                out.append("\u0633\u0648\u0631\u0629 %s \u2014 \u0622\u064a\u0629 %s" % (name, ayah))
    return "\n".join(out)


def handle_command(text, cid, posts):
    parts = text.split()
    cmd = parts[0].lower().split("@")[0]
    if cmd == "/list":
        if not posts:
            return reply(cid, "\u0645\u0641\u064a\u0634 \u0628\u0648\u0633\u062a\u0627\u062a \u0645\u062a\u062e\u0632\u0646\u0629 \u0644\u0633\u0647.")
        lines = ["\u0627\u0644\u0628\u0648\u0633\u062a\u0627\u062a (%d):" % len(posts)]
        for i, p in enumerate(posts[:30], 1):
            first = p.split("\n")[0][:40]
            lines.append("%d. %s" % (i, first))
        if len(posts) > 30:
            lines.append("... \u0648%d \u0643\u0645\u0627\u0646" % (len(posts) - 30))
        reply(cid, "\n".join(lines)[:3500])
    elif cmd == "/count":
        reply(cid, "\u0639\u062f\u062f \u0627\u0644\u0628\u0648\u0633\u062a\u0627\u062a: %d" % len(posts))
    elif cmd == "/del":
        if len(parts) < 2 or not parts[1].isdigit():
            return reply(cid, "\u0627\u0643\u062a\u0628 \u0643\u062f\u0647: /del 3")
        n = int(parts[1])
        if 1 <= n <= len(posts):
            removed = posts.pop(n - 1)
            write_posts(posts)
            reply(cid, "\u0645\u0633\u062d\u062a %d: %s" % (n, removed.split("\n")[0][:40]))
        else:
            reply(cid, "\u0645\u0641\u064a\u0634 \u0631\u0642\u0645 %d. \u0639\u0646\u062f\u0643 %d." % (n, len(posts)))
    else:
        reply(cid, "/list\n/count\n/del 3")


state = load("state.json", {"offset": 0, "index": 0, "last_slot": ""})
posts = read_posts()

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
        handle_command(text, chat.get("id"), posts)
        continue
    if text not in posts:
        posts.append(text)
        added += 1

if added:
    write_posts(posts)
    print("added", added, "total", len(posts))

MAXLATE = int(CFG.get("max_late_minutes", 75))

now = datetime.now(TZ)
cands = []
for h, m in SLOTS:
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    delta = (now - t).total_seconds() / 60.0
    if 0 <= delta <= MAXLATE:
        cands.append((delta, "%s %02d:%02d" % (now.date(), h, m)))

cands.sort()
due = cands[0][1] if cands else None

if "--test" in sys.argv:
    due = "test %s" % now.isoformat()

if due and due != state.get("last_slot"):
    if not posts:
        print("no posts yet")
    else:
        idx = int(state.get("index", 0)) % len(posts)
        body = label_verses(posts[idx])
        try:
            api("sendMessage", chat_id=TARGET, text=body[:4096], link_preview_options='{"is_disabled":true}')
            state["index"] = (idx + 1) % len(posts)
            state["last_slot"] = due
            print("posted", idx + 1, "of", len(posts))
        except Exception as e:
            print("send failed:", e)

json.dump(state, open("state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("done")
