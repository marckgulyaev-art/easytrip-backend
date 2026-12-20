# EasyTrip backend + Mini App (обновлённая версия)

## Что синхронизируется с сервером
- Telegram-профиль пользователя
- XP и уровень
- Посещённые страны
- Полученные штампы (теперь сохраняются отдельно и не пропадают после перезапуска Mini App)
- Прогресс задания недели (до 3 отметок)
- Избранные направления: добавление и удаление

## API
- `GET /health` — статус сервиса
- `GET /api/profile` — профиль пользователя
- `POST /api/countries` — добавить страну (+150 XP)
- `POST /api/stamps` — получить штамп (+100 XP, защита от повторного начисления)
- `POST /api/mission` — отметить прогресс задания (+25 XP, максимум 3)
- `POST /api/xp?xp=...` — начислить XP (служебный endpoint)
- `GET/POST /api/favorites` — избранное
- `DELETE /api/favorites/{id}` — удалить из избранного
- `GET /api/flights/search` — поиск кэшированных цен Aviasales (требует Telegram initData)
- `GET /api/hotels/search` — доступные отели и предложения Яндекс Путешествий


## Render
В Render Environment должны быть:
- `BOT_TOKEN` — токен бота (секрет, не коммитить)
- `DATABASE_PATH` — `/var/data/easytrip.db`
- `ALLOWED_ORIGINS` — origin GitHub Pages Mini App, без завершающего `/`
- `TRAVELPAYOUTS_TOKEN` — API Token Travelpayouts (секрет, только в Render)
- `TRAVELPAYOUTS_MARKER` — партнёрский marker Aviasales

В `render.yaml` настроен persistent disk `/var/data` (1 GB). Если тариф Render не поддерживает диск, SQLite будет временной и данные могут потеряться при redeploy.

## Mini App
Файл `easytrip-miniapp/index.html` — frontend. API URL задан в переменной `API` внутри файла.

## Важно
Проверена компиляция Python. Реальное Telegram-подключение, подпись initData и работа Render требуют теста в Telegram после deploy.

### Aviasales affiliate deep links

For automatic Travelpayouts link conversion, configure all three Render variables:
- `TRAVELPAYOUTS_TOKEN` — Travelpayouts API token.
- `TRAVELPAYOUTS_MARKER` — numeric Travelpayouts partner ID.
- `TRAVELPAYOUTS_TRS` — numeric project/traffic-source ID subscribed to Aviasales.

If marker or TRS is missing, flight search still returns ordinary Aviasales links, but those links are not guaranteed to track affiliate attribution. The backend flags this in each result (`is_affiliate_link`).

## EasyTrip Passport v2

The Passport API now stores planned trips separately from historical trips, evidence submissions, moderation status, reward grants, and an XP ledger. Historical trips entered manually remain `unverified` and do not award XP or stamps. Evidence is submitted through `POST /api/passport/evidence` and remains `pending` until reviewed. The private review endpoint is `POST /api/admin/passport/evidence/{evidence_id}?decision=verified|rejected`; configure a long random `PASSPORT_REVIEW_TOKEN` in Render and send it in `X-Passport-Review-Token`. Do not expose this token in the Mini App.

GPS coordinates supplied by a browser are treated as claims, not trusted proof. Booking references, photos and Instagram URLs are also queued for review; the app does not request Instagram passwords or claim automatic access to arbitrary Instagram content. Purchase rewards require a trusted partner postback/API integration and are not awarded merely because a user submits a link or receipt. Country stamps and achievement XP are issued server-side and are idempotent.


## Telegram bot menu (Webhook)

The Telegram bot now acts as the entry point to the Mini App. It supports `/start`, `/app`, `/help`, a persistent chat keyboard, and Telegram's Web App menu button. First-time and returning `/start` messages differ. The keyboard includes EasyTrip launch, features, help, profile, and support entries. The profile currently opens the Mini App; a direct profile deep link can be added once frontend routing supports it. The support button transparently reports that the support channel is still being configured.

After deploying an update to the bot menu, call the protected `/telegram/setup-webhook` endpoint again to refresh Telegram's command list and Web App menu button. See `TELEGRAM_WEBHOOK_SETUP.md`.

## Gamification v3 — XP, Travel Coins and quests

- `POST /api/gamification/event` records an allow-listed app action using Telegram `initData`; rewards are granted on the server and deduplicated by user/action/period or unique destination.
- `/api/profile` now returns `coins` and `gamification.daily` / `gamification.weekly` quest progress.
- Daily and weekly quest completion grants its XP and Travel Coins once per UTC period. Daily reset is 00:00 UTC; weekly reset is Monday 00:00 UTC.
- Repeated visits to the same destination do not earn repeated destination rewards. Navigation actions are limited to one reward per action per UTC day.
- Purchases are intentionally not rewarded by clicks or user-submitted receipts. Partner purchase postbacks are not yet integrated, so purchase XP/Coins remain disabled until a trusted provider confirmation is implemented.
- The event endpoint authenticates the Telegram user and allow-lists event names. As with any client-reported engagement event, it is not proof of a real booking or physical visit; passport verification remains a separate moderated workflow.


## EasyTrip Support

- Mini App support center: `POST /api/support/tickets` creates a ticket for the authenticated Telegram user; `GET /api/support/tickets` returns that user's latest tickets.
- Configure `EASYTRIP_SUPPORT_CHAT_ID` in Render with the ID of a private operator group.
- Add `@TravelloXBot` to the group and send `/supportid@TravelloXBot` to display the group's numeric ID.
- After setting the ID in Render and redeploying, new tickets are posted to the group. An operator replies to the original ticket message; the bot relays the reply to the user's private Telegram chat.
- Until the group ID is configured, tickets are safely stored but cannot be forwarded to an operator.
