#!/usr/bin/env python3
"""Sagban "disciplinator" Telegram bot.

Pure standard library (Python 3.9+), no pip packages required.

Task 1 — daily start-of-work report
-----------------------------------
Employees post a video in the "Кунлик режа" topic of the group before 09:00.
Every day except Sunday, at 09:00 (Asia/Tashkent, UTC+5), the bot posts in
that same topic:

    Кунингиз Барокатли булсин!
    Иш вактини бошлади:
    1. 07:56:28 - Муаззам
    2. 08:43:09 - Севарахон С12
    ...

Run:  python bot.py          (config in config.json next to this file)
"""

import difflib
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import threading
import unicodedata
import traceback
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):      # Windows console: never crash on Cyrillic/emoji output
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

VERSION = "2026-12-31.1"

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
DATA_PATH = HERE / "data.json"
LOG_PATH = HERE / "bot.log"


class _Tee:
    """Write console output to bot.log as well, so a hidden bot can still be inspected."""
    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        try:
            self.stream.write(text)
            self.stream.flush()
        except Exception:
            pass
        try:
            if LOG_PATH.exists() and LOG_PATH.stat().st_size > 2_000_000:
                os.replace(LOG_PATH, LOG_PATH.with_suffix(".log.1"))
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass

    def flush(self):
        try:
            self.stream.flush()
        except Exception:
            pass


sys.stdout = _Tee(sys.stdout)
sys.stderr = _Tee(sys.stderr)

TZ = timezone(timedelta(hours=5))  # Uzbekistan, no DST

DEFAULT_CONFIG = {
    "token": "",
    "proxy": "",                # optional: "http://host:port" or "socks5://user:pass@host:port"
    "group_id": -1002318997025,
    "topic_id": 995,            # message_thread_id of "Кунлик режа"; change with /mavzu
    "admins": [1720865275],     # Telegram user IDs allowed to give commands
    "report_time": "09:00",
    "skip_weekdays": [6],       # 0=Mon ... 6=Sun
    "header": "Кунингиз Барокатли булсин!\nИш вактини бошлади:",
    "show_missing": True,
    "evening_time": "22:00",
    "evening_header": "Кунлик хисобот ёзмаганлар:",
    "evening_all_done": "Бугун ҳамма кунлик ҳисобот ёзди ✅",
    "reminder_text": "Хисобот ёзмаганизи эслатиб утаман",
    "report_min_chars": 10,
    "report_keywords": ["отчёт", "отчет", "otchet", "otchyot", "ҳисобот", "хисобот", "hisobot"],
    "heartbeat_times": ["07:00", "17:00"],   # private "bot is alive" messages to the admins
    "holidays": [],                          # "YYYY-MM-DD" days with no lists (/dam)
    "reminders": [                           # one-off reminders to the admins (/eslat)
        {"at": "2026-10-26 10:00", "text": "Эслатма: ботнинг маълумотларини GitHub'га юкланг (/eksport билан файлларни олинг)."},
        {"at": "2026-10-26 10:00", "text": "Эслатма: BotFather'да /revoke қилиб янги токен олинг ва config.json га ёзинг, кейин stop.bat → start_hidden.vbs."}
    ],
    "monthly_time": "10:00",                 # on the 1st: previous month's summary to the admins
    "auto_update": True,                     # fetch new bot.py from GitHub and restart by itself
    "update_url": "https://raw.githubusercontent.com/gigabytewtf-debug/coucou/claude/trusting-maxwell-p9z6xu/telegram-bot/bot.py",
    "update_check_minutes": 10,
    "shop_cfg": "C:\\Sagban_hisobot\\sozlama.json",   # онлайн дўкон (Mini App) — Sales Radar веб-сервери созламаси; файл йўқ бўлса дўкон ўчиқ
    "photo_topic_name": "Дуконлар расми",   # topic where shop photos are posted (found by name)
    "photo_topic_id": None,     # set automatically when the topic is seen; may be set by hand
    "photo_report_time": "18:00",
    "photo_report_pause_until": "2027-01-10",   # шу кунгача (шу кун ҳам) 18:00 даги расм рўйхати гуруҳга ЮБОРИЛМАЙДИ; расмлар саналаверади. Бўш "" — пауза йўқ
    "photo_header": "Бугунги дўконлар расми",
    "photos_in_evening": False, # also append the photo counts to the 22:00 "Кунлик режа" message
    "missing_header": "Ишга келмаганлар (09:00 гача видео ташламаганлар):",
    "employees": [
        "Дилшодахон Сгб",
        "Гулшода👨‍👩‍👧‍👧",
        "Абдулвосид Ку12",
        "Ёкутхон Т",
        "Севарахон С12",
        "Умидахон О2",
        "Жаннатой ВЧ",
        "Гавхарой ТП",
        "Зулайхо Ёз",
        "Муаззам",
        "🖤Farangizim🖤",
    ],
    "bindings": {},             # "user_id" -> employee name (learned or set with /biriktir)
    # Ходимнинг эски (алмаштирилган/ўчирилган) Telegram аккаунтлари: бириктирувдан олинади ва қайта ўзи бириктирилмайди.
    "retired_accounts": ["6349144103", "8115418950"]     # Зулайхо Ёз ва Гавхарой ТП нинг эски аккаунтлари (27.12.2026)
}


# ----------------------------------------------------------------- storage

def load_json(path, default):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return json.loads(json.dumps(default))


def save_json(path, obj):
    """Atomic write; retried because Windows (antivirus, a second bot window) may hold the file briefly."""
    tmp = path.with_suffix(".tmp")
    for attempt in range(5):
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            return
        except OSError as e:
            if attempt == 4:
                print(f"saqlash xato ({path.name}): {e}")
                return
            time.sleep(0.3)


config = load_json(CONFIG_PATH, DEFAULT_CONFIG)
for k, v in DEFAULT_CONFIG.items():
    config.setdefault(k, v)
_retired = {str(x) for x in config.get("retired_accounts") or []}
if _retired & set(config["bindings"]):
    for _u in _retired:
        if _u in config["bindings"]:
            print(f"eski akkaunt biriktiruvdan olindi: {config['bindings'].pop(_u)} (ID {_u})")
    save_json(CONFIG_PATH, config)
data = load_json(DATA_PATH, {"videos": {}, "reports_sent": {}, "offset": 0})
lock = threading.Lock()

TOKEN = os.environ.get("BOT_TOKEN") or config.get("token")
if not TOKEN:
    sys.exit("Token topilmadi: config.json ichida \"token\" ni to'ldiring yoki BOT_TOKEN muhit o'zgaruvchisini bering.")
API = f"https://api.telegram.org/bot{TOKEN}/"


# ----------------------------------------------------------------- telegram

API_HOST = "api.telegram.org"
_conns = {}          # http_timeout -> persistent HTTPS connection (keeps TLS handshakes rare)
_conn_locks = {}     # http_timeout -> lock, so a send never waits behind the long poll
_conn_locks_guard = threading.Lock()
backlog_drained = threading.Event()   # set once the first getUpdates batch after start is processed


def _conn_lock(timeout):
    with _conn_locks_guard:
        return _conn_locks.setdefault(timeout, threading.Lock())


def _new_connection(timeout):
    proxy = (config.get("proxy") or os.environ.get("BOT_PROXY")
             or os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or "").strip()
    if proxy.startswith("socks"):
        try:
            import socks  # PySocks:  pip install pysocks
        except ImportError:
            sys.exit("SOCKS proksi uchun PySocks kerak:  pip install pysocks")
        u = urllib.parse.urlparse(proxy)
        kind = socks.SOCKS5 if "5" in u.scheme else socks.SOCKS4
        socks.set_default_proxy(kind, u.hostname, u.port, username=u.username, password=u.password)
        socket.socket = socks.socksocket
        return http.client.HTTPSConnection(API_HOST, 443, timeout=timeout)
    if proxy.startswith("http"):
        u = urllib.parse.urlparse(proxy)
        c = http.client.HTTPSConnection(u.hostname, u.port, timeout=timeout)
        headers = {}
        if u.username:
            import base64
            headers["Proxy-Authorization"] = "Basic " + base64.b64encode(f"{u.username}:{u.password or ''}".encode()).decode()
        c.set_tunnel(API_HOST, 443, headers)
        return c
    return http.client.HTTPSConnection(API_HOST, 443, timeout=timeout)


def _drop_connection(timeout):
    c = _conns.pop(timeout, None)
    if c is not None:
        try:
            c.close()
        except Exception:
            pass


def api(method, http_timeout=15, retries=3, **params):
    """Call a Bot API method over a persistent connection; retry on network errors."""
    body = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Connection": "keep-alive"}
    last = None
    for attempt in range(retries):
        with _conn_lock(http_timeout):
            try:
                conn = _conns.get(http_timeout)
                if conn is None:
                    conn = _conns[http_timeout] = _new_connection(http_timeout)
                conn.request("POST", f"/bot{TOKEN}/{method}", body, headers)
                resp = conn.getresponse()
                raw = resp.read()
            except (OSError, http.client.HTTPException) as e:   # timeouts, resets, TLS, closed keep-alive
                _drop_connection(http_timeout)
                last = e
                if attempt < retries - 1:
                    time.sleep(1 + attempt)
                continue
        try:
            out = json.loads(raw)
        except ValueError:
            _drop_connection(http_timeout)
            raise RuntimeError(f"{method}: HTTP {resp.status}, javob JSON emas")
        if not out.get("ok"):
            raise RuntimeError(f"{method}: {out}")
        return out["result"]
    raise RuntimeError(f"{method}: tarmoq xatosi ({last})")


# Пастки тугмалар (микрофон ёнидаги ⊞) — Sales Radar ботидаги каби: ёзув + буйруқ. Фақат админ шахсий чатида.
MENU_BUTTONS = [
    ("📋 Бугун келганлар", "hisobot"), ("📝 Ҳисобот ёзмаганлар", "kechki"),
    ("📷 Бугунги расмлар", "rasmlar"), ("🗓 Кунлар (тақвим)", "kunlar"),
    ("📊 Ойлик давомат (PDF)", "oylik"), ("👥 Ходимлар", "xodimlar"),
    ("🏖 Дам кунлари", "damlar"), ("⏰ Эслатмалар", "eslatmalar"),
    ("💬 Мавзулар", "mavzular"), ("🛡 Админлар", "adminlar"),
    ("📦 Маълумотни олиш", "eksport"), ("🔄 Янгиланишни текшириш", "yangila"),
    ("✅ Бот ишлаяптими", "ping"), ("⚙️ Бошқарув буйруқлари", "help"),
]
ADMIN_BUTTONS = [[t for t, _ in MENU_BUTTONS[i:i + 2]] for i in range(0, len(MENU_BUTTONS), 2)]
TITLE2CMD = {t: c for t, c in MENU_BUTTONS}

