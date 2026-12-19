# Telegram menu update

- Added a persistent EasyTrip reply keyboard with launch, features, help, profile, and support actions.
- Configured Telegram command picker entries for `/start`, `/app`, and `/help`.
- Configured Telegram's bottom Web App menu button to open EasyTrip directly.
- Added first-run and returning-user welcome messages backed by a small `bot_users` table.
- Added `/features` and menu action handling; `/profile` directs users to the profile inside the Mini App.
- Kept the existing Mini App URL and webhook authentication; no questionnaire or frontend API changes.
- Support entry currently explains that the support channel is being configured; no contact address was invented.
