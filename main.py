import os, json, hmac, hashlib, time, sqlite3, logging
from urllib.parse import parse_qsl
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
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
YANDEX_TRAVEL_OAUTH_TOKEN = os.getenv("YANDEX_TRAVEL_OAUTH_TOKEN", "").strip()
YANDEX_TRAVEL_AFFILIATE_CLID = os.getenv("YANDEX_TRAVEL_AFFILIATE_CLID", "").strip()
app = FastAPI(title="EasyTrip API", version="0.2.0")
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
@app.get("/api/profile")
def profile(x_telegram_init_data: Optional[str]=Header(default=None)):
    u=telegram_user(x_telegram_init_data); user=upsert_user(u); countries=user_countries(user["telegram_id"]); xp=user["xp"]
    favs=user_favorites(user["telegram_id"])
    return {"user":{"id":user["telegram_id"],"first_name":user["first_name"],"last_name":user["last_name"],"username":user["username"]},"xp":xp,"trips":user["trips"],"mission":user["mission"],"visited":countries,"stampList":list(dict.fromkeys(countries+user_stamps(user["telegram_id"]))),"favorites":favs,"level":level_for_xp(xp)}
@app.post("/api/stamps")
def add_stamp(payload: dict, x_telegram_init_data: Optional[str]=Header(default=None)):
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
    u=telegram_user(x_telegram_init_data); tid=int(u["id"]); upsert_user(u)
    with db() as con:
        row=con.execute("SELECT mission FROM users WHERE telegram_id=?",(tid,)).fetchone()
        mission=min(3,int(row["mission"])+1)
        if mission>int(row["mission"]): con.execute("UPDATE users SET mission=?,xp=xp+25,updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",(mission,tid))
        user=con.execute("SELECT mission,xp FROM users WHERE telegram_id=?",(tid,)).fetchone()
    return {"mission":user["mission"],"xp":user["xp"],"level":level_for_xp(user["xp"])}

@app.post("/api/countries")
def add_country(payload: CountryPayload, x_telegram_init_data: Optional[str]=Header(default=None)):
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


@app.get("/api/flights/search")
def search_flights(
    origin: str,
    destination: str,
    departure_at: Optional[str] = None,
    return_at: Optional[str] = None,
    currency: str = "rub",
    adults: int = 1,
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

        # Keep the exact cached Aviasales offer (including its t= itinerary
        # signature), but set the passenger count in the route part of the URL.
        # Travelpayouts documents the final route character as adult count.
        raw_link = item.get("link")
        if raw_link:
            from urllib.parse import urlsplit, urlunsplit
            ticket_url = urljoin("https://www.aviasales.ru/", raw_link)
            parts = urlsplit(ticket_url)
            path = parts.path
            match = re.search(r"(/search/)([A-Z0-9]+)$", path)
            if match:
                route_code = match.group(2)
                # The cached route code ends with the passenger-count digit.
                # Replace only that final digit; preserve the exact t= offer data.
                if route_code and route_code[-1].isdigit():
                    route_code = route_code[:-1] + str(adults)
                    path = match.group(1) + route_code
                    ticket_url = urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))
                    link_type = "cached_offer_with_passengers"
                else:
                    link_type = "cached_offer"
            else:
                link_type = "cached_offer"
        else:
            from datetime import date as _date
            def ddmm(value):
                try:
                    parsed = _date.fromisoformat(value)
                    return parsed.strftime("%d%m")
                except (TypeError, ValueError):
                    return ""
            ticket_url = "https://www.aviasales.ru/search/" + origin + ddmm(departure_at) + destination + (ddmm(return_at) if return_at else "") + str(adults)
            link_type = "route_search_fallback"
        partner_url, is_affiliate = create_aviasales_partner_link(
            ticket_url,
            sub_id="easytrip_" + origin.lower() + "_" + destination.lower(),
        )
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
        "notice": "Предложения найдены в кэше Aviasales за последние 48 часов. Для предложения используется ссылка из записи Aviasales, если она предоставлена API; в остальных случаях открывается поиск по тем же маршруту и датам. Состав рейса, наличие и итоговую цену необходимо перепроверить на Aviasales.",
    }