ADMIN_COMMANDS = [
    ("hisobot", "Бугун келганлар рўйхати"),
    ("kechki", "Бугун ҳисобот ёзмаганлар"),
    ("rasmlar", "Бугунги расмлар сони"),
    ("kunlar", "Тақвим: кунни танлаб тўлиқ ҳисобот"),
    ("oylik", "Ойлик жадвал"),
    ("xodimlar", "Ходимлар рўйхати"),
    ("qosh", "Ходим қўшиш: /qosh Исм"),
    ("ochir", "Ходимни ўчириш: /ochir 5"),
    ("nom", "Исмини ўзгартириш: /nom 5 Янги Исм"),
    ("biriktir", "ID ни ходимга бириктириш: /biriktir ID 5"),
    ("yoz", "Гуруҳга бот номидан ёзиш: /yoz линк матн"),
    ("yozdi", "Ҳисобот ёзган деб белгилаш: /yozdi 5"),
    ("keldi", "Келган деб белгилаш: /keldi 5 08:40"),
    ("dam", "Дам куни: /dam 2026-11-01"),
    ("damlar", "Дам кунлари рўйхати"),
    ("eslat", "Эслатма: /eslat 2026-11-01 10:00 Матн"),
    ("eslatmalar", "Кутилаётган эслатмалар"),
    ("eksport", "Маълумотларни файл қилиб олиш"),
    ("mavzular", "Бот кўрган мавзулар"),
    ("adminlar", "Админлар рўйхати"),
    ("dokon", "Онлайн дўконни очиш"),
    ("buyurtmalar", "Дўкон: охирги 10 та буюртма"),
    ("narx", "Дўкон: нархларни 1С дан янгилаш"),
    ("ping", "Бот ишлаяптими"),
    ("yangila", "GitHub'дан янги нусхани ҳозироқ текшириш"),
    ("qayta", "Ботни қайта ишга тушириш"),
    ("nega", "Нега саналмади: /nega 8"),
    ("menyu", "Пастдаги тугмаларни кўрсатиш"),
]


def _is_admin_chat(chat_id):
    try:
        return int(chat_id) in [int(a) for a in config.get("admins", [])]
    except Exception:
        return False


def send(chat_id, text, thread_id=None, reply_to=None, keyboard=None, buttons=None):
    markup = None
    if not keyboard and not buttons and thread_id is None and _is_admin_chat(chat_id):
        buttons = ADMIN_BUTTONS          # ⊞ пастки тугмалар ҳар хабардан кейин ҳам турсин (Sales Radar каби)
    if keyboard:
        markup = {"inline_keyboard": keyboard}
    elif buttons:
        markup = {"keyboard": [[{"text": b} for b in row] for row in buttons],
                  "resize_keyboard": True}
    return api("sendMessage", chat_id=chat_id, text=text,
               message_thread_id=thread_id, reply_to_message_id=reply_to,
               reply_markup=json.dumps(markup) if markup else None)


def setup_commands():
    """Show the command menu only to the admins (employees see nothing)."""
    try:
        api("setMyCommands", commands=json.dumps([]))
        cmds = json.dumps([{"command": c, "description": d} for c, d in ADMIN_COMMANDS])
        for admin in config["admins"]:
            api("setMyCommands", commands=cmds, scope=json.dumps({"type": "chat", "chat_id": admin}))
    except Exception as e:
        print("buyruqlar menyusi o'rnatilmadi:", e)


# ----------------------------------------------------------------- онлайн дўкон (Telegram Mini App)
# Дўкон саҳифаси ва буюртмалар Sales Radar веб-серверида (C:\Sagban_hisobot, shop.py) ишлайди.
# Telegram'ни фақат ШУ бот тинглайди: мижозга «Do'kon» тугмасини кўрсатади, телефон контактини ва
# админ буйруқларини (/buyurtmalar, /narx) маҳаллий сўров билан веб-серверга узатади.
_shop = {"t": 0, "ok": False, "url": "", "port": 0, "menu": False}


def _shop_secret():
    import hashlib
    return hashlib.sha256((TOKEN + ":shop-local").encode()).hexdigest()


def shop_local(cmd, **kw):
    """Шу компьютердаги веб-серверга сўров. Жавоб dict ёки None (сервер ўчиқ / рад этди)."""
    if not _shop["port"]:
        return None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", _shop["port"], timeout=40 if cmd == "narx" else 5)
        body = json.dumps(dict(kw, cmd=cmd)).encode()
        conn.request("POST", "/shop/local", body, {"Content-Type": "application/json", "X-Shop-Secret": _shop_secret()})
        out = json.loads(conn.getresponse().read() or b"{}")
        conn.close()
        return out if isinstance(out, dict) else None
    except Exception:
        return None


def shop_on():
    """Дўкон ишлаяптими (веб-сервер жавоб беряпти ва токен мос). Натижа 5 дақиқа (ўчиқ бўлса 1 дақиқа) эслаб қолинади."""
    if time.time() - _shop["t"] < (300 if _shop["ok"] else 60):
        return _shop["ok"]
    _shop["t"] = time.time()
    ok = False
    try:
        cfg = json.loads(Path(config.get("shop_cfg") or "").read_text(encoding="utf-8-sig"))
        url = (cfg.get("web_url") or "").rstrip("/")
        _shop["port"] = int(cfg.get("web_port") or 8765)
        if url:
            r = shop_local("ping")
            ok = bool(r and r.get("ok") and r.get("enabled"))
            _shop["url"] = url + "/shop"
    except Exception:
        ok = False
    _shop["ok"] = ok
    if ok and not _shop["menu"]:
        shop_menu()
    return ok


def _shop_button(text="🛒 Do'konni ochish"):
    return [[{"text": text, "web_app": {"url": _shop["url"]}}]]


def shop_menu():
    """Шахсий чатларда пастдаги меню тугмаси — «Do'kon»; админларда эса одатдагидек буйруқлар менюси қолади."""
    try:
        api("setChatMenuButton", menu_button=json.dumps({"type": "web_app", "text": "🛒 Do'kon", "web_app": {"url": _shop["url"]}}))
        for admin in config["admins"]:
            api("setChatMenuButton", chat_id=admin, menu_button=json.dumps({"type": "commands"}))
        _shop["menu"] = True
    except Exception as e:
        print("do'kon menyu tugmasi:", e)


def shop_greet(chat_id):
    """Мижозга дўкон тугмаси. Дўкон ўчиқ бўлса ҳеч нарса юбормайди."""
    if not shop_on():
        return False
    send(chat_id, "Assalomu alaykum! Sagban Fergana onlayn do‘koni.\n"
                  "Mahsulotlarni tanlang, savatga qo‘shing — Farg‘ona bo‘ylab yetkazib beramiz.",
         keyboard=_shop_button())
    return True


def edit(chat_id, message_id, text, keyboard=None):
    return api("editMessageText", chat_id=chat_id, message_id=message_id, text=text,
               reply_markup=json.dumps({"inline_keyboard": keyboard}) if keyboard else None)


# ----------------------------------------------------------------- helpers

def now():
    return datetime.now(TZ)


def today_key(dt=None):
    return (dt or now()).strftime("%Y-%m-%d")


