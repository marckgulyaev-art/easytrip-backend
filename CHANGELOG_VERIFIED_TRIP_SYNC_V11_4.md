# EasyTrip Backend v11.4 — verified trip synchronization

- When Support approves passport evidence, convert the associated trip from planned to historical and mark it verified.
- Synchronize verified countries into the legacy visited-country and stamp tables used by profile counters and lists.
- Recalculate the user's verified trip count after approval.
- Keep reward issuance idempotent through the existing passport reward ledger.
