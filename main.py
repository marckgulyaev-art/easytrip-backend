import os, json, hmac, hashlib, time, sqlite3, logging, asyncio, re, secrets
from urllib.parse import parse_qsl
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Request as FastAPIRequest
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

logger = logging.getLogger("easytrip.telegram_auth")
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DATABASE_PATH", "easytrip.db")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "https://marckgulyaev-art.github.io").split(",")
TRAVELPAYOUTS_TOKEN = os.getenv("TRAVELPAYOUTS_TOKEN", "").strip()
TRAVELPAYOUTS_MARKER = os.getenv("TRAVELPAYOUTS_MARKER", "").strip()
TRAVELPAYOUTS_TRS = os.getenv("TRAVELPAYOUTS_TRS", "").strip()
PASSPORT_REVIEW_TOKEN = os.getenv("PASSPORT_REVIEW_TOKEN", "").strip()
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
TELEGRAM_WEBHOOK_SETUP_TOKEN = os.getenv("TELEGRAM_WEBHOOK_SETUP_TOKEN", "").strip()
TELEGRAM_WEBHOOK_URL = os.getenv("TELEGRAM_WEBHOOK_URL", "").strip()
TELEGRAM_BOT_USERNAME = os.getenv("TELEGRAM_BOT_USERNAME", "TravelloXBot").strip().lstrip("@")
EASYTRIP_SUPPORT_CHAT_ID = os.getenv("EASYTRIP_SUPPORT_CHAT_ID", "").strip()
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://marckgulyaev-art.github.io/easytrip-miniapp/").strip()
app = FastAPI(title="EasyTrip API", version="0.3.0")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in ALLOWED_ORIGINS if x.strip()], allow_credentials=False, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-Telegram-Init-Data"])

def db():
    parent = os.path.dirname(DB_PATH)
    if parent:
        os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS users(telegram_id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, username TEXT, xp INTEGER NOT NULL DEFAULT 0, trips INTEGER NOT NULL DEFAULT 0, mission INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS visited_countries(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, country TEXT NOT NULL, added_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,country))")
        con.execute("CREATE TABLE IF NOT EXISTS favorites(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, destination TEXT NOT NULL, description TEXT DEFAULT '', emoji TEXT DEFAULT '❤️', created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,destination))")
        con.execute("CREATE TABLE IF NOT EXISTS stamps(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, stamp TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,stamp))")
        con.execute("CREATE TABLE IF NOT EXISTS passport_trips(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, country TEXT NOT NULL, city TEXT DEFAULT '', start_date TEXT, end_date TEXT, trip_type TEXT NOT NULL DEFAULT 'history', status TEXT NOT NULL DEFAULT 'unverified', source TEXT NOT NULL DEFAULT 'manual', notes TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS passport_evidence(id INTEGER PRIMARY KEY AUTOINCREMENT, trip_id INTEGER NOT NULL, telegram_id INTEGER NOT NULL, evidence_type TEXT NOT NULL, evidence_value TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        evidence_columns = {row[1] for row in con.execute("PRAGMA table_info(passport_evidence)").fetchall()}
        if "last_notification_sent_at" not in evidence_columns:
            con.execute("ALTER TABLE passport_evidence ADD COLUMN last_notification_sent_at TEXT")
        con.execute("CREATE TABLE IF NOT EXISTS passport_rewards(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, reward_key TEXT NOT NULL, reward_type TEXT NOT NULL, reward_name TEXT NOT NULL, xp INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,reward_key))")
        con.execute("CREATE TABLE IF NOT EXISTS passport_xp_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, event_key TEXT NOT NULL, amount INTEGER NOT NULL, reason TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,event_key))")
        con.execute("CREATE TABLE IF NOT EXISTS bot_users(chat_id INTEGER PRIMARY KEY, first_name TEXT DEFAULT '', username TEXT DEFAULT '', started_at TEXT DEFAULT CURRENT_TIMESTAMP, last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS bot_referrals(invited_id INTEGER PRIMARY KEY, inviter_id INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS gamification_events(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, event_key TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL DEFAULT '', xp INTEGER NOT NULL DEFAULT 0, coins INTEGER NOT NULL DEFAULT 0, period_day TEXT NOT NULL, period_week TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,event_key))")
        con.execute("CREATE INDEX IF NOT EXISTS idx_game_events_user_day ON gamification_events(telegram_id,period_day,action)")
        con.execute("CREATE TABLE IF NOT EXISTS user_wallets(telegram_id INTEGER PRIMARY KEY, coins INTEGER NOT NULL DEFAULT 0)")
        con.execute("CREATE TABLE IF NOT EXISTS support_tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, category TEXT NOT NULL, message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', support_chat_message_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP, answered_at TEXT)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_user ON support_tickets(telegram_id, id DESC)")
        con.execute("CREATE TABLE IF NOT EXISTS support_ticket_replies(id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, telegram_id INTEGER NOT NULL, message TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'operator', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_support_replies_ticket ON support_ticket_replies(ticket_id, id)")
        # Map every message posted to the support group (ticket + customer follow-ups)
        # back to its ticket, so operators can reply to any turn in the conversation.
        con.execute("CREATE TABLE IF NOT EXISTS support_ticket_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, chat_message_id INTEGER NOT NULL UNIQUE, source TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_support_ticket_messages_ticket ON support_ticket_messages(ticket_id, chat_message_id)")
        con.execute("CREATE TABLE IF NOT EXISTS club_redemptions(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, item_key TEXT NOT NULL, item_name TEXT NOT NULL, coins_spent INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,item_key))")
        con.execute("CREATE TABLE IF NOT EXISTS coin_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, event_key TEXT NOT NULL, amount INTEGER NOT NULL, reason TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(telegram_id,event_key))")
        con.execute("CREATE TABLE IF NOT EXISTS account_reset_challenges(id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, token_hash TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_account_reset_challenges_user ON account_reset_challenges(telegram_id, id DESC)")
@app.on_event("startup")
def startup(): init_db()

def verify_telegram_init_data(init_data: str):
    """Validate Telegram WebApp initData without ever logging its contents or secrets."""
    if not BOT_TOKEN:
        logger.error("Telegram auth unavailable: BOT_TOKEN is not configured")
        raise HTTPException(503, "Backend BOT_TOKEN is not configured in Render Environment")

    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        parsed = dict(pairs)
        # Duplicate keys make the signed payload ambiguous; reject instead of silently
        # validating a different payload after dict() overwrites a value.
        if len(parsed) != len(pairs):
            raise ValueError("duplicate initData fields")
        received_hash = parsed.pop("hash")
        auth_date = int(parsed.get("auth_date", "0"))
    except Exception as exc:
        logger.warning("Telegram auth rejected: malformed initData (length=%s)", len(init_data or ""))
        raise HTTPException(401, "Invalid Telegram initData") from exc

    age_seconds = int(time.time()) - auth_date if auth_date else None
    if not auth_date or age_seconds is None or age_seconds > 86400 or age_seconds < -60:
        logger.warning("Telegram auth rejected: auth_date outside allowed window (age_seconds=%s)", age_seconds)
        raise HTTPException(401, "Telegram initData expired")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated_hash, received_hash):
        # Safe diagnostics only: never log initData, user payload, token, or either hash.
        logger.warning(
            "Telegram signature mismatch: initData_length=%s fields=%s token_length=%s hash_length=%s",
            len(init_data), sorted(parsed.keys()), len(BOT_TOKEN), len(received_hash)
        )
        raise HTTPException(401, "Telegram signature verification failed")

    try:
        return json.loads(parsed["user"])
    except Exception as exc:
        logger.warning("Telegram auth rejected: signature valid but user payload is missing/invalid")
        raise HTTPException(401, "Telegram user missing") from exc

def telegram_user(init_data: Optional[str]):
    if not init_data: raise HTTPException(401, "Open this app from Telegram")
    return verify_telegram_init_data(init_data)