_LAT = [("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е"),
        ("o'", "ў"), ("o‘", "ў"), ("oʻ", "ў"), ("g'", "ғ"), ("g‘", "ғ"), ("gʻ", "ғ"),
        ("a", "а"), ("b", "б"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "ҳ"),
        ("i", "и"), ("j", "ж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"),
        ("p", "п"), ("q", "қ"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"),
        ("w", "в"), ("x", "х"), ("y", "й"), ("z", "з"), ("c", "к")]


def translit(s):
    s = (s or "").lower()
    for lat, cyr in _LAT:
        s = s.replace(lat, cyr)
    return s


def norm(s):
    """Cyrillic letters/digits only, Latin transliterated: 'Sevara' -> 'севара'."""
    s = translit(s)
    s = s.replace("ҳ", "х").replace("ў", "у").replace("қ", "к").replace("ғ", "г").replace("ё", "е")
    return re.sub(r"[^0-9а-я]+", "", s)


def similar(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def display_name(user):
    return " ".join(p for p in [user.get("first_name"), user.get("last_name")] if p).strip()


def match_employee(user):
    """Return the canonical employee name for a Telegram user, or None."""
    uid = str(user["id"])
    if uid in config["bindings"]:
        return config["bindings"][uid]
    if uid in {str(x) for x in config.get("retired_accounts") or []}:
        return None                      # эски аккаунт: исми ўхшаса ҳам қайта бириктирилмайди
    shown = display_name(user)
    nshown = norm(shown)
    if len(nshown) < 3:
        return None                      # emoji-only names: bind with /biriktir
    words = [norm(w) for w in shown.split() if len(norm(w)) >= 4]
    scored = []
    for emp in config["employees"]:
        nemp = norm(emp)
        first = norm(emp.split()[0]) if emp.split() else nemp
        score = max(similar(nshown, nemp), similar(nshown, first),
                    1.0 if (nshown.startswith(first) or first.startswith(nshown)) and min(len(first), len(nshown)) >= 5 else 0,
                    *(similar(w, first) for w in words))
        scored.append((score, emp))
    scored.sort(reverse=True)
    best, second = scored[0], (scored[1] if len(scored) > 1 else (0, ""))
    if best[0] >= 0.8 and best[0] - second[0] >= 0.1:
        config["bindings"][uid] = best[1]
        save_json(CONFIG_PATH, config)
        return best[1]
    return None


def is_video(msg):
    if "video" in msg or "video_note" in msg:
        return True
    doc = msg.get("document")
    return bool(doc and str(doc.get("mime_type", "")).startswith("video/"))


def is_photo(msg):
    if "photo" in msg:
        return True
    doc = msg.get("document")
    return bool(doc and str(doc.get("mime_type", "")).startswith("image/"))


def record_photo(msg):
    user = msg.get("from") or {}
    if user.get("is_bot"):
        return
    name = match_employee(user)
    if not name:
        return
    t = datetime.fromtimestamp(msg["date"], TZ)
    day = today_key(t)
    rec = data.setdefault("photos", {}).setdefault(day, {}).setdefault(name, {"count": 0, "first": None, "last": None})
    group = msg.get("media_group_id")          # an album arrives as several messages sharing this id
    if group:
        groups = rec.setdefault("groups", [])
        if group in groups:
            return                                # same album: already counted once
        groups.append(group)
        del groups[:-50]
    rec["count"] += 1
    hhmmss = t.strftime("%H:%M:%S")
    rec["first"] = min(rec["first"] or hhmmss, hhmmss)
    rec["last"] = max(rec["last"] or hhmmss, hhmmss)
    save_json(DATA_PATH, data)


def build_photos(day):
    photos = data.get("photos", {}).get(day, {})
    rows = sorted(config["employees"], key=lambda e: -photos.get(e, {}).get("count", 0))
    total = sum(photos.get(e, {}).get("count", 0) for e in config["employees"])
    if day == today_key():
        header = config["photo_header"]
    else:
        y, m, d = (int(x) for x in day.split("-"))
        header = f"Дўконлар расми {d:02d}.{m:02d}.{y}"
    lines = [f"{header} (жами {total} та):"]
    for i, e in enumerate(rows, 1):
        n = photos.get(e, {}).get("count", 0)
        lines.append(f"{i}. {e} — {n} та" if n else f"{i}. {e} — йўқ")
    return "\n".join(lines)


def learn_topic(msg):
    """Forum messages carry the topic's name; remember thread_id -> name and resolve configured topics."""
    thread = msg.get("message_thread_id")
    created = (msg.get("reply_to_message") or {}).get("forum_topic_created")
    if thread is None or not created:
        return
    topics = data.setdefault("topics", {})
    if topics.get(str(thread)) != created["name"]:
        topics[str(thread)] = created["name"]
        save_json(DATA_PATH, data)
    if config["photo_topic_id"] is None and norm(created["name"]) == norm(config["photo_topic_name"]):
        config["photo_topic_id"] = thread
        save_json(CONFIG_PATH, config)
        print(f"[{now():%H:%M:%S}] «{created['name']}» mavzusi topildi (ID {thread})")


def photo_topic_id():
    if config["photo_topic_id"] is not None:
        return config["photo_topic_id"]
    for tid, name in data.get("topics", {}).items():
        if norm(name) == norm(config["photo_topic_name"]):
            return int(tid)
    return None


def in_report_topic(msg):
    if config["topic_id"] is None:
        return True
    return msg.get("message_thread_id") == config["topic_id"]


def is_admin(user):
    return user and user["id"] in config["admins"]


# ----------------------------------------------------------------- report

def build_report(day):
    """Who posted a video before report_time (e.g. 09:00:00) and who did not."""
    cutoff = config["report_time"] + ":00"
    videos = data["videos"].get(day, {})
    rows = sorted((v for v in videos.values() if v["time"] < cutoff), key=lambda v: v["time"])
    lines = [config["header"]]
    for i, v in enumerate(rows, 1):
        lines.append(f"{i}. {v['time']} - {v['name']}")
    if not rows:
        lines.append("Ҳали ҳеч ким видео ташламади.")
    if config["show_missing"]:
        seen = {v["name"] for v in rows}
        missing = [e for e in config["employees"] if e not in seen]
        if missing:
            lines.append("")
            lines.append(config["missing_header"])
            lines.extend(f"- {e}" for e in missing)
    return "\n".join(lines)


MONTHS = ["Январ", "Феврал", "Март", "Апрел", "Май", "Июн",
          "Июл", "Август", "Сентябр", "Октябр", "Ноябр", "Декабр"]


def calendar_keyboard(year, month):
    """Inline keyboard with the days of a month; days with records are marked with a dot."""
    first = datetime(year, month, 1, tzinfo=TZ)
    days_in_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    rows = [[{"text": t, "callback_data": "noop"} for t in ["Ду", "Се", "Чо", "Па", "Жу", "Ша", "Як"]]]
    row = [{"text": " ", "callback_data": "noop"}] * first.weekday()
    for d in range(1, days_in_month.day + 1):
        key = f"{year:04d}-{month:02d}-{d:02d}"
        mark = "•" if data["videos"].get(key) or data.get("reports", {}).get(key) or data.get("photos", {}).get(key) else ""
        row.append({"text": f"{d}{mark}", "callback_data": f"day:{key}"})
        if len(row) == 7:
            rows.append(row)
            row = []
    if row:
        row += [{"text": " ", "callback_data": "noop"}] * (7 - len(row))
        rows.append(row)
    prev_m = (first - timedelta(days=1))
    next_m = (days_in_month + timedelta(days=1))
    rows.append([{"text": "◀ " + MONTHS[prev_m.month - 1], "callback_data": f"month:{prev_m:%Y-%m}"},
                 {"text": MONTHS[next_m.month - 1] + " ▶", "callback_data": f"month:{next_m:%Y-%m}"}])
    return rows


def calendar_text(year, month):
    return f"📅 {MONTHS[month - 1]} {year}\nКунни танланг (• — маълумот бор):"


def day_report(day):
    y, m, d = (int(x) for x in day.split("-"))
    title = f"📅 {d:02d}.{m:02d}.{y}"
    if day not in data["videos"] and day not in data.get("reports", {}) and day not in data.get("photos", {}):
        return f"{title}\nБу кун учун маълумот йўқ."
    reports = data.get("reports", {}).get(day, {})
    rows = sorted(reports.items(), key=lambda kv: kv[1]["time"])
    cutoff = config["evening_time"] + ":00"
    evening = ["Кунлик ҳисобот ёзганлар:"] + [f"{i}. {t['time']} - {n}{' (кеч)' if t['time'] >= cutoff else ''}"
                                              for i, (n, t) in enumerate(rows, 1)]
    if not rows:
        evening.append("ҳеч ким")
    evening += ["", build_evening(day)[0], "", build_photos(day)]
    return f"{title}\n\n{build_report(day)}\n\n" + "\n".join(evening)


def build_evening(day):
    """Who has not written the daily text report in the topic before evening_time."""
    cutoff = config["evening_time"] + ":00"
    written = {n for n, r in data.get("reports", {}).get(day, {}).items() if r["time"] < cutoff}
    missing = [e for e in config["employees"] if e not in written]
    if not missing:
        return config["evening_all_done"], []
    lines = [config["evening_header"]]
    lines += [f"{i}. {e}" for i, e in enumerate(missing, 1)]
    return "\n".join(lines), missing


def employee_user_ids(name):
    """All Telegram accounts bound to the employee, newest binding first (an employee can change account)."""
    return [int(uid) for uid, n in config["bindings"].items() if n == name][::-1]


def employee_user_id(name):
    ids = employee_user_ids(name)
    return ids[0] if ids else None


# Байрам танаффуси: шу оралиқдаги кунлар (иккала чети ҳам) дам куни ҳисобланади — гуруҳга эрталабки/кечки
# рўйхатлар чиқмайди, шахсий эслатмалар бормайди, ойлик давоматда ҳам иш куни саналмайди.
HOLIDAY_RANGES = [("2026-12-31", "2027-01-05")]


def is_off_day(day):
    y, m, d = (int(x) for x in day.split("-"))
    if any(a <= day <= b for a, b in HOLIDAY_RANGES):
        return True
    return datetime(y, m, d).weekday() in config["skip_weekdays"] or day in config["holidays"]


def working_days(year, month, until=None):
    """Working days of the month up to today, starting from the first day the bot has data for."""
    recorded = [k for part in ("videos", "reports", "photos") for k in data.get(part, {})]
    first_data = min(recorded) if recorded else None
    days, d = [], datetime(year, month, 1, tzinfo=TZ)
    end = until or now()
    while d.month == month and d.date() <= end.date():
        key = d.strftime("%Y-%m-%d")
        if not is_off_day(key) and (first_data is None or key >= first_data):
            days.append(key)
        d += timedelta(days=1)
    return days


def build_monthly(year, month):
    days = working_days(year, month)
    cutoff_v = config["report_time"] + ":00"
    cutoff_r = config["evening_time"] + ":00"
    lines = [f"📊 {MONTHS[month - 1]} {year} — иш кунлари: {len(days)}",
             "(келди / келмади / ҳисобот йўқ / расмлар)"]
    rows = []
    for e in config["employees"]:
        came = sum(1 for d in days if e in data["videos"].get(d, {}) and data["videos"][d][e]["time"] < cutoff_v)
        wrote = sum(1 for d in days if e in data.get("reports", {}).get(d, {}) and data["reports"][d][e]["time"] < cutoff_r)
        photos = sum(data.get("photos", {}).get(d, {}).get(e, {}).get("count", 0) for d in days)
        rows.append((len(days) - came, e, came, wrote, photos))
    rows.sort()
    for i, (absent, e, came, wrote, photos) in enumerate(rows, 1):
        lines.append(f"{i}. {e} — {came} / {absent} / {len(days) - wrote} / {photos}")
    return "\n".join(lines)


def monthly_rows(year, month):
    """Ойлик давомат: [(ходим, келди, келмади, ҳисобот йўқ, расмлар)] ва иш кунлари рўйхати — build_monthly билан бир хил қоида."""
    days = working_days(year, month)
    cutoff_v = config["report_time"] + ":00"
    cutoff_r = config["evening_time"] + ":00"
    rows = []
    for e in config["employees"]:
        came = sum(1 for d in days if e in data["videos"].get(d, {}) and data["videos"][d][e]["time"] < cutoff_v)
        wrote = sum(1 for d in days if e in data.get("reports", {}).get(d, {}) and data["reports"][d][e]["time"] < cutoff_r)
        photos = sum(data.get("photos", {}).get(d, {}).get(e, {}).get("count", 0) for d in days)
        rows.append((e, came, len(days) - came, len(days) - wrote, photos))
    return rows, days


MONTHS_LOW = ["январ", "феврал", "март", "апрел", "май", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр"]


# ---- PDF дизайни (Sales Radar билан бир хил): sagban_style.py + fonts/ ботнинг ўз папкасида туради,
# GitHub'дан bot.py билан бирга янгиланади; PDF ни Playwright (Chromium) чизади — бот ўзи ўрнатади.
EXTRA_FILES = ["sagban_style.py"] + [f"fonts/onest-{s_}-{w}-normal.woff2" for s_ in ("cyrillic", "latin") for w in (400, 500, 600, 700)]


def style_kit():
    """sagban_style.py турган папка: аввал ботнинг ўзиники, бўлмаса config.style_kit, бўлмаса Sagban_hisobot\\kit."""
    if (HERE / "sagban_style.py").exists():
        return str(HERE)
    return config.get("style_kit") or r"C:\Sagban_hisobot\kit"


def sync_extras():
    """sagban_style.py ва шрифтларни GitHub'дан (bot.py ёнидан) олиб, ўзгарган бўлса ёзади."""
    url = config.get("update_url") or ""
    if not url or "/" not in url:
        return
    base = url.rsplit("/", 1)[0]
    for rel in EXTRA_FILES:
        try:
            remote = _http_get(f"{base}/{rel}")
            dst = HERE / rel
            if dst.exists() and dst.read_bytes() == remote:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".new")
            tmp.write_bytes(remote)
            os.replace(tmp, dst)
            print("yangilandi:", rel)
        except Exception as e:
            print("qo'shimcha fayl olinmadi:", rel, e)


_CHROMIUM_TEST = ("from playwright.sync_api import sync_playwright\n"
                  "p = sync_playwright().start(); b = p.chromium.launch(headless=True); b.close(); p.stop()\n")


def ensure_pdf_engine():
    """PDF чизувчи (Playwright + Chromium) ботнинг ўз Python'ида борлигини текширади, йўқ бўлса ўрнатади.
    Бир марта, бот ишга тушганда (фонда). Хато бўлса — фақат админга битта хабар."""
    py = sys.executable
    def run(args, t):
        return subprocess.run([py] + args, capture_output=True, text=True, timeout=t)
    try:
        if run(["-c", _CHROMIUM_TEST], 120).returncode == 0:
            return True
        print("PDF dasturi (Playwright) o'rnatilmoqda...")
        if run(["-c", "import playwright"], 60).returncode != 0:
            r = run(["-m", "pip", "install", "--disable-pip-version-check", "playwright"], 900)
            if r.returncode != 0:
                r = run(["-m", "pip", "install", "--user", "--disable-pip-version-check", "playwright"], 900)
        run(["-m", "playwright", "install", "chromium"], 1800)
        ok = run(["-c", _CHROMIUM_TEST], 120).returncode == 0
        print("PDF dasturi:", "tayyor" if ok else "o'rnatilmadi")
        if not ok:
            send_admins("⚠️ PDF дастури (Playwright) ўрнатилмади — ойлик давомат матн кўринишида келади. "
                        "Компьютерда: py -3 -m pip install playwright, кейин py -3 -m playwright install chromium")
        return ok
    except Exception as e:
        print("ensure_pdf_engine xato:", e)
        return False


def _startup_extras():
    try:
        sync_extras()
    except Exception as e:
        print("sync_extras:", e)
    ensure_pdf_engine()


def build_monthly_html(year, month):
    """Ойлик давомат — Sales Radar дизайнида HTML (C:\\Sagban_hisobot\\kit\\sagban_style.py). Йўқ бўлса None."""
    import importlib.util
    kit = style_kit()
    path = os.path.join(kit, "sagban_style.py")
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("sagban_style", path)
    St = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(St)
    E = St.E
    rows, days = monthly_rows(year, month)
    n = len(days)
    if not n or not rows:
        return None
    pf = lambda v: f"{v:.0f}%"
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    th = lambda v: f"{v:,.0f}".replace(",", " ")
    rows.sort(key=lambda r: (-r[1], r[3], r[0]))
    came_tot = sum(r[1] for r in rows); absent_tot = sum(r[2] for r in rows); norep_tot = sum(r[3] for r in rows); ph_tot = sum(r[4] for r in rows)
    avg_came = came_tot / len(rows); avg_pct = came_tot / (n * len(rows)) * 100
    worst = max(rows, key=lambda r: r[2])
    upto = f" (1–{now().day})" if (year, month) == (now().year, now().month) else ""
    title = f"{MONTHS[month - 1]} {year} — келиш, ҳисобот ва расмлар"
    body = St.header("Сагбан · савдо ходимлари · давомат", title,
                     f"{now():%d.%m.%Y %H:%M} ҳолатига<br>иш кунлари: {n}{upto}")
    body += ('<div class="kpis c4">'
             + St.kpi("Ўртача келиш", f1(avg_came), f"{pf(avg_pct)} · {len(rows)} ходим · {n} иш куни", "var(--green)", "кун")
             + St.kpi("Келмаган кунлар", str(absent_tot), (f"энг кўп: {E(worst[0])} ({worst[2]})" if worst[2] else "ҳамма келган"), "var(--red)", "кун")
             + St.kpi("Ҳисобот йўқ", str(norep_tot), f"ўртача {f1(norep_tot / len(rows))} кун", "var(--orange)", "кун")
             + St.kpi("Расмлар", th(ph_tot), f"ўртача {f1(ph_tot / came_tot if came_tot else 0)} та / келган кун", "var(--blue)", "та") + "</div>")

    def chip_by(v, good, warn):
        return St.chip(str(v), "good" if v <= good else ("warn" if v <= warn else "bad"))
    tr = ""
    for i, (e, came, absent, norep, ph) in enumerate(rows, 1):
        p = came / n * 100
        col = "var(--green)" if p >= 90 else ("var(--orange)" if p >= 75 else "var(--red)")
        kind = "good" if p >= 90 else ("warn" if p >= 75 else "bad")
        tr += (f'<tr><td>{i}</td><td class="l nm"><b>{E(e)}</b></td><td><b>{came}</b></td><td>{chip_by(absent, 2, 4)}</td>'
               f'<td class="l" style="width:17%"><div style="height:8px;border-radius:4px;background:var(--track)"><div style="height:8px;border-radius:4px;background:{col};width:{min(p, 100):.0f}%"></div></div></td>'
               f'<td>{St.chip(pf(p), kind)}</td><td>{chip_by(norep, 2, 6)}</td><td>{th(ph)}</td><td>{f1(ph / came if came else 0)}</td></tr>')
    tr += (f'<tr class="tot"><td></td><td class="l">Жами / ўртача</td><td>{came_tot}</td><td>{absent_tot}</td><td></td>'
           f'<td>{pf(avg_pct)}</td><td>{norep_tot}</td><td>{th(ph_tot)}</td><td>{f1(ph_tot / came_tot if came_tot else 0)}</td></tr>')
    body += St.card("Савдо ходимлари бўйича",
                    '<table class="t"><thead><tr><th>№</th><th class="l">Савдо ходими</th><th>Келди</th><th>Келмади</th><th class="l">Келиш</th>'
                    f'<th>Келиш %</th><th>Ҳисобот йўқ</th><th>Расмлар</th><th>Расм / келган кун</th></tr></thead><tbody>{tr}</tbody></table>',
                    f"Келиш % = келган кун ÷ {n} · яшил ≥ 90%, сариқ 75–89%, қизил < 75%. Келди — {config['report_time']} гача видео ташлаган кунлар. "
                    f"«Ҳисобот йўқ» — {config['evening_time']} гача ҳисобот ёзилмаган кунлар.")
    bars = St.hbars([(e, ph, St.SERIES[i % len(St.SERIES)]) for i, (e, ph) in enumerate(sorted(((r[0], r[4]) for r in rows), key=lambda x: -x[1]))], lw=150, rw=50)
    best = max(rows, key=lambda r: (r[1], -r[3]))
    low = [r for r in rows if r[1] / n < 0.75]
    norep_top = sorted([r for r in rows if r[3] > 0], key=lambda r: -r[3])[:3]
    ph_best = max(rows, key=lambda r: (r[4] / r[1]) if r[1] else 0)
    notes = [f"Энг яхши давомат: {E(best[0])} — {best[1]} / {n} кун ({pf(best[1] / n * 100)})."]
    if low: notes.append("75% дан паст келиш: " + ", ".join(f"{E(r[0])} ({r[1]} кун, {pf(r[1] / n * 100)})" for r in low) + ".")
    if norep_top: notes.append("Ҳисобот энг кўп топширилмаган: " + ", ".join(f"{E(r[0])} ({r[3]} кун)" for r in norep_top) + ".")
    if ph_best[1]: notes.append(f"Келган кунига энг кўп расм: {E(ph_best[0])} — {f1(ph_best[4] / ph_best[1])} та; жами бўйича {f1(ph_tot / came_tot if came_tot else 0)} та.")
    body += ('<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'
             + St.card(f"Расмлар сони ({MONTHS_LOW[month - 1]})", bars)
             + St.card("Хулоса", '<ul class="rec">' + "".join(f"<li>{x}</li>" for x in notes) + "</ul>") + "</div>")
    return St.html_doc(f"Давомат {MONTHS[month - 1]} {year}", body, portrait=True)


def _pythons():
    """PDF чизиш учун Python'лар: аввал ботнинг ўзиники, кейин Sagban_hisobot ишлатадигани (Playwright шунда)."""
    out = [sys.executable]
    la = os.environ.get("LOCALAPPDATA", "")
    for v in ("Python312", "Python313", "Python311"):
        p = os.path.join(la, "Programs", "Python", v, "python.exe")
        if os.path.exists(p) and p not in out:
            out.append(p)
    return out


def monthly_pdf(year, month):
    """Давомат PDF файлини яратади, йўлини қайтаради. Бўлмаса None (кейин матн юборилади)."""
    htm = build_monthly_html(year, month)
    if not htm:
        return None
    kit = style_kit()
    out_dir = HERE / "out"
    out_dir.mkdir(exist_ok=True)
    pdf = out_dir / f"Davomat_{year}-{month:02d}.pdf"
    hp = out_dir / f"Davomat_{year}-{month:02d}.html"
    hp.write_text(htm, encoding="utf-8")
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import sagban_style as S; "
            "S.pdf_from_html(open(sys.argv[2], encoding='utf-8').read(), sys.argv[3], html_path=sys.argv[2], portrait=True)")
    last = ""
    for py in _pythons():
        try:
            r = subprocess.run([py, "-c", code, kit, str(hp), str(pdf)], capture_output=True, text=True, timeout=180)
            if r.returncode == 0 and pdf.exists() and pdf.stat().st_size > 1000:
                return str(pdf)
            last = (r.stderr or r.stdout or "")[-300:]
        except Exception as e:
            last = repr(e)
    print("davomat PDF chiqmadi:", last)
    return None


def month_picker():
    """Маълумот бор ойлар — инлайн тугмалар (охирги 6 ой)."""
    keys = sorted({k[:7] for part in ("videos", "reports", "photos") for k in data.get(part, {})})[-6:]
    row, rows = [], []
    for k in keys:
        y, m = (int(x) for x in k.split("-"))
        row.append({"text": f"📅 {MONTHS[m - 1]} {y}", "callback_data": f"oy:{k}"})
        if len(row) == 3:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return rows


def send_monthly(chat_id, year, month, thread_id=None, pick=False):
    """Ойлик давомат: PDF (Sales Radar дизайни); чиқмаса — аввалги матн кўриниши."""
    path = None
    try:
        path = monthly_pdf(year, month)
    except Exception as e:
        print("davomat PDF xato:", e)
    if path:
        api_document(chat_id, path, caption=f"📊 Давомат — {MONTHS[month - 1]} {year}: келиш, ҳисобот ва расмлар")
    else:
        send(chat_id, build_monthly(year, month), thread_id=thread_id)
    if pick:
        kb = month_picker()
        if len(kb) and sum(len(r) for r in kb) > 1:
            send(chat_id, "Бошқа ойни танлаш:", thread_id=thread_id, keyboard=kb)


def not_started():
    """Employees who cannot receive private messages yet."""
    bound = {v: k for k, v in config["bindings"].items()}
    started = set(data.get("started", []))
    out = []
    for e in config["employees"]:
        if e not in bound:
            out.append(f"{e} (ҳали танилмаган)")
        elif bound[e] not in started:
            out.append(e)
    return out


def send_admins(text):
    for admin in config["admins"]:
        try:
            send(admin, text)
        except Exception as e:
            print("admin xabar xato:", e)


def send_heartbeat(hhmm):
    text = f"Бот тайёр ✅ {now():%d.%m.%Y %H:%M} (нусха {VERSION})"
    ns = not_started()
    if ns and hhmm == config["heartbeat_times"][-1]:
        text += "\n\nБотга Start босмаганлар:\n" + "\n".join(f"- {n}" for n in ns)
    send_admins(text)
    data.setdefault("heartbeat_sent", {})[f"{today_key()} {hhmm}"] = now().isoformat()
    save_json(DATA_PATH, data)


def due_reminders():
    """Reminders whose time has come (within the last 12 hours) and not yet sent."""
    t = now()
    done = data.setdefault("reminders_done", [])
    out = []
    for r in config.get("reminders", []):
        try:
            at = datetime.strptime(r["at"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        except ValueError:
            continue
        key = f"{r['at']}|{r['text']}"
        if key not in done and at <= t < at + timedelta(hours=12):
            out.append((key, r["text"]))
    return out


def api_document(chat_id, path, caption=None):
    """sendDocument with a multipart body (the only call that needs one)."""
    boundary = "----sagban" + str(int(time.time() * 1000))
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption
    if _is_admin_chat(chat_id):      # ҳужжатдан кейин ҳам ⊞ пастки тугмалар турсин
        fields["reply_markup"] = json.dumps({"keyboard": [[{"text": b} for b in row] for row in ADMIN_BUTTONS],
                                             "resize_keyboard": True})
    parts = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    with open(path, "rb") as f:
        content = f.read()
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{Path(path).name}\"\r\n"
                 f"Content-Type: {'application/pdf' if str(path).lower().endswith('.pdf') else 'application/json'}\r\n\r\n".encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    conn = _new_connection(60)
    try:
        conn.request("POST", f"/bot{TOKEN}/sendDocument", body,
                     {"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": str(len(body))})
        out = json.loads(conn.getresponse().read())
    finally:
        conn.close()
    if not out.get("ok"):
        raise RuntimeError(f"sendDocument: {out}")
    return out["result"]


def export_to(chat_id):
    exp = HERE / "config_export.json"
    safe = dict(config)
    safe["token"] = "***"
    save_json(exp, safe)
    api_document(chat_id, DATA_PATH, caption=f"data.json — {now():%d.%m.%Y %H:%M}")
    api_document(chat_id, exp, caption="config.json (токенсиз)")


def late_note():
    return f"\n\n⏰ Кечикиб юборилди (бот {now():%H:%M} да ишга тушди)"


def send_evening(day, manual=False, late=False):
    text, missing = build_evening(day)
    if config["photos_in_evening"]:
        text += "\n\n" + build_photos(day)
    send(config["group_id"], text + (late_note() if late else ""), thread_id=config["topic_id"])
    if manual:
        return
    data.setdefault("evening_sent", {})[day] = now().isoformat()
    save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] kechki ro'yxat yuborildi ({day}), yozmaganlar: {len(missing)}")
    unreachable = []
    for name in missing:
        sent = False
        for uid in employee_user_ids(name):          # янги аккаунтдан бошлаб; эски/ўчирилган аккаунт тўсиқ бўлмасин
            if str(uid) not in data.get("started", []):
                continue
            try:
                send(uid, config["reminder_text"])
                print(f"[{now():%H:%M:%S}] eslatma yuborildi: {name} (ID {uid})")
                sent = True
                break
            except Exception as e:
                print(f"eslatma yuborilmadi ({name}, ID {uid}): {e}")
                if "deactivated" in str(e) and len(employee_user_ids(name)) > 1:
                    config["bindings"].pop(str(uid), None)      # ўчирилган Telegram аккаунт — бириктирувдан оламиз
                    save_json(CONFIG_PATH, config)
                    print(f"[{now():%H:%M:%S}] o'chirilgan akkaunt biriktiruvdan olindi: {name} (ID {uid})")
        if not sent:
            unreachable.append(name)
    if unreachable:
        note = ("Шахсий эслатма юборилмади (ҳали ботга Start босмаган ёки танилмаган):\n"
                + "\n".join(f"- {n}" for n in unreachable)
                + "\n\nУларга айтинг: @" + BOT_USERNAME + " га кириб Start босишсин.")
        for admin in config["admins"]:
            try:
                send(admin, note)
            except Exception as e:
                print("admin xabar xato:", e)


def send_photos(day, late=False):
    thread = photo_topic_id()
    if thread is None:
        print("rasm ro'yxati yuborilmadi: «%s» mavzusi hali topilmadi" % config["photo_topic_name"])
        return
    send(config["group_id"], build_photos(day) + (late_note() if late else ""), thread_id=thread)
    data.setdefault("photos_sent", {})[day] = now().isoformat()
    save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] rasm ro'yxati yuborildi ({day})")


def send_report(day, manual=False, late=False):
    text = build_report(day)
    send(config["group_id"], text + (late_note() if late else ""), thread_id=config["topic_id"])
    if not manual:
        data["reports_sent"][day] = now().isoformat()
        save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] hisobot yuborildi ({day}{', qo‘lda' if manual else ''})")


