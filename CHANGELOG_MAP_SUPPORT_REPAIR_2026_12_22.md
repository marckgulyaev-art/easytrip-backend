# Support delivery repair — 2026-12-22

- Passport evidence and support ticket endpoints now return HTTP 502 when Telegram does not deliver the notification.
- This prevents the Mini App from displaying a false success state when the support group did not receive the request.
- Requests remain stored for retry/diagnostics; no private photos, tickets, or GPS are collected by the publication/self-attestation flow.
