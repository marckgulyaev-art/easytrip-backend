# Telegram bot menu and webhook setup (EasyTrip)

The backend handles `/start`, `/app`, `/help`, plus the persistent chat-menu actions. The travel questionnaire remains in the Mini App; the legacy Telegram ConversationHandler is not used.

## Bot experience

- First `/start`: welcome message, persistent keyboard, and Telegram's bottom Web App menu button.
- Repeated `/start`: short “С возвращением” message.
- `/app`: inline button to open EasyTrip.
- `/help`: help text and commands.
- Persistent keyboard: “Открыть EasyTrip”, “Возможности”, “Помощь”, “Мой профиль”, “Поддержка”.
- “Мой профиль” points users to the profile/passport section inside the Mini App; it currently opens the app's main URL.
- “Поддержка” honestly reports that the support channel is still being configured; no support account or admin chat ID has been invented.

## Render environment variables

Keep the existing `BOT_TOKEN` value unchanged. Configure:

- `MINI_APP_URL` = `https://marckgulyaev-art.github.io/easytrip-miniapp/`
- `TELEGRAM_WEBHOOK_URL` = `https://YOUR-RENDER-SERVICE.onrender.com/telegram/webhook`
- `TELEGRAM_WEBHOOK_SECRET` = a random secret of at least 32 characters
- `TELEGRAM_WEBHOOK_SETUP_TOKEN` = a separate random admin secret

Do not send secrets in chat or commit them to GitHub.

## Apply after deployment

1. Deploy the updated backend. Existing webhook delivery continues during the deploy.
2. Call the protected setup endpoint again to refresh Telegram's command list and Web App menu button. Use PowerShell:

```powershell
$setupToken = Read-Host "Вставь TELEGRAM_WEBHOOK_SETUP_TOKEN из Render"
$headers = @{"X-Webhook-Setup-Token" = $setupToken}
Invoke-RestMethod -Method Post -Uri "https://YOUR-RENDER-SERVICE.onrender.com/telegram/setup-webhook" -Headers $headers
```

3. Test `/start`, `/app`, `/help` and the persistent keyboard in a private Telegram chat.

## Security

The webhook endpoint validates Telegram's `X-Telegram-Bot-Api-Secret-Token` header. The setup endpoint has a separate secret header. Neither secret nor the bot token is logged.