CURRENT_UPDATE_ID = None
INSTANCE_ID = f"{os.getpid()}-{int(time.time())}"


def commit_offset():
    """Mark the update being handled as read, so a restart does not replay it."""
    if CURRENT_UPDATE_ID is not None:
        data["offset"] = max(data.get("offset", 0), CURRENT_UPDATE_ID + 1)
        save_json(DATA_PATH, data)


# ----------------------------------------------------------------- single instance

_lock_fh = None
_mutex = None


def acquire_single_instance():
    """Only one bot may run per folder: a second copy would split the updates between them.
    Windows: a named mutex (works across normal and Administrator windows). Others: flock."""
    global _lock_fh, _mutex
    if os.name == "nt":
        import ctypes
        name = "SagbanBot_" + re.sub(r"[^A-Za-z0-9]", "_", str(HERE))
        kernel32 = ctypes.windll.kernel32
        _mutex = kernel32.CreateMutexW(None, True, name)
        if not _mutex:
            return True                      # could not create: do not block the bot
        return kernel32.GetLastError() != 183   # ERROR_ALREADY_EXISTS
    import fcntl
    _lock_fh = open(HERE / "bot.lock", "a+")
    try:
        fcntl.flock(_lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


# ----------------------------------------------------------------- self-update

def _http_get(url, timeout=30):
    u = urllib.parse.urlparse(url)
    proxy = (config.get("proxy") or os.environ.get("BOT_PROXY") or os.environ.get("HTTPS_PROXY")
             or os.environ.get("https_proxy") or "").strip()
    if proxy.startswith("http"):
        pu = urllib.parse.urlparse(proxy)
        conn = http.client.HTTPSConnection(pu.hostname, pu.port, timeout=timeout)
        conn.set_tunnel(u.hostname, 443)
    else:
        conn = http.client.HTTPSConnection(u.hostname, 443, timeout=timeout)
    try:
        conn.request("GET", u.path + (("?" + u.query) if u.query else ""), headers={"User-Agent": "sagban-bot"})
        resp = conn.getresponse()
        body = resp.read()
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
        return body
    finally:
        conn.close()


def check_update(force=False, reply_to=None):
    """Download bot.py from GitHub; if it differs and passes a self-test, install it and restart."""
    if not config.get("auto_update") and not force:
        return
    me_path = Path(__file__).resolve()
    try:
        sync_extras()
    except Exception as e:
        print("sync_extras:", e)
    try:
        remote = _http_get(config["update_url"])
    except Exception as e:
        print("yangilanish tekshiruvi:", e)
        if reply_to:
            send(reply_to, f"GitHub'дан олиб бўлмади: {e}")
        return
    local = me_path.read_bytes()
    if remote == local:
        if reply_to:
            send(reply_to, f"Бот энг янги нусхада ({VERSION}).")
        return
    text = remote.decode("utf-8", errors="replace")
    m = re.search(r'^VERSION = "([^"]+)"', text, re.M)
    new_version = m.group(1) if m else "?"
    try:
        compile(text, "bot.py", "exec")
    except SyntaxError as e:
        print("yangi nusxada sintaksis xatosi:", e)
        send_admins(f"⚠️ GitHub'даги янги нусха ({new_version}) хато, ўрнатилмади: {e}")
        return
    candidate = me_path.with_name("bot_new.py")
    candidate.write_bytes(remote)
    try:
        r = subprocess.run([sys.executable, str(candidate), "--selftest"], cwd=str(HERE),
                           capture_output=True, text=True, timeout=60)
    except Exception as e:
        send_admins(f"⚠️ Янги нусха ({new_version}) синовдан ўтмади: {e}")
        return
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip()[-600:]
        send_admins(f"⚠️ Янги нусха ({new_version}) синовдан ўтмади, эскиси қолди.\n{tail}")
        return
    backup = me_path.with_name("bot.py.bak")
    backup.write_bytes(local)
    os.replace(candidate, me_path)
    data["update_pending"] = {"from": VERSION, "to": new_version, "at": now().isoformat()}
    commit_offset()
    save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] yangilanish: {VERSION} -> {new_version}, qayta ishga tushmoqda")
    send_admins(f"🔄 Бот янгиланди: {VERSION} → {new_version}. Қайта ишга тушмоқда…")
    sys.stdout.flush()
    os._exit(0)          # start.bat / systemd restarts us


