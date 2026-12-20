# Support reply and passport map navigation fix

- Added a safe fallback for matching operator replies to tickets by the ticket number in the original replied-to message when the stored Telegram message ID mapping is missing.
- Kept the existing primary lookup by Telegram support message ID.
- Scoped passport tab activation and click handlers to the Passport tab bar only, preventing unrelated `data-tab` elements elsewhere in the Mini App from hijacking the map tab.
- Set passport tab buttons to `type="button"` and prevent default/bubbling on tab clicks.