def yandex_travel_get(path: str, params: dict):
    """Call Yandex Travel partner API; credentials never leave the backend."""
    if not YANDEX_TRAVEL_OAUTH_TOKEN:
        raise HTTPException(503, "Yandex Travel API is not configured. Add YANDEX_TRAVEL_OAUTH_TOKEN in Render Environment.")
    query = dict(params)
    if YANDEX_TRAVEL_AFFILIATE_CLID:
        query["affiliate_clid"] = YANDEX_TRAVEL_AFFILIATE_CLID
    url = "https://whitelabel.travel.yandex-net.ru" + path + "?" + urlencode(query)
    request = Request(url, headers={"Authorization": "OAuth " + YANDEX_TRAVEL_OAUTH_TOKEN, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise HTTPException(502, "Yandex Travel authorization failed. Check whitelist, OAuth token and API access.")
        if exc.code == 429:
            raise HTTPException(503, "Yandex Travel API rate limit reached. Try again later.")
        raise HTTPException(502, f"Yandex Travel API returned HTTP {exc.code}")
    except (URLError, TimeoutError):
        raise HTTPException(502, "Could not connect to Yandex Travel API")
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(502, "Yandex Travel returned an invalid response")


@app.get("/api/hotels/suggest")
def suggest_yandex_hotels(q: str, x_telegram_init_data: Optional[str] = Header(default=None)):
    """Resolve a city/region to Yandex Travel geo_id before searching hotels."""
    telegram_user(x_telegram_init_data)
    query = q.strip()
    if not query or len(query) > 200:
        raise HTTPException(400, "Search query must contain 1–200 characters")
    payload = yandex_travel_get("/hotels/suggest/", {"query": query, "region_limit": 10, "hotel_limit": 0})
    return {"regions": payload.get("regions") or [], "configured": True}


@app.get("/api/hotels/search")
def search_yandex_hotels(
    geo_id: int, checkin_date: str, checkout_date: str, adults: int = 2,
    limit: int = 10, order_by: str = "relevance-desc",
    x_telegram_init_data: Optional[str] = Header(default=None),
):
    """Return available Yandex Travel hotel offers for the requested dates."""
    telegram_user(x_telegram_init_data)
    import datetime as _dt
    try:
        checkin = _dt.date.fromisoformat(checkin_date)
        checkout = _dt.date.fromisoformat(checkout_date)
    except ValueError:
        raise HTTPException(400, "Hotel dates must use YYYY-MM-DD format")
    if checkout <= checkin:
        raise HTTPException(400, "Checkout date must be later than check-in date")
    if not 1 <= adults <= 20:
        raise HTTPException(400, "Adults must be between 1 and 20")
    if order_by not in {"relevance-desc", "rating-desc", "price-asc", "price-desc"}:
        raise HTTPException(400, "Unsupported hotel sort order")
    params = {
        "geo_id": int(geo_id), "checkin_date": checkin.isoformat(),
        "checkout_date": checkout.isoformat(), "adults": adults,
        "order_by": order_by, "page_limit": max(1, min(int(limit), 30)),
        "images_limit": 3,
    }
    payload = yandex_travel_get("/hotels/search/", params)
    hotels = []
    for item in payload.get("hotel_snippets") or []:
        images = item.get("images") or []
        image_url = ""
        if images:
            image = images[0]
            template = image.get("url_template", "")
            sizes = image.get("sizes") or []
            size = next((x.get("size") for x in sizes if x.get("size") == "XXL"), None) or next((x.get("size") for x in sizes if x.get("size")), "L")
            image_url = template.replace("%s", size) if template else ""
        offers = item.get("top_offers") or []
        offer = offers[0] if offers else {}
        price = (offer.get("price") or {})
        location = item.get("location") or {}
        settlement = location.get("settlement") or {}
        hotels.append({
            "hotel_id": str(item.get("hotel_id", "")), "name": item.get("name", "Отель"),
            "city": settlement.get("name") or location.get("country_name", ""),
            "address": location.get("address", ""), "stars": item.get("stars"),
            "rating": item.get("rating"), "reviews": item.get("total_review_count", 0),
            "image_url": image_url, "price": price.get("value"),
            "currency": price.get("currency", "RUB"),
            "meal": (offer.get("meal_type") or {}).get("name"),
            "cancellation": (offer.get("cancellation") or {}).get("refund_type"),
            "url": item.get("landing_url", ""),
        })
    return {"success": True, "complete": bool(payload.get("complete", False)), "results": hotels, "count": len(hotels), "next_page_token": payload.get("next_page_token"), "notice": "Цены и наличие могут измениться до завершения бронирования на стороне Яндекс Путешествий."}