def rollback_if_broken():
    """Called when startup fails right after an update: put the previous bot.py back."""
    pending = data.get("update_pending")
    backup = Path(__file__).resolve().with_name("bot.py.bak")
    if not pending or not backup.exists():
        return False
    os.replace(backup, Path(__file__).resolve())
    data.pop("update_pending", None)
    save_json(DATA_PATH, data)
    try:
        send_admins(f"⚠️ Янги нусха ({pending.get('to')}) ишга тушмади, эскисига ({pending.get('from')}) қайтарилди.")
    except Exception:
        pass
    return True


def _minutes(hhmm):
    hh, mm = (int(x) for x in hhmm.split(":"))
    return hh * 60 + mm


def scheduler():
    """Send the daily lists (late the same day if the bot was off at the set time), heartbeats,
    reminders, the monthly table, and check GitHub for a new bot.py."""
    backlog_drained.wait()           # first read everything that arrived while the bot was off
    last_update_check = 0.0
    while True:
        try:
            t = now()
            if time.time() - last_update_check > config.get("update_check_minutes", 10) * 60:
                last_update_check = time.time()
                with lock:
                    check_update()
            day = today_key(t)
            m = t.hour * 60 + t.minute
            rt, et = _minutes(config["report_time"]), _minutes(config["evening_time"])
            for hb in config["heartbeat_times"]:
                hm = _minutes(hb)
                if hm <= m < hm + 60 and f"{day} {hb}" not in data.setdefault("heartbeat_sent", {}):
                    with lock:
                        send_heartbeat(hb)
            for key, text in due_reminders():
                with lock:
                    send_admins("⏰ " + text)
                    data["reminders_done"].append(key)
                    save_json(DATA_PATH, data)
            if t.day == 1 and _minutes(config["monthly_time"]) <= m < _minutes(config["monthly_time"]) + 60 \
                    and data.setdefault("monthly_sent", {}).get(f"{t.year}-{t.month:02d}") is None:
                prev = t.replace(day=1) - timedelta(days=1)
                with lock:
                    for admin in config["admins"]:
                        try:
                            send_monthly(admin, prev.year, prev.month)
                        except Exception as e:
                            print("oylik PDF xato:", e)
                    data["monthly_sent"][f"{t.year}-{t.month:02d}"] = now().isoformat()
                    save_json(DATA_PATH, data)
            if not is_off_day(day):
                if rt <= m < et and day not in data["reports_sent"]:
                    with lock:
                        send_report(day, late=m >= rt + 5)
                if m >= et and day not in data.setdefault("evening_sent", {}):
                    with lock:
                        send_evening(day, late=m >= et + 5)
                pt = _minutes(config["photo_report_time"])
                if m >= pt and day > (config.get("photo_report_pause_until") or "") \
                        and day not in data.setdefault("photos_sent", {}) and photo_topic_id() is not None:
                    with lock:
                        send_photos(day, late=m >= pt + 5)
        except Exception as e:  # keep running whatever happens
            print("scheduler xato:", e)
        time.sleep(20)


