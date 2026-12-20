# EasyTrip Support backend

- Added authenticated support ticket creation and per-user ticket history.
- Added private operator-group forwarding through the existing Telegram webhook.
- Operators reply to the original ticket message; the bot forwards the answer to the user's private chat.
- Added `/supportid` helper to reveal the Telegram group ID for Render configuration.
- Configure `EASYTRIP_SUPPORT_CHAT_ID` only after creating the private group.
