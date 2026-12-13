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
- `GET /api/hotels/suggest?q=...` — поиск региона/города в Яндекс Путешествиях
- `GET /api/hotels/search` — доступные отели и предложения Яндекс Путешествий

Все пользовательские API требуют заголовок `X-Telegram-Init-Data` и проверяют подпись Telegram. Для поиска отелей дополнительно нужен доступ к API партнёрской сети Яндекс Путешествий и переменная `YANDEX_TRAVEL_OAUTH_TOKEN`.

## Render
В Render Environment должны быть:
- `BOT_TOKEN` — токен бота (секрет, не коммитить)
- `DATABASE_PATH` — `/var/data/easytrip.db`
- `ALLOWED_ORIGINS` — origin GitHub Pages Mini App, без завершающего `/`
- `TRAVELPAYOUTS_TOKEN` — API Token Travelpayouts (секрет, только в Render)
- `TRAVELPAYOUTS_MARKER` — партнёрский marker Aviasales
- `YANDEX_TRAVEL_OAUTH_TOKEN` — OAuth-токен API партнёрской сети Яндекс Путешествий (секрет, только в Render)
- `YANDEX_TRAVEL_AFFILIATE_CLID` — affiliate_clid площадки Яндекс Путешествий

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