# ----------------------------------------------------------------- handlers

def record_video(msg):
    user = msg.get("from") or {}
    if user.get("is_bot"):
        return
    name = match_employee(user)
    if not name:
        print(f"[{now():%H:%M:%S}] noma'lum foydalanuvchi video tashladi: {display_name(user)} ({user.get('id')})")
        remember_unknown(user, "video", msg)
        notify_unknown(user, msg)
        return
    t = datetime.fromtimestamp(msg["date"], TZ)
    day = today_key(t)
    videos = data["videos"].setdefault(day, {})
    if name in videos:          # only the first video of the day counts
        return
    videos[name] = {"name": name, "time": t.strftime("%H:%M:%S"),
                    "user_id": user["id"], "message_id": msg["message_id"]}
    save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] {name} — {videos[name]['time']}")


_HOMOGLYPHS = str.maketrans("abcehkmoptxyëé", "авсенкмортхуее")   # Latin look-alikes -> Cyrillic


def fold(text):
    """Lowercase, strip accents (ё -> е, ë -> e), map Latin look-alike letters to Cyrillic."""
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return t.translate(_HOMOGLYPHS)


def has_report_keyword(text):
    """True if the text contains a report keyword, or a word spelled close to one (атчет, очет, otchot...)."""
    keywords = config.get("report_keywords") or []
    if not keywords:
        return len(text.strip()) >= config["report_min_chars"]
    f = fold(text)
    folded = [fold(k) for k in keywords]
    if any(k in f for k in folded):
        return True
    for word in re.findall(r"[^\W\d_]+", f):
        if len(word) >= 4 and any(similar(word, k) >= 0.75 for k in folded):
            return True
    return False


def remember_text(user, msg, text):
    """Keep today's last text messages per user (for /nega)."""
    t = datetime.fromtimestamp(msg.get("edit_date") or msg["date"], TZ)
    bucket = data.setdefault("seen_text", {}).setdefault(today_key(t), {}).setdefault(str(user["id"]), [])
    bucket.append({"time": t.strftime("%H:%M:%S"), "thread": msg.get("message_thread_id"),
                   "edited": bool(msg.get("edit_date")), "text": text[:60]})
    del bucket[:-10]
    for d in [d for d in data["seen_text"] if d < (now() - timedelta(days=3)).strftime("%Y-%m-%d")]:
        data["seen_text"].pop(d, None)


def record_text_report(msg):
    user = msg.get("from") or {}
    if user.get("is_bot"):
        return
    text = (msg.get("text") or msg.get("caption") or "").strip()
    remember_text(user, msg, text)
    if not has_report_keyword(text):
        return
    name = match_employee(user)
    if not name:
        remember_unknown(user, "report", msg)
        return
    t = datetime.fromtimestamp(msg.get("edit_date") or msg["date"], TZ)
    day = today_key(t)
    reports = data.setdefault("reports", {}).setdefault(day, {})
    if name in reports:
        return
    reports[name] = {"time": t.strftime("%H:%M:%S"), "message_id": msg["message_id"]}
    save_json(DATA_PATH, data)
    print(f"[{now():%H:%M:%S}] kunlik hisobot: {name} — {reports[name]['time']}")


def remember_unknown(user, kind, msg):
    t = datetime.fromtimestamp(msg["date"], TZ)
    ev = data.setdefault("unknown_events", {}).setdefault(str(user["id"]), [])
    ev.append({"kind": kind, "day": today_key(t), "time": t.strftime("%H:%M:%S"), "message_id": msg["message_id"]})
    del ev[:-30]
    save_json(DATA_PATH, data)


def apply_binding(uid, name):
    """Bind a Telegram user to an employee and replay what they posted while unknown."""
    config["bindings"][str(uid)] = name
    save_json(CONFIG_PATH, config)
    for ev in data.get("unknown_events", {}).pop(str(uid), []):
        if ev["kind"] == "video":
            bucket = data["videos"].setdefault(ev["day"], {})
            if name not in bucket or ev["time"] < bucket[name]["time"]:
                bucket[name] = {"name": name, "time": ev["time"], "user_id": int(uid), "message_id": ev["message_id"]}
        else:
            bucket = data.setdefault("reports", {}).setdefault(ev["day"], {})
            if name not in bucket or ev["time"] < bucket[name]["time"]:
                bucket[name] = {"time": ev["time"], "message_id": ev["message_id"]}
    save_json(DATA_PATH, data)


def bind_keyboard(uid):
    rows, row = [], []
    for i, e in enumerate(config["employees"], 1):
        row.append({"text": f"{i}. {e}", "callback_data": f"bind:{uid}:{i}"})
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([{"text": "❌ Рўйхатда йўқ", "callback_data": f"bindno:{uid}"}])
    return rows


def notify_unknown(user, msg):
    """Tell the admins (privately, once a day per user) about a video from someone not in the list."""
    if str(user["id"]) in data.get("ignored_users", []):
        return
    key = f"{today_key()}:{user['id']}"
    seen = data.setdefault("unknown_notified", [])
    if key in seen:
        return
    seen.append(key)
    save_json(DATA_PATH, data)
    link = f"https://t.me/c/{str(config['group_id'])[4:]}/{msg['message_id']}"
    text = (f"«{display_name(user)}» (ID {user['id']}) видео ташлади, лекин рўйхатдан танимадим.\n"
            f"Хабар: {link}\n\nБу ким? Тугмани босинг:")
    for admin in config["admins"]:
        try:
            send(admin, text, keyboard=bind_keyboard(user["id"]))
        except Exception as e:
            print("admin xabar xato:", e)


def resolve_employee(arg):
    """'5' -> 5th employee; otherwise exact or fuzzy name."""
    arg = arg.strip()
    if arg.isdigit() and 1 <= int(arg) <= len(config["employees"]):
        return config["employees"][int(arg) - 1]
    if arg in config["employees"]:
        return arg
    scored = sorted(((similar(norm(arg), norm(e)), e) for e in config["employees"]), reverse=True)
    return scored[0][1] if scored and scored[0][0] >= 0.8 else None


