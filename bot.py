#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, re, subprocess, sys, time, urllib.request, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
TARGET = os.environ["TARGET_CHANNEL"].strip()
OWNER = os.environ.get("OWNER_USERNAME", "Ahmed_M_Elshaer").strip()
OWNER_ID = os.environ.get("OWNER_ID", "").strip()

CFG = json.load(open("config.json", encoding="utf-8"))
TZ = ZoneInfo(CFG.get("timezone", "Africa/Cairo"))
SLOTS = [tuple(s) for s in CFG["times"]]
MAXLATE = int(CFG.get("max_late_minutes", 75))
LEAD = int(CFG.get("lead_seconds", 600))
MINGAP = int(CFG.get("min_gap_minutes", 20))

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



def git(*args):
    try:
        return subprocess.run(["git"] + list(args), capture_output=True).returncode == 0
    except Exception as e:
        print("git error:", e)
        return False


def save_state():
    with open("state.json", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def commit_push(msg, allow_pull=True):
    git("add", "-A")
    git("commit", "-m", msg)
    if not allow_pull:
        return git("push")
    for _ in range(3):
        git("pull", "--rebase", "--autostash")
        if git("push"):
            return True
        time.sleep(5)
    return False


state = load("state.json", {"offset": 0, "index": 0, "last_slot": "", "last_post_ts": ""})
posts = read_posts()

# ---------- 1) pick up new posts and commands from the bot's private chat ----------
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
    s = post.get("from") or {}
    if OWNER_ID:
        allowed = str(s.get("id") or "") == OWNER_ID
    else:
        allowed = (s.get("username") or "").lower() == OWNER.lower()
    if not allowed:
        print("ignored sender:", s.get("username"), s.get("id"))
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

# ---------- 2) work out which slot is due (or about to be) ----------
now = datetime.now(TZ)
cands = []
for h, m in SLOTS:
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    delta = (now - t).total_seconds()
    if 0 <= delta <= MAXLATE * 60:
        cands.append((0.0, t, "%s %02d:%02d" % (now.date(), h, m)))
    elif -LEAD <= delta < 0:
        cands.append((-delta, t, "%s %02d:%02d" % (now.date(), h, m)))
cands.sort()

due = None
slot_time = now
slot_key = ""
if cands:
    _, slot_time, slot_key = cands[0]
    due = slot_key

if "--test" in sys.argv:
    due = "test %s" % now.isoformat()
    slot_time = now

# ---------- 3) post, once per slot ----------
if due and due != state.get("last_slot"):
    last_post = state.get("last_post_ts") or ""
    too_soon = False
    if last_post:
        try:
            lp = datetime.fromisoformat(last_post)
            if (now - lp).total_seconds() < MINGAP * 60:
                too_soon = True
        except Exception:
            pass

    if too_soon:
        print("skip: last post was less than %d minutes ago" % MINGAP)
    elif not posts:
        print("no posts yet")
    else:
        wait = (slot_time - now).total_seconds()
        if wait > 0:
            print("waiting %.0fs for slot %s" % (wait, slot_key))
            time.sleep(min(wait, LEAD))
        idx = int(state.get("index", 0)) % len(posts)
        prev = dict(state)
        # claim the slot in the repo BEFORE posting, so two runs cannot both post it
        state["last_slot"] = due
        state["index"] = (idx + 1) % len(posts)
        state["last_post_ts"] = datetime.now(TZ).isoformat()
        save_state()
        if not commit_push("claim " + due, allow_pull=False):
            print("claim failed, another run took this slot")
            git("reset", "--hard", "origin/main")
            sys.exit(0)
        body = label_verses(posts[idx])
        try:
            api("sendMessage", chat_id=TARGET, text=body[:4096],
                link_preview_options='{"is_disabled":true}')
            print("posted", idx + 1, "of", len(posts), "for", due)
        except Exception as e:
            print("send failed:", e)
            state = prev
            save_state()
            commit_push("rollback " + due)
            sys.exit(1)

save_state()
print("done")
