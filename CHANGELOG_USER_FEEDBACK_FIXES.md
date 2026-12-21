# User feedback fixes — 2026-12-21

- Weekly progress events for repeatable target actions are now recorded per ISO week, while XP/Coins for those actions remain one-time per user/target.
- Added a migration that backfills the unique-reward ledger from existing gamification events to prevent historical rewards from being paid again.
- Club redemption now returns authoritative ownership and balance data; repeating a redemption returns the existing owned reward without charging again.
- Redemption is kept in one SQLite transaction and the endpoint returns the saved inventory record.