def handle_command(msg, cmd, arg):
    user = msg.get("from") or {}
    chat_id = msg["chat"]["id"]
    thread = msg.get("message_thread_id")
    if not is_admin(user):
        if msg["chat"]["type"] == "private":
            if cmd == "start":
                started = data.setdefault("started", [])
                if str(user["id"]) not in started:
                    started.append(str(user["id"]))
                    save_json(DATA_PATH, data)
                name = match_employee(user)
                if name or not shop_on():        # ходимга одатдаги салом; бегона мижозга — фақат дўкон
                    send(chat_id, f"Салом{', ' + name if name else ''}! Эслатмаларни энди шу ерда оласиз. (ID: {user['id']})")
            try:
                shop_greet(chat_id)
            except Exception as e:
                print("do'kon:", e)
        return
    private = msg["chat"]["type"] == "private"
    if cmd == "ping":
        send(chat_id, f"Бот ишлаяпти ✅ (нусха {VERSION})\nБот вақти: {now():%H:%M:%S} (Тошкент)", thread_id=thread,
             buttons=ADMIN_BUTTONS if private else None)
    elif cmd == "nega":
        name = resolve_employee(arg) if arg.strip() else None
        if not name:
            send(chat_id, "Ёзинг: /nega 8  ёки  /nega Исм", thread_id=thread)
            return
        day = today_key()
        uid = employee_user_id(name)
        lines = [f"{name} — {day}"]
        if uid is None:
            lines.append("⚠️ Бу ходим ҳали бирорта Telegram аккаунтга бириктирилмаган, шунинг учун хабарлари саналмайди.")
        else:
            lines.append(f"Аккаунт ID: {uid}")
            rep = data.get("reports", {}).get(day, {}).get(name)
            lines.append(f"Ҳисобот: {'✅ ' + rep['time'] if rep else '❌ саналмаган'}")
            vid = data["videos"].get(day, {}).get(name)
            lines.append(f"Видео: {'✅ ' + vid['time'] if vid else '❌ йўқ'}")
            seen = data.get("seen_text", {}).get(day, {}).get(str(uid), [])
            if not seen:
                lines.append("Бугун бу аккаунтдан «Кунлик режа» га матнли хабар келмаган (ёки бот ўша пайт ўчиқ эди).")
            else:
                lines.append("Бугунги матнли хабарлари:")
                for m_ in seen:
                    ok = has_report_keyword(m_["text"])
                    where = "" if m_["thread"] == config["topic_id"] else " [бошқа мавзу]"
                    lines.append(f"- {m_['time']}{' (таҳрир)' if m_['edited'] else ''}{where} {'✅' if ok else '❌ сўз йўқ'}: {m_['text']}")
            lines.append("\nҚоида: хабарда «отчёт» (отчет/otchet/ҳисобот/hisobot) сўзи бўлиши ва 22:00 гача «Кунлик режа» га ёзилиши керак.")
        send(chat_id, "\n".join(lines), thread_id=thread)
    elif cmd == "qayta":
        commit_offset()
        send(chat_id, "Қайта ишга тушмоқда… 15 сониядан кейин /ping ёзиб текширинг.", thread_id=thread)
        print(f"[{now():%H:%M:%S}] admin buyrug'i bilan qayta ishga tushmoqda")
        sys.stdout.flush()
        os._exit(0)          # start.bat / systemd starts us again
    elif cmd == "yangila":
        send(chat_id, "GitHub текширилмоқда…", thread_id=thread)
        check_update(force=True, reply_to=chat_id)
    elif cmd == "menyu":
        send(chat_id, "Тугмалар пастда 👇 Тўлиқ рўйхат — чап пастдаги «Меню» тугмасида.", buttons=ADMIN_BUTTONS)
    elif cmd == "mavzu":
        if chat_id != config["group_id"]:
            send(chat_id, "Бу буйруқни гуруҳдаги «Кунлик режа» мавзусида ёзинг.", thread_id=thread)
            return
        config["topic_id"] = thread
        save_json(CONFIG_PATH, config)
        send(chat_id, f"Бу мавзу «Кунлик режа» сифатида сақланди (ID {thread}).", thread_id=thread)
    elif cmd == "hisobot":
        day = arg.strip() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg.strip()) else today_key()
        send(chat_id, build_report(day), thread_id=thread)
    elif cmd == "dam":
        days = re.findall(r"\d{4}-\d{2}-\d{2}", arg) or [today_key()]
        for d in days:
            if d not in config["holidays"]:
                config["holidays"].append(d)
        config["holidays"].sort()
        save_json(CONFIG_PATH, config)
        send(chat_id, "Дам кунлари деб белгиланди: " + ", ".join(days) + "\nБу кунларда рўйхатлар чиқмайди.", thread_id=thread)
    elif cmd == "dam_ochir":
        days = re.findall(r"\d{4}-\d{2}-\d{2}", arg)
        config["holidays"] = [d for d in config["holidays"] if d not in days]
        save_json(CONFIG_PATH, config)
        send(chat_id, "Ўчирилди: " + (", ".join(days) or "ҳеч нарса"), thread_id=thread)
    elif cmd == "damlar":
        send(chat_id, "Дам кунлари:\n" + ("\n".join(f"- {d}" for d in config["holidays"]) or "йўқ (фақат якшанба)"), thread_id=thread)
    elif cmd == "eslat":
        m_ = re.match(r"(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2})\s+(.+)", arg.strip(), re.S)
        if not m_:
            send(chat_id, "Ёзинг: /eslat 2026-11-01 10:00 Матн", thread_id=thread)
        else:
            hh, mm = m_.group(2).split(":")
            config.setdefault("reminders", []).append({"at": f"{m_.group(1)} {int(hh):02d}:{mm}", "text": m_.group(3).strip()})
            save_json(CONFIG_PATH, config)
            send(chat_id, f"Эслатма қўйилди: {m_.group(1)} {int(hh):02d}:{mm}", thread_id=thread)
    elif cmd == "eslatmalar":
        done = set(data.get("reminders_done", []))
        items = [r for r in config.get("reminders", []) if f"{r['at']}|{r['text']}" not in done]
        send(chat_id, "Кутилаётган эслатмалар:\n" + ("\n".join(f"- {r['at']} — {r['text']}" for r in items) or "йўқ"), thread_id=thread)
    elif cmd == "oylik":
        m_ = re.fullmatch(r"(\d{4})-(\d{2})", arg.strip())
        y, mo = (int(m_.group(1)), int(m_.group(2))) if m_ else (now().year, now().month)
        send_monthly(chat_id, y, mo, thread_id=thread, pick=private and not m_)
    elif cmd == "eksport":
        export_to(chat_id)
    elif cmd == "admin_qosh":
        if arg.strip().isdigit():
            uid = int(arg.strip())
            if uid not in config["admins"]:
                config["admins"].append(uid)
                save_json(CONFIG_PATH, config)
                setup_commands()
            send(chat_id, f"Админ қўшилди: {uid}", thread_id=thread)
        else:
            send(chat_id, "Ёзинг: /admin_qosh 123456789 (одамнинг Telegram ID си; у ботга /start ёзса ID сини /adminlar да кўрасиз)", thread_id=thread)
    elif cmd == "adminlar":
        started = data.get("started", [])
        send(chat_id, "Админлар: " + ", ".join(str(a) for a in config["admins"]) +
             "\nБотга Start босган ID лар: " + (", ".join(started) or "йўқ"), thread_id=thread)
    elif cmd == "mavzular":
        topics = data.get("topics", {})
        lines = ["Бот кўрган мавзулар:"] + [f"- {n} (ID {t})" for t, n in topics.items()] or ["ҳали йўқ"]
        lines.append(f"\nКунлик режа: {config['topic_id']}\nДўконлар расми: {photo_topic_id() or 'ҳали топилмади'}")
        send(chat_id, "\n".join(lines), thread_id=thread)
    elif cmd == "rasmlar":
        day = arg.strip() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg.strip()) else today_key()
        send(chat_id, build_photos(day), thread_id=thread)
    elif cmd == "kechki":
        send(chat_id, build_evening(today_key())[0], thread_id=thread)
    elif cmd in ("kunlar", "sanalar", "kalendar"):
        t = now()
        send(chat_id, calendar_text(t.year, t.month), thread_id=thread, keyboard=calendar_keyboard(t.year, t.month))
    elif cmd == "biriktir":
        target = (msg.get("reply_to_message") or {}).get("from")
        parts = arg.split(None, 1)
        if target is None and len(parts) == 2 and parts[0].isdigit() and len(parts[0]) >= 6:
            target = {"id": int(parts[0]), "first_name": f"ID {parts[0]}"}
            arg = parts[1]
        if not target or not arg.strip():
            send(chat_id, "Икки йўл бор:\n1) гуруҳда ходимнинг хабарига reply қилиб: /biriktir 5\n"
                          "2) шахсий чатда ID билан: /biriktir 8115418950 5\n(ID ни бот танимаган одам ҳақидаги хабарида ёзади)",
                 thread_id=thread)
            return
        name = resolve_employee(arg)
        if not name:
            send(chat_id, "Бундай исм рўйхатда йўқ. /xodimlar билан рўйхатни кўринг.", thread_id=thread)
            return
        apply_binding(target["id"], name)
        send(chat_id, f"{display_name(target)} → {name} бириктирилди.", thread_id=thread)
    elif cmd == "qosh":
        name = arg.strip()
        if not name:
            send(chat_id, "Ёзинг: /qosh Исм Фамилия", thread_id=thread)
        elif name in config["employees"]:
            send(chat_id, f"{name} аллақачон рўйхатда.", thread_id=thread)
        else:
            config["employees"].append(name)
            save_json(CONFIG_PATH, config)
            send(chat_id, f"Қўшилди: {name} (рўйхатда {len(config['employees'])}-чи).", thread_id=thread)
    elif cmd in ("dokon", "buyurtmalar", "narx"):
        if not shop_on():
            send(chat_id, "Дўкон ҳозир ишламаяпти (Sales Radar веб-сервери жавоб бермаяпти ёки дўкон созланмаган).", thread_id=thread)
        elif cmd == "dokon":
            if private:
                send(chat_id, "🛒 Sagban Fergana — онлайн дўкон", keyboard=_shop_button())
            else:
                send(chat_id, "Дўкон тугмаси фақат бот билан шахсий чатда ишлайди.", thread_id=thread)
        else:
            r = shop_local("orders" if cmd == "buyurtmalar" else "narx")
            send(chat_id, (r or {}).get("text") or "Дўкондан жавоб келмади.", thread_id=thread)
    elif cmd == "ochir":
        name = resolve_employee(arg) if arg.strip() else None
        if not name:
            send(chat_id, "Ёзинг: /ochir 5  ёки  /ochir Исм", thread_id=thread)
        else:
            config["employees"].remove(name)
            config["bindings"] = {k: v for k, v in config["bindings"].items() if v != name}
            save_json(CONFIG_PATH, config)
            send(chat_id, f"Ўчирилди: {name}.", thread_id=thread)
    elif cmd == "yoz":
        # /yoz <хабар линки> <матн>   -> reply under that message;   /yoz <матн> -> to «Кунлик режа»
        m_ = re.match(r"(?:https?://)?t\.me/c/(\d+)/(?:(\d+)/)?(\d+)\s*(.*)$", arg.strip(), re.S)
        if m_:
            target_chat = int("-100" + m_.group(1))
            topic = int(m_.group(2)) if m_.group(2) else None
            reply_to = int(m_.group(3))
            text = m_.group(4).strip()
        else:
            target_chat, topic, reply_to, text = config["group_id"], config["topic_id"], None, arg.strip()
        if not text:
            send(chat_id, "Ёзинг:\n/yoz https://t.me/c/2318997025/994/71022\nМатн (бир неча қатор бўлса ҳам бўлади)", thread_id=thread)
            return
        try:
            send(target_chat, text, thread_id=topic, reply_to=reply_to)
            send(chat_id, "Гуруҳга ёзилди ✅", thread_id=thread)
        except Exception as e:
            send(chat_id, f"Ёзилмади: {e}", thread_id=thread)
    elif cmd in ("yozdi", "keldi"):
        # /yozdi 5 [2026-10-27]      /keldi 5 08:40 [2026-10-27]
        m_ = re.match(r"(.+?)(?:\s+(\d{1,2}:\d{2}))?(?:\s+(\d{4}-\d{2}-\d{2}))?\s*$", arg.strip())
        name = resolve_employee(m_.group(1)) if m_ and m_.group(1) else None
        if not name or (cmd == "keldi" and not m_.group(2)):
            send(chat_id, "Ёзинг: /yozdi 5  ёки  /keldi 5 08:40  (охирига сана қўшса бўлади: 2026-10-27)", thread_id=thread)
            return
        day = m_.group(3) or today_key()
        if cmd == "yozdi":
            hhmm = m_.group(2) or "21:00"
            data.setdefault("reports", {}).setdefault(day, {})[name] = {"time": f"{int(hhmm.split(':')[0]):02d}:{hhmm.split(':')[1]}:00", "message_id": 0, "manual": True}
            save_json(DATA_PATH, data)
            send(chat_id, f"{day}: {name} — ҳисобот ёзган деб белгиланди.", thread_id=thread)
        else:
            hh, mm = m_.group(2).split(":")
            data["videos"].setdefault(day, {})[name] = {"name": name, "time": f"{int(hh):02d}:{mm}:00", "user_id": 0, "message_id": 0, "manual": True}
            save_json(DATA_PATH, data)
            send(chat_id, f"{day}: {name} — {int(hh):02d}:{mm} да келган деб белгиланди.", thread_id=thread)
    elif cmd == "nom":
        # /nom 8 Янги Исм  — rename an employee everywhere (list, bindings, history)
        m_ = re.match(r"(\S+)\s+(.+)$", arg.strip(), re.S)
        old_name = resolve_employee(m_.group(1)) if m_ else None
        if not old_name:
            send(chat_id, "Ёзинг: /nom 8 Янги Исм  (8 — рўйхатдаги рақами)", thread_id=thread)
            return
        new_name = m_.group(2).strip()
        if new_name in config["employees"]:
            send(chat_id, f"«{new_name}» аллақачон рўйхатда.", thread_id=thread)
            return
        config["employees"] = [new_name if e == old_name else e for e in config["employees"]]
        config["bindings"] = {k: (new_name if v == old_name else v) for k, v in config["bindings"].items()}
        save_json(CONFIG_PATH, config)
        for part in ("videos", "reports", "photos"):
            for day, bucket in data.get(part, {}).items():
                if old_name in bucket:
                    rec = bucket.pop(old_name)
                    if isinstance(rec, dict) and rec.get("name") == old_name:
                        rec["name"] = new_name
                    bucket[new_name] = rec
        save_json(DATA_PATH, data)
        send(chat_id, f"Ўзгартирилди: {old_name} → {new_name}. Тарихи ва бириктирилган аккаунти сақланди.", thread_id=thread)
    elif cmd == "xodimlar":
        bound = {v: k for k, v in config["bindings"].items()}
        lines = ["Ходимлар рўйхати:"]
        for i, e in enumerate(config["employees"], 1):
            st = "📩" if e in bound and bound[e] in data.get("started", []) else ""
            lines.append(f"{i}. {e} {'✅' if e in bound else '⚠️ ҳали танилмаган'} {st}".rstrip())
        lines.append("\n✅ танилган, 📩 ботга Start босган (шахсий эслатма олади)")
        send(chat_id, "\n".join(lines), thread_id=thread)
    elif cmd in ("start", "help", "yordam"):
        if private:
            send(chat_id, "Тугмалар пастда 👇 (микрофон ёнидаги ⊞ белгиси). Қуйидагилар ёзиб юборилади — ёнига рақам ёки исм керак:\n"
                          "/qosh Исм — ходим қўшиш\n/ochir 5 — ходимни ўчириш\n/nom 5 Янги Исм — исмини ўзгартириш\n"
                          "/biriktir ID 5 — аккаунтни ходимга бириктириш\n/yoz <линк> Матн — гуруҳга бот номидан ёзиш\n"
                          "/yozdi 5 — ҳисобот ёзган деб белгилаш\n/keldi 5 08:40 — келган деб белгилаш\n/dam 2026-11-01 — дам куни\n"
                          "/eslat 2026-11-01 10:00 Матн — эслатма\n/nega 8 — нега саналмади\n/oylik 2026-11 — ўша ойнинг давомати (PDF)\n"
                          "/qayta — ботни қайта ишга тушириш", buttons=ADMIN_BUTTONS)
            return
        send(chat_id, "Буйруқлар:\n/hisobot — бугунги рўйхат\n/kunlar — ойнинг кунлари, кунни танлаб ўша куннинг рўйхатини кўриш\n/kechki — бугун кунлик ҳисобот ёзмаганлар\n/rasmlar — бугун ким нечта расм ташлади\n/mavzu — шу мавзуни «Кунлик режа» қилиб белгилаш\n"
                      "/biriktir Исм — (хабарга reply қилиб) ходимни бириктириш\n/xodimlar — ходимлар рўйхати\n/qosh Исм — ходим қўшиш\n/ochir 5 — ходимни ўчириш\n/yoz <линк> Матн — гуруҳга ўша хабар тагига бот номидан ёзиш\n/yozdi 5 — ходим бугун ҳисобот ёзган деб белгилаш\n/keldi 5 08:40 — ходим келган деб белгилаш\n/dam 2026-11-01 — дам куни\n/eslat 2026-11-01 10:00 Матн — эслатма\n/oylik — ойлик ҳисобот\n/eksport — маълумотларни файл қилиб олиш\n/ping — бот ишлаяптими",
             thread_id=thread)


