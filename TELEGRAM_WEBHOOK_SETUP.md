# Telegram bot webhook setup (EasyTrip)

The backend now handles only `/start`, `/app`, and `/help`. The travel questionnaire remains in the Mini App; the legacy Telegram ConversationHandler is not used by this webhook.

## Render environment variables

Keep the existing `BOT_TOKEN` value unchanged. Add/set:

- `MINI_APP_URL` = `https://marckgulyaev-art.github.io/easytrip-miniapp/`
- `TELEGRAM_WEBHOOK_URL` = `https://YOUR-RENDER-SERVICE.onrender.com/telegram/webhook` (replace with the actual service hostname)
- `TELEGRAM_WEBHOOK_SECRET` = a random secret of at least 32 characters
- `TELEGRAM_WEBHOOK_SETUP_TOKEN` = a separate random admin secret

Generate two different secrets locally with Python:

```python
import secrets
print(secrets.token_urlsafe(32))
print(secrets.token_urlsafe(32))
```

Do not send either secret in chat or commit them to GitHub.

## Safe cutover sequence

1. Deploy this backend change while the existing local bot polling process is still available. Do not call the setup endpoint yet.
2. Check `https://YOUR-RENDER-SERVICE.onrender.com/health` returns `{"status":"ok","service":"EasyTrip API"}`.
3. Stop the local bot process (`Ctrl+C`). Polling and webhook must not run simultaneously for the same bot token.
4. Register the webhook by sending an empty POST request to `/telegram/setup-webhook` with header `X-Webhook-Setup-Token: <TELEGRAM_WEBHOOK_SETUP_TOKEN>`.
5. Test `/start`, `/app`, and `/help` in a private Telegram chat.

If the webhook test fails, remove the webhook with Telegram's `deleteWebhook` method (do not drop pending updates), then restart the local polling bot. Do not delete or rotate `BOT_TOKEN`.

## Security

The webhook endpoint validates Telegram's `X-Telegram-Bot-Api-Secret-Token` header. The setup endpoint has a separate secret header. Neither secret nor the bot token is logged.