def upsert_user(u):
    tid=int(u["id"])
    with db() as con:
        con.execute("INSERT INTO users(telegram_id,first_name,last_name,username) VALUES(?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name,username=excluded.username,updated_at=CURRENT_TIMESTAMP", (tid,u.get("first_name",""),u.get("last_name",""),u.get("username","")))
        row=con.execute("SELECT * FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return dict(row)

def user_countries(tid):
    with db() as con: return [r["country"] for r in con.execute("SELECT country FROM visited_countries WHERE telegram_id=? ORDER BY added_at",(tid,)).fetchall()]

def user_favorites(tid):
    with db() as con: return [dict(r) for r in con.execute("SELECT id,destination,description,emoji,created_at FROM favorites WHERE telegram_id=? ORDER BY created_at DESC",(tid,)).fetchall()]
def user_stamps(tid):
    with db() as con: return [r["stamp"] for r in con.execute("SELECT stamp FROM stamps WHERE telegram_id=? ORDER BY created_at",(tid,)).fetchall()]

def level_for_xp(xp):
    levels=[("Новичок",0,"🧳"),("Турист",500,"✈️"),("Исследователь",1500,"🧭"),("Авантюрист",4000,"🎒"),("Легенда",10000,"👑")]
    current=levels[0]; nxt=levels[1]
    for i,l in enumerate(levels):
        if xp>=l[1]: current=l; nxt=levels[i+1] if i+1<len(levels) else None
    return {"name":current[0],"number":levels.index(current)+1,"icon":current[2],"next_xp":nxt[1] if nxt else None}

class CountryPayload(BaseModel): country: str
class FavoritePayload(BaseModel): destination: str; description: str = ""; emoji: str = "❤️"

@app.get("/health")
def health(): return {"status":"ok","service":"EasyTrip API"}


def telegram_api(method: str, payload: dict):
    """Call Telegram Bot API without logging tokens or message contents."""
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not configured")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        logger.warning("Telegram API request failed: method=%s error_type=%s", method, type(exc).__name__)
        raise RuntimeError("Telegram API request failed") from exc
    if not result.get("ok"):
        logger.warning("Telegram API returned an unsuccessful response: method=%s", method)
        raise RuntimeError("Telegram API returned an unsuccessful response")
    return result


def support_mini_app_url():
    """Open Mini App directly on the support screen without changing the base URL."""
    separator = "&" if "?" in MINI_APP_URL else "?"
    return f"{MINI_APP_URL}{separator}startapp=support"


def main_menu_keyboard():
    """Persistent Telegram chat keyboard for common EasyTrip actions."""
    return {
        "keyboard": [
            [{"text": "🌍 Открыть EasyTrip"}],
            [{"text": "📖 Возможности"}, {"text": "❓ Помощь"}],
            [{"text": "👤 Мой профиль"}, {"text": "💬 Поддержка", "web_app": {"url": support_mini_app_url()}}],
            [{"text": "🤝 Пригласить друга"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
        "input_field_placeholder": "Выберите действие в меню EasyTrip",
    }


def mini_app_inline_button():
    return {"inline_keyboard": [[{
        "text": "🌍 Открыть EasyTrip",
        "web_app": {"url": MINI_APP_URL},
    }]]}


def send_mini_app_message(chat_id: int, text: str, include_menu: bool = True):
    # Telegram permits only one reply_markup type per message. The persistent
    # reply keyboard is attached to welcome/help messages; the direct Web App
    # launch remains available through setChatMenuButton and /app inline button.
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": main_menu_keyboard() if include_menu else mini_app_inline_button(),
        "disable_web_page_preview": True,
    }
    telegram_api("sendMessage", payload)


def register_bot_commands_and_menu():
    """Keep Telegram's command picker and chat menu aligned with the Mini App."""
    telegram_api("setMyCommands", {"commands": [
        {"command": "start", "description": "Приветствие и главное меню"},
        {"command": "app", "description": "Открыть EasyTrip"},
        {"command": "help", "description": "Помощь и возможности EasyTrip"},
        {"command": "profile", "description": "Мой профиль и цифровой паспорт"},
        {"command": "referral", "description": "Пригласить друга"},
        {"command": "support", "description": "Связаться с поддержкой"},
    ]})
    telegram_api("setChatMenuButton", {"menu_button": {
        "type": "web_app",
        "text": "Открыть EasyTrip",
        "web_app": {"url": MINI_APP_URL},
    }})


def save_bot_user(chat_id: int, user: dict):
    with db() as con:
        existing = con.execute("SELECT chat_id FROM bot_users WHERE chat_id=?", (chat_id,)).fetchone()
        con.execute(
            "INSERT INTO bot_users(chat_id,first_name,username) VALUES(?,?,?) "
            "ON CONFLICT(chat_id) DO UPDATE SET first_name=excluded.first_name, "
            "username=excluded.username,last_seen_at=CURRENT_TIMESTAMP",
            (chat_id, user.get("first_name", ""), user.get("username", "")),
        )
    return existing is None


def save_referral(invited_id: int, inviter_id: int):
    """Attribute a new bot user to their inviter once; ignore self-referrals."""
    if not inviter_id or invited_id == inviter_id:
        return False
    with db() as con:
        cur = con.execute(
            "INSERT OR IGNORE INTO bot_referrals(invited_id, inviter_id) VALUES(?,?)",
            (invited_id, inviter_id),
        )
        return cur.rowcount > 0


def referral_summary(user_id: int):
    with db() as con:
        row = con.execute(
            "SELECT COUNT(*) AS total FROM bot_referrals WHERE inviter_id=?", (user_id,)
        ).fetchone()
    total = int(row["total"] or 0)
    link = f"https://t.me/{TELEGRAM_BOT_USERNAME}?start=ref_{user_id}"
    return total, link


def profile_message(user: dict):
    user_id = int(user.get("id") or 0)
    first_name = user.get("first_name") or "путешественник"
    with db() as con:
        trips = con.execute(
            "SELECT COUNT(*) AS n FROM passport_trips WHERE telegram_id=?", (user_id,)
        ).fetchone()["n"]
        verified = con.execute(
            "SELECT COUNT(*) AS n FROM passport_trips WHERE telegram_id=? AND status='verified'", (user_id,)
        ).fetchone()["n"]
        stamps = con.execute("SELECT COUNT(*) AS n FROM stamps WHERE telegram_id=?", (user_id,)).fetchone()["n"]
        favorites = con.execute("SELECT COUNT(*) AS n FROM favorites WHERE telegram_id=?", (user_id,)).fetchone()["n"]
        account = con.execute("SELECT xp FROM users WHERE telegram_id=?", (user_id,)).fetchone()
    xp = int(account["xp"]) if account else 0
    invited, link = referral_summary(user_id)
    return (
        f"👤 Профиль EasyTrip\n\n"
        f"Привет, {first_name}! Здесь собраны твои путешествия и достижения.\n\n"
        f"🛂 Цифровой паспорт\n"
        f"• Поездок в паспорте: {trips}\n"
        f"• Подтверждено поездок: {verified}\n"
        f"• Штампов: {stamps}\n"
        f"• Сохранённых мест: {favorites}\n"
        f"⭐ Опыт: {xp} XP\n"
        f"🤝 Приглашено друзей: {invited}\n\n"
        "Открой EasyTrip, чтобы посмотреть паспорт, управлять маршрутами, "
        "сохранять места и продолжать собирать достижения.\n\n"
        f"Твоя ссылка-приглашение: {link}"
    )


FEATURES_TEXT = (
    "🌍 Возможности EasyTrip\n\n"
    "✈️ Авиабилеты — подбирайте варианты перелёта и переходите к бронированию у партнёров.\n"
    "🏨 Отели — находите варианты размещения для поездки.\n"
    "🗺️ Маршруты — планируйте путешествия по одному или нескольким городам, "
    "собирайте интересные места и продумывайте программу.\n"
    "❤️ Избранное — сохраняйте места и идеи, к которым хотите вернуться.\n"
    "🛂 Цифровой паспорт — добавляйте поездки, подтверждайте путешествия и собирайте штампы.\n"
    "⭐ Достижения — получайте опыт и открывайте новые уровни путешественника.\n"
    "🤝 Приглашения — делитесь EasyTrip с друзьями по своей ссылке.\n\n"
    "Все основные функции доступны внутри Mini App. Нажмите «Открыть EasyTrip» в меню ниже."
)

HELP_TEXT = (
    "❓ Помощь EasyTrip\n\n"
    "🌍 Как начать\n"
    "1. Нажмите «Открыть EasyTrip» внизу чата.\n"
    "2. Пройдите анкету и укажите направление, даты, бюджет и предпочтения.\n"
    "3. Изучите предложенные варианты и составьте план путешествия.\n\n"
    "✈️ Авиабилеты и 🏨 отели\n"
    "Выберите нужный раздел в приложении, задайте параметры поиска и сравните доступные предложения. "
    "Бронирование выполняется на стороне соответствующего партнёра.\n\n"
    "🗺️ Планирование маршрута\n"
    "Добавляйте города и интересные места, сохраняйте идеи и возвращайтесь к ним позже.\n\n"
    "🛂 Цифровой паспорт\n"
    "В разделе паспорта можно вести историю поездок, отправлять подтверждения и собирать штампы и достижения.\n\n"
    "👤 Профиль и 🤝 приглашения\n"
    "Откройте пункты «Мой профиль» или «Пригласить друга» в меню бота.\n\n"
    "Команды бота:\n"
    "/start — приветствие и главное меню\n"
    "/app — открыть приложение\n"
    "/profile — мой профиль и цифровой паспорт\n"
    "/referral — персональная ссылка-приглашение\n"
    "/help — эта инструкция\n\n"
    "Если что-то не работает, напишите в поддержку и укажите, что произошло и на каком шаге."
)


@app.post("/telegram/webhook")
async def telegram_webhook(request: FastAPIRequest, x_telegram_bot_api_secret_token: Optional[str] = Header(default=None)):
    """Handle EasyTrip commands and persistent menu actions; planning stays in Mini App."""
    if not TELEGRAM_WEBHOOK_SECRET or not hmac.compare_digest(
        x_telegram_bot_api_secret_token or "", TELEGRAM_WEBHOOK_SECRET
    ):
        raise HTTPException(403, "Invalid webhook secret")

    try:
        update = await request.json()
    except Exception as exc:
        raise HTTPException(400, "Invalid Telegram update") from exc

    callback = update.get("callback_query")
    if isinstance(callback, dict):
        await asyncio.to_thread(handle_passport_moderation_callback, callback)
        return {"ok": True, "passport_moderation_callback": True}

    message = update.get("message") or update.get("edited_message")
    if not isinstance(message, dict):
        return {"ok": True, "ignored": True}
    chat = message.get("chat") or {}
    text = (message.get("text") or "").strip()
    chat_id = chat.get("id")
    # One-time helper: reveal the current group ID so it can be added to Render.
    # Telegram also sends non-text updates (stickers, photos, joins, etc.);
    # never index split()[0] until a non-empty command token is available.
    group_command = text.split(maxsplit=1)[0].split("@", 1)[0].lower() if text else ""
    if chat.get("type") in ("group", "supergroup") and group_command == "/supportid":
        await asyncio.to_thread(telegram_api, "sendMessage", {"chat_id": int(chat_id), "text": f"🛠 ID этой группы: {chat_id}\nДобавь это значение в Render → EASYTRIP_SUPPORT_CHAT_ID."})
        return {"ok": True, "support_group_id": True}
    # Replies in the private operator group are relayed to the original user.
    if EASYTRIP_SUPPORT_CHAT_ID and str(chat_id) == EASYTRIP_SUPPORT_CHAT_ID:
        reply_to = message.get("reply_to_message") or {}
        original_id = reply_to.get("message_id")
        if original_id and text and not text.startswith("/"):
            with db() as con:
                ticket = con.execute(
                    "SELECT t.id,t.telegram_id FROM support_ticket_messages m JOIN support_tickets t ON t.id=m.ticket_id WHERE m.chat_message_id=?",
                    (int(original_id),),
                ).fetchone()
                if not ticket:
                    ticket = con.execute(
                        "SELECT id,telegram_id FROM support_tickets WHERE support_chat_message_id=?",
                        (int(original_id),),
                    ).fetchone()
                # Fallback for tickets created before the message-id mapping was saved.
                if not ticket:
                    original_text = (reply_to.get("text") or reply_to.get("caption") or "")
                    match = re.search(r"EasyTrip\s*[—-]\s*обращение\s*№\s*(\d+)", original_text, re.IGNORECASE)
                    if match:
                        ticket = con.execute(
                            "SELECT id,telegram_id FROM support_tickets WHERE id=?",
                            (int(match.group(1)),),
                        ).fetchone()
                if ticket:
                    try:
                        telegram_api("sendMessage", {"chat_id": int(ticket["telegram_id"]), "text": f"💬 Ответ поддержки EasyTrip по обращению №{ticket['id']}:\n\n{text}"})
                        con.execute("INSERT INTO support_ticket_replies(ticket_id,telegram_id,message,source) VALUES(?,?,?,'operator')", (int(ticket["id"]), int(ticket["telegram_id"]), text))
                        con.execute("UPDATE support_tickets SET status='answered', answered_at=CURRENT_TIMESTAMP WHERE id=?", (int(ticket["id"]),))
                        telegram_api("sendMessage", {"chat_id": int(chat_id), "text": f"✅ Ответ по обращению №{ticket['id']} отправлен пользователю."})
                    except Exception:
                        logger.exception("Failed to relay support reply for ticket %s", ticket["id"])
                else:
                    logger.warning("Support group reply did not match a ticket: reply_message_id=%s", original_id)
        return {"ok": True, "support_group": True}
    if chat.get("type") != "private":
        return {"ok": True, "ignored": True}

    if not chat_id or not text:
        return {"ok": True, "ignored": True}
    user = message.get("from") or {}

    # Route a customer's reply to a quoted EasyTrip operator message back to the
    # same ticket. Telegram includes the quoted bot message in reply_to_message.
    reply_to_private = message.get("reply_to_message") or {}
    quoted_text = (reply_to_private.get("text") or reply_to_private.get("caption") or "")
    ticket_match = re.search(r"Ответ поддержки EasyTrip по обращению\s*№\s*(\d+)", quoted_text, re.IGNORECASE)
    if ticket_match and text and not text.startswith("/"):
        ticket_id = int(ticket_match.group(1))
        with db() as con:
            ticket = con.execute(
                "SELECT id,telegram_id,support_chat_message_id FROM support_tickets WHERE id=? AND telegram_id=?",
                (ticket_id, int(chat_id)),
            ).fetchone()
        if not ticket:
            await asyncio.to_thread(telegram_api, "sendMessage", {"chat_id": int(chat_id), "text": "Не удалось найти это обращение. Откройте EasyTrip → Профиль → Помощь / оператор и отправьте новое сообщение."})
            return {"ok": True, "support_followup": "ticket_not_found"}
        if not EASYTRIP_SUPPORT_CHAT_ID or not ticket["support_chat_message_id"]:
            await asyncio.to_thread(telegram_api, "sendMessage", {"chat_id": int(chat_id), "text": "Не удалось доставить сообщение оператору. Попробуйте позже или отправьте новое обращение из приложения."})
            return {"ok": True, "support_followup": "support_chat_unavailable"}
        try:
            forwarded = await asyncio.to_thread(
                telegram_api,
                "sendMessage",
                {
                    "chat_id": int(EASYTRIP_SUPPORT_CHAT_ID),
                    "reply_to_message_id": int(ticket["support_chat_message_id"]),
                    "text": f"💬 Дополнение пользователя к обращению №{ticket_id}:\n\n{text}",
                    "disable_web_page_preview": True,
                },
            )
            forwarded_id = (forwarded.get("result") or {}).get("message_id")
            with db() as con:
                con.execute("INSERT INTO support_ticket_replies(ticket_id,telegram_id,message,source) VALUES(?,?,?,'user')", (ticket_id, int(chat_id), text))
                if forwarded_id:
                    con.execute("INSERT OR IGNORE INTO support_ticket_messages(ticket_id,chat_message_id,source) VALUES(?,?,'user')", (ticket_id, int(forwarded_id)))
                con.execute("UPDATE support_tickets SET status='in_progress' WHERE id=?", (ticket_id,))
            await asyncio.to_thread(telegram_api, "sendMessage", {"chat_id": int(chat_id), "text": f"✅ Ваше сообщение добавлено к обращению №{ticket_id}. Ответ оператора придёт сюда."})
        except Exception:
            logger.exception("Failed to forward customer follow-up for ticket %s", ticket_id)
            await asyncio.to_thread(telegram_api, "sendMessage", {"chat_id": int(chat_id), "text": "Не удалось отправить сообщение оператору. Попробуйте ещё раз чуть позже."})
        return {"ok": True, "support_followup": True}

    if text.startswith("/"):
        command = text.split()[0].split("@", 1)[0].lower()
    else:
        command = {
            "🌍 Открыть EasyTrip": "/app",
            "📖 Возможности": "/features",
            "❓ Помощь": "/help",
            "👤 Мой профиль": "/profile",
            "💬 Поддержка": "/support",
            "🤝 Пригласить друга": "/referral",
        }.get(text, "")

    if command == "/start":
        is_new = await asyncio.to_thread(save_bot_user, int(chat_id), user)
        start_parts = text.split(maxsplit=1)
        start_payload = start_parts[1].strip() if len(start_parts) > 1 else ""
        if is_new and start_payload.startswith("ref_"):
            try:
                inviter_id = int(start_payload[4:])
                await asyncio.to_thread(save_referral, int(chat_id), inviter_id)
            except (TypeError, ValueError):
                logger.info("Ignored malformed referral payload")
        if is_new:
            reply = (
                "🌍 Добро пожаловать в EasyTrip!\n\n"
                "Я помогу спланировать путешествие: найти авиабилеты и отели, "
                "собрать маршрут и сохранить интересные места.\n\n"
                "Откройте приложение — всё планирование находится внутри EasyTrip."
            )
        else:
            reply = (
                "🌍 С возвращением в EasyTrip!\n\n"
                "Готовы к новому путешествию? Продолжим планирование в приложении."
            )
        await asyncio.to_thread(send_mini_app_message, int(chat_id), reply, True)
    elif command == "/app":
        await asyncio.to_thread(send_mini_app_message, int(chat_id), "🌍 Откройте EasyTrip:", False)
    elif command in ("/help", "/features", "/profile", "/referral"):
        if command == "/help":
            reply = HELP_TEXT
        elif command == "/features":
            reply = FEATURES_TEXT
        elif command == "/profile":
            reply = profile_message(user)
        else:
            invited, link = referral_summary(int(chat_id))
            reply = (
                "🤝 Приглашай друзей в EasyTrip!\n\n"
                "Отправь свою персональную ссылку друзьям. Когда новый пользователь впервые запустит бота по ней, приглашение будет учтено.\n\n"
                f"👥 Приглашено друзей: {invited}\n\n"
                f"Твоя ссылка:\n{link}\n\n"
                "Пока приглашения учитываются для статистики. Бонусы и награды подключим отдельно, когда определим правила программы."
            )
        await asyncio.to_thread(send_mini_app_message, int(chat_id), reply, True)
    elif command == "/support":
        await asyncio.to_thread(telegram_api, "sendMessage", {
            "chat_id": int(chat_id),
            "text": (
                "💬 Поддержка EasyTrip\n\n"
                "Нажмите кнопку ниже — откроется сразу раздел поддержки. "
                "Вы сможете отправить обращение и посмотреть историю ответов.\n\n"
                "Ответ оператора придёт в этот Telegram-чат."
            ),
            "reply_markup": {"inline_keyboard": [[{
                "text": "💬 Открыть поддержку EasyTrip",
                "web_app": {"url": support_mini_app_url()},
            }]]},
        })

    return {"ok": True}


@app.post("/telegram/setup-webhook")
def setup_telegram_webhook(x_webhook_setup_token: Optional[str] = Header(default=None)):
    """One-time protected endpoint to register this backend as the bot webhook."""
    if not TELEGRAM_WEBHOOK_SETUP_TOKEN or not hmac.compare_digest(
        x_webhook_setup_token or "", TELEGRAM_WEBHOOK_SETUP_TOKEN
    ):
        raise HTTPException(403, "Invalid webhook setup token")
    if not BOT_TOKEN:
        raise HTTPException(503, "BOT_TOKEN is not configured")
    if not TELEGRAM_WEBHOOK_SECRET or len(TELEGRAM_WEBHOOK_SECRET) < 32:
        raise HTTPException(503, "TELEGRAM_WEBHOOK_SECRET must contain at least 32 characters")
    if not TELEGRAM_WEBHOOK_URL.startswith("https://"):
        raise HTTPException(503, "TELEGRAM_WEBHOOK_URL must be an HTTPS URL")

    result = telegram_api("setWebhook", {
        "url": TELEGRAM_WEBHOOK_URL,
        "secret_token": TELEGRAM_WEBHOOK_SECRET,
        "allowed_updates": ["message", "callback_query"],
        "drop_pending_updates": False,
    })
    register_bot_commands_and_menu()
    return {"ok": True, "webhook_registered": bool(result.get("ok")), "commands_configured": True, "menu_button_configured": True}
# --- EasyTrip customer support ---
class SupportTicketPayload(BaseModel):
    category: str
    message: str

SUPPORT_CATEGORIES = {"app": "Работа приложения", "flights": "Авиабилеты", "hotels": "Отели", "passport": "Travel Passport", "club": "EasyTrip Club / Coins", "other": "Другое"}

@app.post("/api/support/tickets")
def create_support_ticket(payload: SupportTicketPayload, x_telegram_init_data: Optional[str] = Header(default=None)):
    user = telegram_user(x_telegram_init_data)
    account = upsert_user(user)
    tid = int(account["telegram_id"])
    category = payload.category.strip().lower()
    message = payload.message.strip()
    if category not in SUPPORT_CATEGORIES:
        raise HTTPException(400, "Выберите категорию обращения")
    if len(message) < 8 or len(message) > 2000:
        raise HTTPException(400, "Сообщение должно содержать от 8 до 2000 символов")
    with db() as con:
        cur = con.execute("INSERT INTO support_tickets(telegram_id,category,message) VALUES(?,?,?)", (tid, category, message))
        ticket_id = int(cur.lastrowid)
    if not EASYTRIP_SUPPORT_CHAT_ID:
        logger.warning("Support ticket %s saved but support chat is not configured", ticket_id)
        return {"ok": True, "ticket_id": ticket_id, "status": "saved", "message": "Обращение сохранено. Команда поддержки ещё подключает рабочий чат; ответ придёт после настройки."}
    username = (user.get("username") or "нет").replace("<", "")
    name = " ".join(x for x in [user.get("first_name", ""), user.get("last_name", "")] if x).strip() or "Пользователь"
    text = (f"🆕 EasyTrip — обращение №{ticket_id}\n\n"
            f"Категория: {SUPPORT_CATEGORIES[category]}\n"
            f"Пользователь: {name} (@{username})\n"
            f"Telegram ID: {tid}\n\n{message}\n\n"
            "↩️ Ответьте на это сообщение, чтобы отправить ответ пользователю.")
    try:
        sent = telegram_api("sendMessage", {"chat_id": int(EASYTRIP_SUPPORT_CHAT_ID), "text": text, "disable_web_page_preview": True})
        message_id = (sent.get("result") or {}).get("message_id")
        with db() as con:
            con.execute("UPDATE support_tickets SET support_chat_message_id=?, status='in_progress' WHERE id=?", (message_id, ticket_id))
            if message_id:
                con.execute("INSERT OR IGNORE INTO support_ticket_messages(ticket_id,chat_message_id,source) VALUES(?,?,'ticket')", (ticket_id, int(message_id)))
        return {"ok": True, "ticket_id": ticket_id, "status": "sent", "message": "Обращение отправлено оператору. Ответ придёт сюда в Telegram."}
    except Exception as exc:
        logger.exception("Failed to forward support ticket %s", ticket_id)
        raise HTTPException(status_code=502, detail="Обращение сохранено, но Telegram не доставил его в Support. Проверь EASYTRIP_SUPPORT_CHAT_ID и права бота в группе.") from exc

class SupportTicketReplyPayload(BaseModel):
    message: str

@app.post("/api/support/tickets/{ticket_id}/replies")
def create_support_ticket_reply(ticket_id: int, payload: SupportTicketReplyPayload, x_telegram_init_data: Optional[str] = Header(default=None)):
    """Allow the authenticated ticket owner to continue the conversation from Mini App."""
    user = telegram_user(x_telegram_init_data)
    telegram_id = int(user["id"])
    message = payload.message.strip()
    if len(message) < 1 or len(message) > 2000:
        raise HTTPException(400, "Сообщение должно содержать от 1 до 2000 символов")
    with db() as con:
        ticket = con.execute(
            "SELECT id,telegram_id,support_chat_message_id FROM support_tickets WHERE id=? AND telegram_id=?",
            (ticket_id, telegram_id),
        ).fetchone()
    if not ticket:
        raise HTTPException(404, "Обращение не найдено")
    if not EASYTRIP_SUPPORT_CHAT_ID or not ticket["support_chat_message_id"]:
        raise HTTPException(503, "Чат поддержки временно недоступен. Попробуйте позже.")
    try:
        sent = telegram_api("sendMessage", {
            "chat_id": int(EASYTRIP_SUPPORT_CHAT_ID),
            "reply_to_message_id": int(ticket["support_chat_message_id"]),
            "text": f"💬 Сообщение пользователя из Mini App · обращение №{ticket_id}:\n\n{message}",
            "disable_web_page_preview": True,
        })
        group_message_id = (sent.get("result") or {}).get("message_id")
        with db() as con:
            con.execute(
                "INSERT INTO support_ticket_replies(ticket_id,telegram_id,message,source) VALUES(?,?,?,'user')",
                (ticket_id, telegram_id, message),
            )
            if group_message_id:
                con.execute(
                    "INSERT OR IGNORE INTO support_ticket_messages(ticket_id,chat_message_id,source) VALUES(?,?,'user')",
                    (ticket_id, int(group_message_id)),
                )
            con.execute("UPDATE support_tickets SET status='in_progress' WHERE id=? AND telegram_id=?", (ticket_id, telegram_id))
        return {"ok": True, "ticket_id": ticket_id, "message": "Сообщение отправлено оператору."}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to send Mini App reply for support ticket %s", ticket_id)
        raise HTTPException(502, "Не удалось отправить сообщение оператору. Попробуйте ещё раз.") from exc

@app.get("/api/support/tickets")
def list_support_tickets(x_telegram_init_data: Optional[str] = Header(default=None)):
    user = telegram_user(x_telegram_init_data)
    with db() as con:
        rows = [dict(r) for r in con.execute("SELECT id,category,message,status,created_at,answered_at FROM support_tickets WHERE telegram_id=? ORDER BY id DESC LIMIT 20", (int(user["id"]),))]
        for row in rows:
            row["replies"] = [dict(reply) for reply in con.execute("SELECT message,source,created_at FROM support_ticket_replies WHERE ticket_id=? AND telegram_id=? ORDER BY id ASC", (int(row["id"]), int(user["id"]))) ]
    for row in rows:
        row["category_name"] = SUPPORT_CATEGORIES.get(row["category"], "Другое")
    return {"tickets": rows}


# --- Server-authoritative engagement rewards and quests ---
from datetime import datetime, timezone
from collections import Counter

GAME_RULES = {
    "app_open": (10, 5, "first_daily"),
    "home_explore": (3, 1, "daily"),
    "passport_open": (3, 1, "daily"),
    "profile_open": (3, 1, "daily"),
    "trip_open": (3, 1, "daily"),
    "wizard_start": (10, 5, "daily"),
    "questionnaire_done": (40, 20, "once"),
    "recommendations_view": (10, 5, "daily"),
    "flight_open": (10, 5, "daily"),
    "hotel_open": (10, 5, "daily"),
    "destination_details": (10, 5, "target_once"),
    "destination_saved": (25, 12, "target_once"),
    "collection_saved": (35, 18, "daily"),
    "wishlist_add": (15, 7, "target_once"),
    "catalog_open": (5, 2, "daily"),
    "country_view": (10, 5, "target_once"),
    "map_open": (5, 2, "daily"),
    "map_country_click": (3, 1, "target_once"),
    "evidence_submit": (5, 2, "target_once"),
}

class GameEventPayload(BaseModel):
    action: str
    target: str = ""

def build_gamification(events):
    today=datetime.now(timezone.utc).date()
    day=today.isoformat()
    week=today.strftime("%G-W%V")
    daily=[e for e in events if e["period_day"]==day]
    weekly=[e for e in events if e["period_week"]==week]
    def distinct(rows, action):
        return len({(r["target"] or r["action"]) for r in rows if r["action"]==action})
    daily_quests=[
        {"key":"daily_views","title":"Изучи 3 новых направления","progress":min(3,distinct(daily,"country_view")),"goal":3,"xp":50,"coins":20},
        {"key":"daily_saves","title":"Сохрани 2 направления","progress":min(2,distinct(daily,"destination_saved")),"goal":2,"xp":40,"coins":15},
        {"key":"daily_plan","title":"Заверши подбор путешествия","progress":min(1,sum(1 for e in daily if e["action"]=="questionnaire_done")),"goal":1,"xp":50,"coins":20},
    ]
    weekly_quests=[
        {"key":"weekly_views","title":"Изучи 5 разных направлений","progress":min(5,distinct(weekly,"country_view")),"goal":5,"xp":150,"coins":50},
        {"key":"weekly_saves","title":"Сохрани 5 направлений","progress":min(5,distinct(weekly,"destination_saved")),"goal":5,"xp":100,"coins":35},
        {"key":"weekly_collections","title":"Сохрани 3 подборки","progress":min(3,sum(1 for e in weekly if e["action"]=="collection_saved")),"goal":3,"xp":150,"coins":50},
        {"key":"weekly_search","title":"Открой поиск билетов и отелей","progress":int(any(e["action"]=="flight_open" for e in weekly))+int(any(e["action"]=="hotel_open" for e in weekly)),"goal":2,"xp":100,"coins":35},
    ]
    return {"daily":daily_quests,"weekly":weekly_quests,"daily_reset":"00:00 UTC","weekly_reset":"Monday 00:00 UTC"}

@app.post("/api/gamification/event")
def record_game_event(payload: GameEventPayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); tid=int(user["telegram_id"])
    action=payload.action.strip(); target=payload.target.strip()[:120]
    if action not in GAME_RULES: raise HTTPException(400,"Unsupported gamification event")
    xp,coins,mode=GAME_RULES[action]
    now=datetime.now(timezone.utc); day=now.date().isoformat(); week=now.strftime("%G-W%V")
    if mode=="once": suffix="once"
    elif mode=="target_once":
        if not target: raise HTTPException(400,"This event requires a target")
        suffix=target.casefold()
    elif mode=="first_daily": suffix=day
    else: suffix=day
    event_key=f"{action}:{suffix}"
    with db() as con:
        cur=con.execute("INSERT OR IGNORE INTO gamification_events(telegram_id,event_key,action,target,xp,coins,period_day,period_week) VALUES(?,?,?,?,?,?,?,?)",(tid,event_key,action,target,xp,coins,day,week))
        if cur.rowcount:
            con.execute("UPDATE users SET xp=xp+?,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(xp,tid))
            con.execute("INSERT OR IGNORE INTO user_wallets(telegram_id,coins) VALUES(?,0)",(tid,))
            con.execute("UPDATE user_wallets SET coins=coins+? WHERE telegram_id=?",(coins,tid))
            if coins:
                con.execute("INSERT OR IGNORE INTO coin_ledger(telegram_id,event_key,amount,reason) VALUES(?,?,?,?)",(tid,"event:"+event_key,coins,"Награда за активность: "+action))
        events=[dict(r) for r in con.execute("SELECT action,target,xp,coins,period_day,period_week FROM gamification_events WHERE telegram_id=?",(tid,))]
        quests=build_gamification(events)
        for period_name, quest_list, period_value in (("day",quests["daily"],day),("week",quests["weekly"],week)):
            for quest in quest_list:
                if quest["progress"] >= quest["goal"]:
                    reward_key=f"quest_reward:{period_name}:{period_value}:{quest['key']}"
                    reward_cur=con.execute("INSERT OR IGNORE INTO gamification_events(telegram_id,event_key,action,target,xp,coins,period_day,period_week) VALUES(?,?,?,?,?,?,?,?)",(tid,reward_key,"quest_reward",quest["key"],quest["xp"],quest["coins"],day,week))
                    if reward_cur.rowcount:
                        con.execute("UPDATE users SET xp=xp+?,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(quest["xp"],tid))
                        con.execute("UPDATE user_wallets SET coins=coins+? WHERE telegram_id=?",(quest["coins"],tid))
                        if quest["coins"]:
                            con.execute("INSERT OR IGNORE INTO coin_ledger(telegram_id,event_key,amount,reason) VALUES(?,?,?,?)",(tid,"quest:"+reward_key,quest["coins"],"Выполнено задание: "+quest["title"]))
        account=con.execute("SELECT xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
        wallet=con.execute("SELECT coins FROM user_wallets WHERE telegram_id=?",(tid,)).fetchone()
        events=[dict(r) for r in con.execute("SELECT action,target,xp,coins,period_day,period_week FROM gamification_events WHERE telegram_id=?",(tid,))]
    return {"added":bool(cur.rowcount),"xp":account["xp"],"coins":wallet["coins"],"level":level_for_xp(account["xp"]),"gamification":build_gamification(events)}


# --- EasyTrip Club: redeemable in-app digital rewards ---
CLUB_ITEMS = {
    "passport_frame_gold": {"name":"Коллекционный значок «Золотой исследователь»", "description":"Цифровая награда, которая навсегда останется в твоей коллекции EasyTrip Club.", "coins":50, "icon":"🏅", "category":"Значки"},
    "badge_world_explorer": {"name":"Значок «Исследователь мира»", "description":"Коллекционная награда за активность в EasyTrip.", "coins":100, "icon":"🌍", "category":"Значки"},
    "passport_theme_ocean": {"name":"Карточка «Морской маршрут»", "description":"Тематическая цифровая карточка в твоей коллекции наград.", "coins":150, "icon":"🌊", "category":"Коллекция"},
}

@app.get("/api/club")
def club_data(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); tid=int(user["telegram_id"])
    with db() as con:
        con.execute("INSERT OR IGNORE INTO user_wallets(telegram_id,coins) VALUES(?,0)",(tid,))
        wallet=con.execute("SELECT coins FROM user_wallets WHERE telegram_id=?",(tid,)).fetchone()
        owned=[dict(r) for r in con.execute("SELECT item_key,item_name,coins_spent,created_at FROM club_redemptions WHERE telegram_id=? ORDER BY created_at DESC",(tid,))]
        ledger=[dict(r) for r in con.execute("SELECT amount,reason,created_at FROM coin_ledger WHERE telegram_id=? ORDER BY id DESC LIMIT 50",(tid,))]
    xp=int(user["xp"])
    tiers=[("Explorer",0),("Traveler",500),("Adventurer",1500),("Voyager",3500),("Elite",7000)]
    status=max((name for name,threshold in tiers if xp>=threshold),key=lambda n: next(t for t in tiers if t[0]==n)[1])
    return {"coins":wallet["coins"],"xp":xp,"status":status,"items":[{"key":k,**v,"owned":any(x["item_key"]==k for x in owned)} for k,v in CLUB_ITEMS.items()],"owned":owned,"ledger":ledger,"partner_rewards_available":False}

class ClubRedeemPayload(BaseModel):
    item_key: str

@app.post("/api/club/redeem")
def club_redeem(payload: ClubRedeemPayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); tid=int(user["telegram_id"])
    item=CLUB_ITEMS.get(payload.item_key)
    if not item: raise HTTPException(404,"Награда не найдена")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("INSERT OR IGNORE INTO user_wallets(telegram_id,coins) VALUES(?,0)",(tid,))
        existing=con.execute("SELECT id FROM club_redemptions WHERE telegram_id=? AND item_key=?",(tid,payload.item_key)).fetchone()
        if existing: raise HTTPException(409,"Эта награда уже получена")
        cur=con.execute("UPDATE user_wallets SET coins=coins-? WHERE telegram_id=? AND coins>=?",(item["coins"],tid,item["coins"]))
        if not cur.rowcount: raise HTTPException(409,"Недостаточно Travel Coins")
        con.execute("INSERT INTO club_redemptions(telegram_id,item_key,item_name,coins_spent) VALUES(?,?,?,?)",(tid,payload.item_key,item["name"],item["coins"]))
        con.execute("INSERT INTO coin_ledger(telegram_id,event_key,amount,reason) VALUES(?,?,?,?)",(tid,"redeem:"+payload.item_key,-item["coins"],"Покупка награды: "+item["name"]))
        balance=con.execute("SELECT coins FROM user_wallets WHERE telegram_id=?",(tid,)).fetchone()["coins"]
    return {"ok":True,"coins":balance,"item":item["name"],"message":"Награда добавлена в коллекцию EasyTrip Club."}

# --- Secure, two-step personal-data reset ---
class AccountResetConfirmPayload(BaseModel):
    challenge_token: str
    confirmation: str

RESET_CONFIRMATION_PHRASE = "УДАЛИТЬ МОИ ДАННЫЕ"
RESETTABLE_TABLES = {
    "users": "telegram_id",
    "visited_countries": "telegram_id",
    "favorites": "telegram_id",
    "stamps": "telegram_id",
    "passport_trips": "telegram_id",
    "passport_evidence": "telegram_id",
    "passport_rewards": "telegram_id",
    "passport_xp_ledger": "telegram_id",
    "gamification_events": "telegram_id",
    "user_wallets": "telegram_id",
    "support_tickets": "telegram_id",
    "support_ticket_replies": "telegram_id",
    "club_redemptions": "telegram_id",
    "coin_ledger": "telegram_id",
    "bot_users": "chat_id",
}

def account_reset_counts(con, tid):
    counts = {}
    for table, column in RESETTABLE_TABLES.items():
        counts[table] = int(con.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}=?", (tid,)).fetchone()[0])
    counts["passport_evidence"] = int(con.execute("SELECT COUNT(*) FROM passport_evidence WHERE telegram_id=? OR trip_id IN (SELECT id FROM passport_trips WHERE telegram_id=?)", (tid, tid)).fetchone()[0])
    counts["support_ticket_replies"] = int(con.execute("SELECT COUNT(*) FROM support_ticket_replies WHERE telegram_id=? OR ticket_id IN (SELECT id FROM support_tickets WHERE telegram_id=?)", (tid, tid)).fetchone()[0])
    counts["support_ticket_messages"] = int(con.execute("SELECT COUNT(*) FROM support_ticket_messages WHERE ticket_id IN (SELECT id FROM support_tickets WHERE telegram_id=?)", (tid,)).fetchone()[0])
    counts["bot_referrals"] = int(con.execute("SELECT COUNT(*) FROM bot_referrals WHERE invited_id=? OR inviter_id=?", (tid, tid)).fetchone()[0])
    return counts

@app.post("/api/account/reset/preview")
def preview_account_reset(x_telegram_init_data: Optional[str] = Header(default=None)):
    """Create a short-lived, one-time challenge; this endpoint never deletes data."""
    u = telegram_user(x_telegram_init_data)
    tid = int(u["id"])
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    from datetime import datetime, timedelta, timezone
    expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    with db() as con:
        counts = account_reset_counts(con, tid)
        con.execute("DELETE FROM account_reset_challenges WHERE telegram_id=?", (tid,))
        con.execute("INSERT INTO account_reset_challenges(telegram_id,token_hash,expires_at) VALUES(?,?,?)", (tid, token_hash, expires))
    return {
        "ok": True,
        "challenge_token": token,
        "expires_in_seconds": 600,
        "confirmation_phrase": RESET_CONFIRMATION_PHRASE,
        "counts": counts,
        "warning": "Удаление необратимо. Сообщения, уже отправленные в стороннюю Telegram-группу Support, автоматически не удаляются.",
    }

@app.post("/api/account/reset/confirm")
def confirm_account_reset(payload: AccountResetConfirmPayload, x_telegram_init_data: Optional[str] = Header(default=None)):
    """Delete only the authenticated Telegram user's EasyTrip records after explicit confirmation."""
    u = telegram_user(x_telegram_init_data)
    tid = int(u["id"])
    if payload.confirmation != RESET_CONFIRMATION_PHRASE:
        raise HTTPException(400, "Введите точную фразу подтверждения")
    if not payload.challenge_token or len(payload.challenge_token) > 200:
        raise HTTPException(400, "Код подтверждения недействителен")
    token_hash = hashlib.sha256(payload.challenge_token.encode("utf-8")).hexdigest()
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    with db() as con:
        challenge = con.execute("SELECT id,expires_at FROM account_reset_challenges WHERE telegram_id=? AND token_hash=? ORDER BY id DESC LIMIT 1", (tid, token_hash)).fetchone()
        if not challenge or challenge["expires_at"] < now:
            con.execute("DELETE FROM account_reset_challenges WHERE telegram_id=?", (tid,))
            raise HTTPException(410, "Подтверждение истекло. Начните сброс заново.")
        counts = account_reset_counts(con, tid)
        # Remove dependent rows first; no global tables or other users are touched.
        con.execute("DELETE FROM support_ticket_messages WHERE ticket_id IN (SELECT id FROM support_tickets WHERE telegram_id=?)", (tid,))
        con.execute("DELETE FROM support_ticket_replies WHERE telegram_id=? OR ticket_id IN (SELECT id FROM support_tickets WHERE telegram_id=?)", (tid, tid))
        con.execute("DELETE FROM passport_evidence WHERE telegram_id=? OR trip_id IN (SELECT id FROM passport_trips WHERE telegram_id=?)", (tid, tid))
        for table in ("passport_rewards", "passport_xp_ledger", "passport_trips", "visited_countries", "favorites", "stamps", "gamification_events", "user_wallets", "support_tickets", "club_redemptions", "coin_ledger"):
            con.execute(f"DELETE FROM {table} WHERE telegram_id=?", (tid,))
        con.execute("DELETE FROM bot_users WHERE chat_id=?", (tid,))
        con.execute("DELETE FROM bot_referrals WHERE invited_id=? OR inviter_id=?", (tid, tid))
        con.execute("DELETE FROM users WHERE telegram_id=?", (tid,))
        con.execute("DELETE FROM account_reset_challenges WHERE telegram_id=?", (tid,))
    logger.info("EasyTrip account data reset completed for telegram user %s", tid)
    return {"ok": True, "deleted": counts, "message": "Данные EasyTrip удалены. При следующем открытии профиль создастся заново."}

@app.get("/api/profile")
def profile(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); countries=user_countries(user["telegram_id"]); xp=user["xp"]
    favs=user_favorites(user["telegram_id"])
    with db() as con:
        con.execute("INSERT OR IGNORE INTO user_wallets(telegram_id,coins) VALUES(?,0)",(user["telegram_id"],))
        coins=con.execute("SELECT coins FROM user_wallets WHERE telegram_id=?",(user["telegram_id"],)).fetchone()["coins"]
        events=[dict(r) for r in con.execute("SELECT action,target,xp,coins,period_day,period_week FROM gamification_events WHERE telegram_id=?",(user["telegram_id"],))]
    return {"user":{"id":user["telegram_id"],"first_name":user["first_name"],"last_name":user["last_name"],"username":user["username"]},"xp":xp,"coins":coins,"trips":user["trips"],"mission":user["mission"],"visited":countries,"stampList":list(dict.fromkeys(countries+user_stamps(user["telegram_id"]))),"favorites":favs,"level":level_for_xp(xp),"gamification":build_gamification(events)}
@app.post("/api/stamps")
def add_stamp(payload: dict, x_telegram_init_data: Optional[str]=Header(default=None)):
    raise HTTPException(410, "Manual stamp issuance is disabled; stamps are earned through verified passport events.")
    u=telegram_user(x_telegram_init_data); stamp=str(payload.get("stamp", "")).strip()
    if not stamp or len(stamp)>100: raise HTTPException(400,"Stamp name is invalid")
    tid=int(u["id"]); upsert_user(u)
    with db() as con:
        cur=con.execute("INSERT OR IGNORE INTO stamps(telegram_id,stamp) VALUES(?,?)",(tid,stamp))
        if cur.rowcount: con.execute("UPDATE users SET xp=xp+100,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(tid,))
        user=con.execute("SELECT xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return {"added":bool(cur.rowcount),"stamps":user_stamps(tid),"xp":user["xp"],"level":level_for_xp(user["xp"])}

@app.post("/api/mission")
def mission_progress(x_telegram_init_data: Optional[str]=Header(default=None)):
    raise HTTPException(410, "Legacy self-reported mission XP is disabled.")
    u=telegram_user(x_telegram_init_data); tid=int(u["id"]); upsert_user(u)
    with db() as con:
        row=con.execute("SELECT mission FROM users WHERE telegram_id=?",(tid,)).fetchone()
        mission=min(3,int(row["mission"])+1)
        if mission>int(row["mission"]): con.execute("UPDATE users SET mission=?,xp=xp+25,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(mission,tid))
        user=con.execute("SELECT mission,xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return {"mission":user["mission"],"xp":user["xp"],"level":level_for_xp(user["xp"])}

@app.post("/api/countries")
def add_country(payload: CountryPayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    raise HTTPException(410, "Manual country verification is disabled; submit a trip and evidence instead.")
    u=telegram_user(x_telegram_init_data); name=payload.country.strip()
    if not name or len(name)>80: raise HTTPException(400,"Country name is invalid")
    tid=int(u["id"])
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(telegram_id,first_name,last_name,username) VALUES(?,?,?,?)",(tid,u.get("first_name",""),u.get("last_name",""),u.get("username","")))
        cur=con.execute("INSERT OR IGNORE INTO visited_countries(telegram_id,country) VALUES(?,?)",(tid,name))
        if cur.rowcount: con.execute("UPDATE users SET xp=xp+150,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(tid,))
        user=con.execute("SELECT xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return {"added":bool(cur.rowcount),"visited":user_countries(tid),"xp":user["xp"],"level":level_for_xp(user["xp"])}
@app.post("/api/xp")
def add_xp(xp: int, x_telegram_init_data: Optional[str]=Header(default=None)):
    raise HTTPException(410, "Client-issued XP is disabled; rewards are granted server-side.")
    u=telegram_user(x_telegram_init_data)
    if xp<0 or xp>500: raise HTTPException(400,"XP amount out of range")
    tid=int(u["id"]); upsert_user(u)
    with db() as con:
        con.execute("UPDATE users SET xp=xp+?,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(xp,tid)); user=con.execute("SELECT xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return {"xp":user["xp"],"level":level_for_xp(user["xp"])}
@app.get("/api/favorites")
def get_favorites(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); upsert_user(u)
    return {"favorites":user_favorites(int(u["id"]))}
@app.post("/api/favorites")
def add_favorite(payload: FavoritePayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); destination=payload.destination.strip(); description=payload.description.strip(); emoji=payload.emoji.strip() or "❤️"
    if not destination or len(destination)>120: raise HTTPException(400,"Destination is invalid")
    tid=int(u["id"]); upsert_user(u)
    with db() as con:
        cur=con.execute("INSERT OR IGNORE INTO favorites(telegram_id,destination,description,emoji) VALUES(?,?,?,?)",(tid,destination,description[:200],emoji[:8]))
    return {"added":bool(cur.rowcount),"favorites":user_favorites(tid)}
@app.delete("/api/favorites/{favorite_id}")
def delete_favorite(favorite_id: int, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); tid=int(u["id"])
    with db() as con: cur=con.execute("DELETE FROM favorites WHERE id=? AND telegram_id=?",(favorite_id,tid))
    return {"deleted":bool(cur.rowcount),"favorites":user_favorites(tid)}



# --- EasyTrip Passport v2: trips, evidence, achievements and server-side rewards ---
class PassportTripPayload(BaseModel):
    country: str
    city: str = ""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    trip_type: str = "history"  # planned | history
    notes: str = ""

class PassportEvidencePayload(BaseModel):
    trip_id: int
    evidence_type: str  # gps | booking | photo | instagram | purchase
    evidence_value: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

PASSPORT_STAMPS = {
    "country_first": ("Первое открытие", "🌍", "Первое подтверждённое посещение страны", 150),
    "countries_5": ("Коллекционер", "🗺️", "5 подтверждённых стран", 250),
    "countries_10": ("Путешественник мира", "🌐", "10 подтверждённых стран", 500),
    "trips_5": ("В дороге", "🧳", "5 подтверждённых поездок", 250),
    "cities_10": ("Городской исследователь", "🏙️", "10 посещённых городов", 300),
    "continent_3": ("Три континента", "🌎", "Посещение стран на трёх континентах", 500),
    "new_year": ("Новый год в пути", "🎆", "Подтверждённая поездка на Новый год", 200),
    "first_booking": ("Первое бронирование", "🎟️", "Подтверждённая покупка через EasyTrip", 100),
}

def passport_counts(con, tid):
    return {
        "countries": con.execute("SELECT COUNT(DISTINCT country) n FROM passport_trips WHERE telegram_id=? AND status='verified'",(tid,)).fetchone()["n"],
        "trips": con.execute("SELECT COUNT(*) n FROM passport_trips WHERE telegram_id=? AND status='verified'",(tid,)).fetchone()["n"],
        "cities": con.execute("SELECT COUNT(DISTINCT city) n FROM passport_trips WHERE telegram_id=? AND status='verified' AND city<>''",(tid,)).fetchone()["n"],
    }

def grant_passport_reward(con, tid, key, name, xp, reward_type="achievement"):
    cur=con.execute("INSERT OR IGNORE INTO passport_rewards(telegram_id,reward_key,reward_type,reward_name,xp) VALUES(?,?,?,?,?)",(tid,key,reward_type,name,xp))
    if cur.rowcount:
        con.execute("INSERT OR IGNORE INTO passport_xp_ledger(telegram_id,event_key,amount,reason) VALUES(?,?,?,?)",(tid,"reward:"+key,xp,name))
        con.execute("UPDATE users SET xp=xp+?,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(xp,tid))

def evaluate_passport_rewards(con, tid):
    counts=passport_counts(con,tid)
    rules=[("countries_5",counts["countries"]>=5),("countries_10",counts["countries"]>=10),("trips_5",counts["trips"]>=5),("cities_10",counts["cities"]>=10)]
    for key,ok in rules:
        if ok:
            name,_,_,xp=PASSPORT_STAMPS[key]; grant_passport_reward(con,tid,key,name,xp)
    verified_countries=[r["country"] for r in con.execute("SELECT DISTINCT country FROM passport_trips WHERE telegram_id=? AND status='verified'",(tid,)).fetchall()]
    for country in verified_countries:
        name,_,_,xp=PASSPORT_STAMPS["country_first"]
        grant_passport_reward(con,tid,"country:"+country,"Штамп страны: "+country,xp,"stamp")

@app.get("/api/passport")
def passport_data(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); tid=int(user["telegram_id"])
    with db() as con:
        evaluate_passport_rewards(con,tid)
        trips=[dict(r) for r in con.execute("SELECT * FROM passport_trips WHERE telegram_id=? ORDER BY created_at DESC",(tid,))]
        rewards=[dict(r) for r in con.execute("SELECT * FROM passport_rewards WHERE telegram_id=? ORDER BY created_at DESC",(tid,))]
        evidence=[dict(r) for r in con.execute("SELECT e.* FROM passport_evidence e WHERE telegram_id=? ORDER BY created_at DESC",(tid,))]
        counts=passport_counts(con,tid)
        xp=con.execute("SELECT xp FROM users WHERE telegram_id=?",(tid,)).fetchone()["xp"]
    return {"trips":trips,"rewards":rewards,"evidence":evidence,"counts":counts,"xp":xp,"level":level_for_xp(xp),"stamp_catalog":[{"key":k,"name":v[0],"icon":v[1],"description":v[2],"xp":v[3]} for k,v in PASSPORT_STAMPS.items()]}

@app.post("/api/passport/trips")
def create_passport_trip(payload: PassportTripPayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); tid=int(u["id"]); upsert_user(u)
    country=payload.country.strip(); city=payload.city.strip()
    if not country or len(country)>100 or len(city)>100: raise HTTPException(400,"Country or city is invalid")
    if payload.trip_type not in ("planned","history"): raise HTTPException(400,"Invalid trip type")
    for value in (payload.start_date,payload.end_date):
        if value:
            from datetime import date
            try: date.fromisoformat(value)
            except ValueError: raise HTTPException(400,"Dates must use YYYY-MM-DD")
    if payload.start_date and payload.end_date and payload.end_date<payload.start_date: raise HTTPException(400,"End date precedes start date")
    status="planned" if payload.trip_type=="planned" else "unverified"
    with db() as con:
        cur=con.execute("INSERT INTO passport_trips(telegram_id,country,city,start_date,end_date,trip_type,status,source,notes) VALUES(?,?,?,?,?,?,?,?,?)",(tid,country,city,payload.start_date,payload.end_date,payload.trip_type,status,"manual",payload.notes[:500]))
        row=dict(con.execute("SELECT * FROM passport_trips WHERE id=?",(cur.lastrowid,)).fetchone())
    return {"trip":row,"message":"Поездка добавлена. Историческая поездка отображается как неподтверждённая и пока не даёт штамп или XP." if status=="unverified" else "Поездка добавлена в планы."}


def passport_evidence_keyboard(evidence_id: int):
    return {"inline_keyboard": [
        [
            {"text": "✅ Подтвердить", "callback_data": f"passport:verify:{evidence_id}"},
            {"text": "❌ Отклонить", "callback_data": f"passport:reject:{evidence_id}"},
        ],
    ]}


def review_passport_evidence_record(evidence_id: int, decision: str):
    if decision not in ("verified", "rejected"):
        raise ValueError("Invalid moderation decision")
    with db() as con:
        evidence = con.execute("SELECT * FROM passport_evidence WHERE id=?", (evidence_id,)).fetchone()
        if not evidence:
            raise LookupError("Evidence not found")
        if evidence["status"] != "pending":
            return {"status": evidence["status"], "evidence_id": evidence_id, "already_reviewed": True}
        con.execute("UPDATE passport_evidence SET status=? WHERE id=? AND status='pending'", (decision, evidence_id))
        if decision == "verified":
            con.execute("UPDATE passport_trips SET status='verified', trip_type='history' WHERE id=? AND telegram_id=?", (evidence["trip_id"], evidence["telegram_id"]))
            trip = con.execute("SELECT country FROM passport_trips WHERE id=?", (evidence["trip_id"],)).fetchone()
            if trip:
                tid = int(evidence["telegram_id"])
                country = trip["country"]
                # Keep legacy profile counters/lists in sync with the authoritative passport.
                con.execute("INSERT OR IGNORE INTO visited_countries(telegram_id,country) VALUES(?,?)", (tid, country))
                con.execute("INSERT OR IGNORE INTO stamps(telegram_id,stamp) VALUES(?,?)", (tid, country))
                con.execute("UPDATE users SET trips=(SELECT COUNT(*) FROM passport_trips WHERE telegram_id=? AND status='verified'), updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?", (tid, tid))
                grant_passport_reward(con, tid, "country:" + country, "Штамп страны: " + country, 150, "stamp")
                evaluate_passport_rewards(con, tid)
        else:
            con.execute(
                """UPDATE passport_trips SET status='unverified'
                   WHERE id=? AND telegram_id=?
                   AND NOT EXISTS (SELECT 1 FROM passport_evidence WHERE trip_id=? AND status='pending')
                   AND NOT EXISTS (SELECT 1 FROM passport_evidence WHERE trip_id=? AND status='verified')""",
                (evidence["trip_id"], evidence["telegram_id"], evidence["trip_id"], evidence["trip_id"]),
            )
        return {"status": decision, "evidence_id": evidence_id, "already_reviewed": False}


def handle_passport_moderation_callback(callback: dict):
    callback_id = callback.get("id")
    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    actor = callback.get("from") or {}
    try:
        data = (callback.get("data") or "").split(":")
        if len(data) != 3 or data[0] != "passport" or data[1] not in ("verify", "reject"):
            telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": "Неизвестное действие", "show_alert": True})
            return
        evidence_id = int(data[2])
        if not EASYTRIP_SUPPORT_CHAT_ID or str(chat.get("id")) != EASYTRIP_SUPPORT_CHAT_ID:
            telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": "Действие доступно только в группе Support", "show_alert": True})
            return
        member = telegram_api("getChatMember", {"chat_id": int(EASYTRIP_SUPPORT_CHAT_ID), "user_id": int(actor.get("id", 0))}).get("result", {})
        if member.get("status") not in ("administrator", "creator"):
            telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": "Только администратор Support может обработать заявку", "show_alert": True})
            return
        with db() as con:
            evidence = con.execute("SELECT * FROM passport_evidence WHERE id=?", (evidence_id,)).fetchone()
            if not evidence:
                telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": "Заявка не найдена", "show_alert": True})
                return
            trip = con.execute("SELECT country FROM passport_trips WHERE id=?", (evidence["trip_id"],)).fetchone()
        country = trip["country"] if trip else "страны"
        decision = "verified" if data[1] == "verify" else "rejected"
        result = review_passport_evidence_record(evidence_id, decision)
        if result.get("already_reviewed"):
            label = "уже подтверждена" if result["status"] == "verified" else "уже отклонена"
        else:
            label = "подтверждена" if decision == "verified" else "отклонена"
        telegram_api("editMessageReplyMarkup", {
            "chat_id": int(chat["id"]), "message_id": int(message["message_id"]),
            "reply_markup": {"inline_keyboard": []},
        })
        telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": f"Заявка №{evidence_id} {label}"})
        telegram_api("sendMessage", {
            "chat_id": int(chat["id"]), "reply_to_message_id": int(message["message_id"]),
            "text": f"Заявка №{evidence_id}: {label}." + (" Страна добавлена в паспорт, награда начислена." if decision == "verified" and not result.get("already_reviewed") else ""),
        })
        if not result.get("already_reviewed"):
            user_text = (f"🎉 Посещение страны {country} подтверждено! Она добавлена в твой паспорт EasyTrip."
                         if decision == "verified" else
                         f"Заявка №{evidence_id} на подтверждение посещения отклонена. Можно отправить новую заявку с дополнительными сведениями.")
            telegram_api("sendMessage", {"chat_id": int(evidence["telegram_id"]), "text": user_text})
    except Exception:
        logger.exception("Passport moderation callback failed")
        try:
            telegram_api("answerCallbackQuery", {"callback_query_id": callback_id, "text": "Не удалось обработать заявку. Проверь логи Backend.", "show_alert": True})
        except Exception:
            pass

@app.post("/api/passport/evidence")
def submit_passport_evidence(payload: PassportEvidencePayload, x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); tid=int(u["id"]); upsert_user(u)
    if payload.evidence_type not in ("gps", "booking", "photo", "instagram", "purchase", "self_attestation"):
        raise HTTPException(400, "Unsupported evidence type")
    value=payload.evidence_value.strip()
    if len(value)>2000: raise HTTPException(400,"Evidence is too long")
    with db() as con:
        trip=con.execute("SELECT * FROM passport_trips WHERE id=? AND telegram_id=?",(payload.trip_id,tid)).fetchone()
        if not trip: raise HTTPException(404,"Trip not found")
        if trip["trip_type"]=="planned":
            from datetime import date
            if not trip["end_date"] or date.fromisoformat(trip["end_date"]) > date.today():
                raise HTTPException(400,"Подтвердить посещение можно после даты окончания поездки")
        elif trip["trip_type"]!="history":
            raise HTTPException(400,"Для этой записи нельзя отправить подтверждение")
        # GPS is recorded as a claim and queued for review; client coordinates alone are not trusted as proof.
        cur=con.execute("INSERT INTO passport_evidence(trip_id,telegram_id,evidence_type,evidence_value,status) VALUES(?,?,?,?, 'pending')",(payload.trip_id,tid,payload.evidence_type,value))
        con.execute("UPDATE passport_trips SET status='pending' WHERE id=? AND status<>'verified'",(payload.trip_id,))
        row=dict(con.execute("SELECT * FROM passport_evidence WHERE id=?",(cur.lastrowid,)).fetchone())

    # Forward the moderation request to the private EasyTrip Support group.
    # Evidence values are limited to a user-provided public link or a short self-attestation;
    # no private photos, tickets, or coordinates are requested or stored by this flow.
    if not EASYTRIP_SUPPORT_CHAT_ID:
        logger.error("Passport evidence %s saved but EASYTRIP_SUPPORT_CHAT_ID is not configured", row["id"])
        return {
            "evidence": row,
            "trip_status": "pending",
            "notification_sent": False,
            "message": "Заявка сохранена, но уведомление не отправлено: чат поддержки не настроен. Команда должна добавить EASYTRIP_SUPPORT_CHAT_ID в Render.",
        }

    name = " ".join(x for x in [u.get("first_name", ""), u.get("last_name", "")] if x).strip() or "Пользователь"
    username = (u.get("username") or "нет").replace("<", "")
    evidence_labels = {
        "instagram": "Ссылка на публикацию",
        "self_attestation": "Заявление без публикации",
        "gps": "Геолокация",
        "booking": "Билет или бронирование",
        "photo": "Фото",
        "purchase": "Подтверждение покупки",
    }
    notification = (
        f"🧾 EasyTrip — заявка на подтверждение посещения №{row['id']}\n\n"
        f"Страна: {trip['country']}\n"
        f"Город: {trip['city'] or 'не указан'}\n"
        f"Пользователь: {name} (@{username})\n"
        f"Telegram ID: {tid}\n"
        f"Поездка №: {payload.trip_id}\n"
        f"Способ: {evidence_labels.get(payload.evidence_type, payload.evidence_type)}\n\n"
        f"Данные от пользователя:\n{value}\n\n"
        f"Статус: ожидает ручной проверки.\n"
        f"Для решения используй endpoint модерации /api/admin/passport/evidence/{row['id']}?decision=verified или rejected."
    )
    try:
        telegram_api("sendMessage", {
            "chat_id": int(EASYTRIP_SUPPORT_CHAT_ID),
            "text": notification,
            "reply_markup": passport_evidence_keyboard(int(row["id"])),
            "disable_web_page_preview": True,
        })
        with db() as con:
            con.execute("UPDATE passport_evidence SET last_notification_sent_at=CURRENT_TIMESTAMP WHERE id=? AND telegram_id=?", (int(row["id"]), tid))
        return {
            "evidence": row,
            "trip_status": "pending",
            "notification_sent": True,
            "message": "Заявка отправлена в поддержку EasyTrip и ожидает ручной проверки.",
        }
    except Exception as exc:
        logger.exception("Failed to forward passport evidence %s to support", row["id"])
        # Do not return HTTP 200 for an undelivered notification: the Mini App must
        # show a real delivery error instead of telling the user that the request was sent.
        raise HTTPException(
            status_code=502,
            detail="Заявка сохранена, но Telegram не доставил уведомление в Support. Проверь EASYTRIP_SUPPORT_CHAT_ID, права бота в группе и webhook. Повтори отправку позже или обратись в поддержку.",
        ) from exc

@app.post("/api/passport/evidence/resend")
def resend_passport_evidence(payload: dict, x_telegram_init_data: Optional[str]=Header(default=None)):
    """Retry delivery of the latest pending evidence for this user's trip without creating a duplicate evidence record."""
    u=telegram_user(x_telegram_init_data); tid=int(u["id"]); upsert_user(u)
    try:
        trip_id=int(payload.get("trip_id"))
    except (TypeError, ValueError):
        raise HTTPException(400, "trip_id is required")
    with db() as con:
        trip=con.execute("SELECT * FROM passport_trips WHERE id=? AND telegram_id=?", (trip_id,tid)).fetchone()
        if not trip:
            raise HTTPException(404, "Поездка не найдена")
        evidence=con.execute("SELECT * FROM passport_evidence WHERE trip_id=? AND telegram_id=? AND status='pending' ORDER BY created_at DESC,id DESC LIMIT 1", (trip_id,tid)).fetchone()
        if not evidence:
            raise HTTPException(404, "Нет ожидающей проверки заявки для повторной отправки. Открой подтверждение посещения и отправь новую заявку.")
        evidence=dict(evidence)
        last_sent=evidence.get("last_notification_sent_at")
        if last_sent:
            from datetime import datetime, timezone
            try:
                sent=datetime.strptime(last_sent, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                elapsed=(datetime.now(timezone.utc)-sent).total_seconds()
                if elapsed < 30:
                    raise HTTPException(429, f"Повторная отправка доступна через {max(1,int(30-elapsed))} сек.")
            except ValueError:
                pass
    if not EASYTRIP_SUPPORT_CHAT_ID:
        raise HTTPException(503, "Не настроен EASYTRIP_SUPPORT_CHAT_ID в Backend. Сообщение не отправлено.")
    name=" ".join(x for x in [u.get("first_name", ""),u.get("last_name", "")] if x).strip() or "Пользователь"
    username=(u.get("username") or "нет").replace("<", "")
    labels={"instagram":"Ссылка на публикацию","self_attestation":"Заявление без публикации","gps":"Геолокация","booking":"Билет или бронирование","photo":"Фото","purchase":"Подтверждение покупки"}
    notification=(
        f"🔁 EasyTrip — повторная отправка заявки №{evidence['id']} на подтверждение посещения\n\n"
        f"Страна: {trip['country']}\nГород: {trip['city'] or 'не указан'}\n"
        f"Пользователь: {name} (@{username})\nTelegram ID: {tid}\nПоездка №: {trip_id}\n"
        f"Способ: {labels.get(evidence['evidence_type'],evidence['evidence_type'])}\n\n"
        f"Данные от пользователя:\n{evidence['evidence_value']}\n\n"
        "Статус: ожидает ручной проверки. Это повторная доставка существующей заявки; новая заявка не создавалась."
    )
    try:
        telegram_api("sendMessage", {"chat_id":int(EASYTRIP_SUPPORT_CHAT_ID),"text":notification,"reply_markup":passport_evidence_keyboard(int(evidence["id"])),"disable_web_page_preview":True})
        with db() as con:
            con.execute("UPDATE passport_evidence SET last_notification_sent_at=CURRENT_TIMESTAMP WHERE id=? AND telegram_id=?", (int(evidence["id"]),tid))
        logger.info("Passport evidence resend delivered: evidence_id=%s telegram_id=%s", int(evidence["id"]),tid)
        return {"ok":True,"notification_sent":True,"evidence_id":int(evidence["id"]),"message":"Уведомление повторно отправлено в Support. Новая заявка не создавалась."}
    except Exception as exc:
        logger.exception("Failed to resend passport evidence %s to support", int(evidence["id"]))
        raise HTTPException(502,"Telegram снова не доставил уведомление. Проверь EASYTRIP_SUPPORT_CHAT_ID, права бота в группе и доступность Telegram.") from exc

@app.post("/api/admin/passport/evidence/{evidence_id}")
def review_passport_evidence(evidence_id: int, decision: str, x_passport_review_token: Optional[str]=Header(default=None)):
    """Private moderation endpoint. Configure PASSPORT_REVIEW_TOKEN in Render."""
    if not PASSPORT_REVIEW_TOKEN or not x_passport_review_token or not hmac.compare_digest(PASSPORT_REVIEW_TOKEN,x_passport_review_token):
        raise HTTPException(403,"Review access denied")
    if decision not in ("verified","rejected"):
        raise HTTPException(400,"Decision must be verified or rejected")
    try:
        return review_passport_evidence_record(evidence_id, decision)
    except LookupError:
        raise HTTPException(404,"Evidence not found")

@app.get("/api/passport/map")
def passport_map(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); tid=int(u["id"])
    with db() as con:
        rows=[dict(r) for r in con.execute("SELECT country,city,status,trip_type,start_date,end_date FROM passport_trips WHERE telegram_id=?",(tid,))]
    return {"places":rows}


def create_aviasales_partner_link(destination_url: str, sub_id: str = "easytrip_flights"):
    """Convert an Aviasales deep link into a Travelpayouts affiliate link.

    If marker/TRS are not configured, return the normal destination URL and
    explicitly mark it as non-affiliate; never fabricate a partner URL.
    """
    if not TRAVELPAYOUTS_MARKER or not TRAVELPAYOUTS_TRS:
        return destination_url, False
    try:
        trs = int(TRAVELPAYOUTS_TRS)
        marker = int(TRAVELPAYOUTS_MARKER)
    except ValueError:
        logger.error("Travelpayouts marker/TRS must be numeric")
        return destination_url, False

    body = {
        "trs": trs,
        "marker": marker,
        "shorten": True,
        "links": [{"url": destination_url, "sub_id": sub_id}],
    }
    request = Request(
        "https://api.travelpayouts.com/links/v1/create",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "X-Access-Token": TRAVELPAYOUTS_TOKEN,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
        links = (((payload or {}).get("result") or {}).get("links") or [])
        if links and links[0].get("code") == "success" and links[0].get("partner_url"):
            return links[0]["partner_url"], True
        logger.warning("Travelpayouts link conversion failed: %s", (links[0].get("message") if links else "empty response"))
    except Exception as exc:
        logger.warning("Travelpayouts link conversion unavailable: %s", type(exc).__name__)
    return destination_url, False


class OstrovokDeepLinkPayload(BaseModel):
    destination_url: str
    city: str
    checkin: str
    checkout: str
    guests: int = 1
    sub_id: str = "easytrip_ostrovok"

@app.post("/api/ostrovok/deeplink")
def create_ostrovok_deeplink(payload: OstrovokDeepLinkPayload, x_telegram_init_data: Optional[str] = Header(default=None)):
    """Create a Travelpayouts deep link to a city/date-specific Ostrovok search page."""
    telegram_user(x_telegram_init_data)
    from urllib.parse import urlparse
    parsed = urlparse(payload.destination_url)
    if parsed.scheme != "https" or parsed.netloc not in ("ostrovok.ru", "www.ostrovok.ru"):
        raise HTTPException(400, "Destination must be an Ostrovok HTTPS URL")
    if not payload.city.strip() or len(payload.city) > 100:
        raise HTTPException(400, "City is invalid")
    try:
        from datetime import date
        checkin = date.fromisoformat(payload.checkin)
        checkout = date.fromisoformat(payload.checkout)
    except ValueError:
        raise HTTPException(400, "Dates must use YYYY-MM-DD format")
    if checkout <= checkin:
        raise HTTPException(400, "Checkout must be later than checkin")
    if not 1 <= int(payload.guests) <= 20:
        raise HTTPException(400, "Guests must be between 1 and 20")
    if not TRAVELPAYOUTS_TOKEN or not TRAVELPAYOUTS_MARKER or not TRAVELPAYOUTS_TRS:
        return {"destination_url": payload.destination_url, "partner_url": payload.destination_url, "is_affiliate": False, "reason": "Travelpayouts token, marker or TRS is not configured"}
    partner_url, is_affiliate = create_aviasales_partner_link(payload.destination_url, (payload.sub_id or "easytrip_ostrovok")[:80])
    return {"destination_url": payload.destination_url, "partner_url": partner_url, "is_affiliate": is_affiliate}




class PartnerDeepLinkPayload(BaseModel):
    destination_url: str
    provider: str
    sub_id: str = "easytrip_partner"


@app.post("/api/partner/deeplink")
def create_partner_deeplink(payload: PartnerDeepLinkPayload, x_telegram_init_data: Optional[str] = Header(default=None)):
    """Create a tracked Travelpayouts deeplink for an allow-listed provider destination."""
    telegram_user(x_telegram_init_data)
    from urllib.parse import urlparse
    allowed_hosts = {
        "level": {"level.travel", "www.level.travel"},
    }
    hosts = allowed_hosts.get(payload.provider)
    parsed = urlparse(payload.destination_url)
    hostname = (parsed.hostname or "").lower()
    host_ok = hostname in (hosts or set())
    if payload.provider == "level":
        host_ok = hostname == "level.travel" or hostname.endswith(".level.travel")
    if not hosts or parsed.scheme != "https" or not host_ok:
        raise HTTPException(400, "Provider or destination URL is not allowed")
    if len(payload.destination_url) > 2000:
        raise HTTPException(400, "Destination URL is too long")
    partner_url, is_affiliate = create_aviasales_partner_link(
        payload.destination_url, (payload.sub_id or "easytrip_partner")[:80]
    )
    return {"destination_url": payload.destination_url, "partner_url": partner_url, "is_affiliate": is_affiliate}


@app.get("/api/flights/search")
def search_flights(
    origin: str,
    destination: str,
    departure_at: Optional[str] = None,
    return_at: Optional[str] = None,
    currency: str = "rub",
    adults: int = 1,
    children: int = 0,
    infants: int = 0,
    limit: int = 10,
    x_telegram_init_data: Optional[str] = Header(default=None),
):
    """Return date-matched cached Aviasales ticket records, with partner links when configured."""
    telegram_user(x_telegram_init_data)
    if not TRAVELPAYOUTS_TOKEN:
        raise HTTPException(503, "Travelpayouts API token is not configured")
    origin = origin.strip().upper()
    destination = destination.strip().upper()
    if len(origin) != 3 or len(destination) != 3 or not origin.isalpha() or not destination.isalpha():
        raise HTTPException(400, "Origin and destination must be valid 3-letter IATA codes")
    if origin == destination:
        raise HTTPException(400, "Origin and destination must be different")
    for field_name, value in (("departure_at", departure_at), ("return_at", return_at)):
        if value:
            try:
                from datetime import date
                date.fromisoformat(value)
            except ValueError:
                raise HTTPException(400, f"{field_name} must use YYYY-MM-DD format")
    if departure_at and return_at and return_at < departure_at:
        raise HTTPException(400, "Return date cannot be earlier than departure date")

    limit = max(1, min(int(limit), 30))
    adults = max(1, min(int(adults), 9))
    children = max(0, min(int(children), 6))
    infants = max(0, min(int(infants), 6))
    if adults + children > 9 or infants > adults:
        raise HTTPException(400, "Passenger group must have 1-9 adults, up to 6 children, and no more infants than adults")
    params = {
        "origin": origin,
        "destination": destination,
        "currency": currency.lower(),
        "departure_at": departure_at or "",
        "return_at": return_at or "",
        "one_way": "false" if return_at else "true",
        "direct": "false",
        "market": "ru",
        "limit": 100,
        "page": 1,
        "sorting": "price",
    }
    params = {key: value for key, value in params.items() if value != ""}
    url = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates?" + urlencode(params)
    request = Request(
        url,
        headers={"X-Access-Token": TRAVELPAYOUTS_TOKEN, "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=18) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise HTTPException(502, "Aviasales authorization failed. Check the Travelpayouts API token and program access.")
        if exc.code == 429:
            raise HTTPException(503, "Aviasales rate limit reached. Please try again later.")
        raise HTTPException(502, f"Aviasales API returned HTTP {exc.code}")
    except (URLError, TimeoutError):
        raise HTTPException(502, "Could not connect to Aviasales API")
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(502, "Aviasales returned an invalid response")

    if payload.get("error") or payload.get("success") is False:
        raise HTTPException(502, "Aviasales API error: " + str(payload.get("error") or "request failed")[:200])

    records = payload.get("data") or []
    results = []
    from datetime import datetime
    from urllib.parse import urljoin
    for item in records:
        departure_value = item.get("departure_at") or ""
        return_value = item.get("return_at") or ""
        try:
            actual_departure = datetime.fromisoformat(departure_value.replace("Z", "+00:00")).date().isoformat()
        except (ValueError, TypeError):
            continue
        if departure_at and actual_departure != departure_at:
            continue
        if return_at:
            try:
                actual_return = datetime.fromisoformat(return_value.replace("Z", "+00:00")).date().isoformat()
            except (ValueError, TypeError):
                continue
            if actual_return != return_at:
                continue
        elif return_value:
            # A one-way search must not accidentally show a return itinerary.
            continue

        # Aviasales cached offer deep links are for a single cached fare.
        # For a party, build a route search URL with the documented passenger
        # suffix: adults + children + infants. This preserves party composition,
        # while the exact cached offer is retained for a single adult only.
        raw_link = item.get("link")
        from datetime import date as _date
        def ddmm(value):
            try:
                return _date.fromisoformat(value).strftime("%d%m")
            except (TypeError, ValueError):
                return ""
        # Keep two distinct destinations: the cached specific fare (if Aviasales
        # supplied its ticket deep link) and a passenger-count-aware route search.
        # A cached fare may be based on one seat; Aviasales must revalidate group pricing.
        offer_ticket_url = urljoin("https://www.aviasales.ru/", raw_link) if raw_link else ""
        offer_partner_url, offer_is_affiliate = (create_aviasales_partner_link(
            offer_ticket_url,
            sub_id="easytrip_offer_" + origin.lower() + "_" + destination.lower(),
        ) if offer_ticket_url else ("", False))
        if adults == 1 and children == 0 and infants == 0 and offer_ticket_url:
            ticket_url = offer_ticket_url
            partner_url = offer_partner_url
            is_affiliate = offer_is_affiliate
            link_type = "cached_offer"
        else:
            passenger_suffix = str(adults) + (str(children) if children else "") + (str(infants) if infants else "")
            ticket_url = "https://www.aviasales.ru/search/" + origin + ddmm(departure_at) + destination + (ddmm(return_at) if return_at else "") + passenger_suffix
            partner_url, is_affiliate = create_aviasales_partner_link(
                ticket_url,
                sub_id="easytrip_group_" + origin.lower() + "_" + destination.lower(),
            )
            link_type = "route_search_party"
        results.append({
            "origin": item.get("origin") or origin,
            "destination": item.get("destination") or destination,
            "origin_airport": item.get("origin_airport"),
            "destination_airport": item.get("destination_airport"),
            "price": item.get("price"),
            "currency": payload.get("currency", currency.lower()),
            "airline": item.get("airline"),
            "airline_name": item.get("airline_name"),
            "flight_number": item.get("flight_number"),
            "return_airline": item.get("return_airline"),
            "return_airline_name": item.get("return_airline_name"),
            "return_flight_number": item.get("return_flight_number"),
            "departure_at": departure_value,
            "return_at": return_value,
            "transfers": item.get("transfers"),
            "return_transfers": item.get("return_transfers"),
            "duration": item.get("duration"),
            "duration_to": item.get("duration_to"),
            "duration_back": item.get("duration_back"),
            "ticket_url": ticket_url,
            "partner_url": partner_url,
            "offer_ticket_url": offer_ticket_url,
            "offer_partner_url": offer_partner_url,
            "offer_is_affiliate_link": offer_is_affiliate,
            "group_search_url": ticket_url if link_type == "route_search_party" else "",
            "link_type": link_type,
            "is_affiliate_link": is_affiliate,
            "is_cached_reference": True,
            "is_bookable_offer": False,
        })

    results.sort(key=lambda item: float(item.get("price") or 0))
    results = results[:limit]
    return {
        "success": bool(payload.get("success", True)),
        "cached": True,
        "cache_window_hours": 48,
        "currency": payload.get("currency", currency.lower()),
        "results": results,
        "count": len(results),
        "requested_dates": {"departure_at": departure_at, "return_at": return_at},
        "has_exact_date_match": bool(results),
        "affiliate_link_configured": bool(TRAVELPAYOUTS_MARKER and TRAVELPAYOUTS_TRS),
        "notice": "Предложения найдены в кэше Aviasales за последние 48 часов. Для выбранного рейса передаётся ссылка конкретного предложения, если она предоставлена Aviasales; для группы также доступен отдельный поиск с количеством взрослых, детей и младенцев. Кэш-цена не гарантирует доступность мест и итоговую стоимость группы — проверь тариф на Aviasales.",
    }