def handle_callback(cq):
    user = cq.get("from") or {}
    cq_id = cq["id"]
    msg = cq.get("message") or {}
    if not is_admin(user):
        api("answerCallbackQuery", callback_query_id=cq_id, text="Бу тугма фақат админ учун.")
        return
    payload = cq.get("data") or ""
    chat_id, mid = msg["chat"]["id"], msg["message_id"]
    try:
        if payload.startswith("day:"):
            day = payload[4:]
            y, m, _ = (int(x) for x in day.split("-"))
            edit(chat_id, mid, day_report(day),
                 keyboard=[[{"text": "◀ " + MONTHS[m - 1], "callback_data": f"month:{y:04d}-{m:02d}"}]])
        elif payload.startswith("bind:"):
            _, uid, idx = payload.split(":")
            name = config["employees"][int(idx) - 1]
            apply_binding(uid, name)
            edit(chat_id, mid, f"✅ ID {uid} → {name} бириктирилди. Бугунги видеоси/ҳисоботи ҳисобга олинди.")
        elif payload.startswith("bindno:"):
            uid = payload.split(":")[1]
            data.get("unknown_events", {}).pop(uid, None)
            data.setdefault("ignored_users", [])
            if uid not in data["ignored_users"]:
                data["ignored_users"].append(uid)
            save_json(DATA_PATH, data)
            edit(chat_id, mid, f"ID {uid} рўйхатда йўқ деб белгиланди, бошқа сўрамайман.")
        elif payload.startswith("oy:"):
            y, m = (int(x) for x in payload[3:].split("-"))
            api("answerCallbackQuery", callback_query_id=cq_id, text="PDF тайёрланяпти…")
            send_monthly(chat_id, y, m)
            return
        elif payload.startswith("month:"):
            y, m = (int(x) for x in payload[6:].split("-"))
            edit(chat_id, mid, calendar_text(y, m), keyboard=calendar_keyboard(y, m))
    except RuntimeError as e:
        if "not modified" not in str(e):
            raise
    api("answerCallbackQuery", callback_query_id=cq_id)


def handle_update(upd):
    if "callback_query" in upd:
        handle_callback(upd["callback_query"])
        return
    msg = upd.get("message")
    if not msg and upd.get("edited_message"):
        em = upd["edited_message"]
        if em.get("chat", {}).get("id") == config["group_id"] and in_report_topic(em) and (em.get("text") or em.get("caption")):
            record_text_report(em)        # a report added by editing still counts (at the edit time)
        return
    if not msg:
        return
    text = msg.get("text") or ""
    is_private = msg.get("chat", {}).get("type") == "private"
    if is_private and msg.get("contact"):          # Mini App'даги «📱 Telegram» тугмаси — мижоз ўз рақамини юборди
        ct, frm = msg["contact"], msg.get("from") or {}
        if ct.get("phone_number") and ct.get("user_id") == frm.get("id") and shop_on():
            shop_local("contact", uid=frm["id"], phone=str(ct["phone_number"]))
        return
    if text in TITLE2CMD and msg.get("chat", {}).get("type") == "private":
        handle_command(msg, TITLE2CMD[text], "")
        return
    m = re.match(r"^/([A-Za-z_]+)(?:@\w+)?(?:\s+(.*))?$", text, re.S)
    if m:
        handle_command(msg, m.group(1).lower(), m.group(2) or "")
        return
    if is_private and not is_admin(msg.get("from")):   # бегона одам ёки ходим шахсий чатда ёзди — дўкон тугмаси
        try:
            shop_greet(msg["chat"]["id"])
        except Exception as e:
            print("do'kon:", e)
        return
    if msg["chat"]["id"] != config["group_id"]:
        return
    learn_topic(msg)
    if is_photo(msg) and msg.get("message_thread_id") == photo_topic_id():
        record_photo(msg)
    if in_report_topic(msg):
        if is_video(msg):
            record_video(msg)
        if msg.get("text") or msg.get("caption"):
            record_text_report(msg)


# ----------------------------------------------------------------- main

BOT_USERNAME = "sagban_yr_bot"


def main():
    global BOT_USERNAME, CURRENT_UPDATE_ID
    print(f"\n===== {now():%Y-%m-%d %H:%M:%S} ishga tushmoqda =====")
    me = api("getMe")
    BOT_USERNAME = me["username"]
    print(f"Bot ishga tushdi: @{me['username']}  (guruh {config['group_id']}, mavzu {config['topic_id']}, rasm mavzusi {photo_topic_id()}, "
          f"ertalab {config['report_time']}, kechki {config['evening_time']}, bot vaqti {now():%H:%M})")
    api("deleteWebhook")
    setup_commands()
    data["owner"] = INSTANCE_ID          # the latest started copy owns this folder
    if data.pop("update_pending", None):
        print("yangi nusxa muvaffaqiyatli ishga tushdi:", VERSION)
    save_json(DATA_PATH, data)
    backlog_drained.clear()
    threading.Thread(target=scheduler, daemon=True).start()
    threading.Thread(target=_startup_extras, daemon=True).start()   # sagban_style.py, шрифтлар, PDF дастури
    offset = data.get("offset", 0)
    while True:
        try:
            updates = api("getUpdates", http_timeout=35, retries=1, offset=offset, timeout=25, limit=100)
        except Exception as e:
            msg = str(e)
            if "409" in msg or "Conflict" in msg:
                print("DIQQAT: bot boshqa joyda ham ishlayapti (ikkita nusxa?). Faqat bittasini qoldiring.")
                try:
                    owner = load_json(DATA_PATH, {}).get("owner")
                except Exception:
                    owner = None
                if owner and owner != INSTANCE_ID:
                    print("Bu papkada yangiroq nusxa ishlayapti, bu nusxa to'xtaydi.")
                    sys.stdout.flush()
                    time.sleep(300)      # keep start.bat from relaunching us every 10 s
                    os._exit(0)
                last = data.get("conflict_warned", "")
                if last < (now() - timedelta(hours=6)).isoformat():
                    data["conflict_warned"] = now().isoformat()
                    save_json(DATA_PATH, data)
                    send_admins("⚠️ Бот икки жойда бир вақтда ишлаяпти (иккита нусха). Рўйхатлар нотўғри чиқади. "
                                "Компьютерни қайта юкланг ёки stop.bat ни администратор сифатида ишга туширинг.")
            else:
                print("getUpdates xato:", msg)
            time.sleep(3)
            continue
        if len(updates) < 100 and not backlog_drained.is_set():
            backlog_drained.set()
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                with lock:
                    CURRENT_UPDATE_ID = upd["update_id"]
                    handle_update(upd)
            except Exception as e:
                print("update xato:", repr(e))
                traceback.print_exc()
            finally:
                CURRENT_UPDATE_ID = None
                data["offset"] = offset
            save_json(DATA_PATH, data)


if __name__ == "__main__":
    if "--selftest" in sys.argv:          # the whole module imported and config loaded: good enough
        print("selftest ok", VERSION)
        sys.exit(0)
    while not acquire_single_instance():
        print("Boshqa nusxa allaqachon ishlayapti (bot.lock band). 60 soniyadan keyin qayta tekshiraman.")
        time.sleep(60)
    failures = 0
    while True:
        try:
            main()
        except KeyboardInterrupt:
            break
        except Exception:
            traceback.print_exc()
            failures += 1
            if failures >= 3 and data.get("update_pending") and rollback_if_broken():
                print("eski nusxaga qaytarildi, qayta ishga tushmoqda")
                sys.stdout.flush()
                os._exit(0)
            print("Bot xatoga uchradi, 5 soniyadan keyin davom etadi...")
            time.sleep(5)
