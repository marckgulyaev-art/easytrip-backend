# Support conversation and Mini App deep-link fix v1.4

- Persist operator replies after successful Telegram delivery in `support_ticket_replies`.
- Return replies in the authenticated `/api/support/tickets` response, scoped to the authenticated Telegram user.
- Extend Mini App support navigation parsing to accept Telegram `tgWebAppStartParam`, `startapp`, URL hash parameters, and `initDataUnsafe.start_param`.
- Render operator replies in each ticket inside the Mini App support history.

Existing support tickets remain compatible; the replies table is created automatically at startup.
