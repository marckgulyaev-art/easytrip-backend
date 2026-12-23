# Passport moderation buttons — v11.3

- Added inline Telegram Support buttons: Confirm and Reject.
- Only Telegram group administrators can use moderation buttons.
- Button actions use the same server-side review logic as the protected admin endpoint.
- Decisions are idempotent; repeated clicks cannot award rewards twice.
- Confirmation adds the country to the passport and grants the existing one-time stamp reward.
- The bot notifies the user of the decision and removes buttons after review.
- The protected HTTP moderation endpoint remains available and uses PASSPORT_REVIEW_TOKEN.
