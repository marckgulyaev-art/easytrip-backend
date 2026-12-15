# Ostrovok partner deep links

- Added POST /api/ostrovok/deeplink.
- Validates destination host, dates and guest count.
- Uses the existing Travelpayouts Partner Links API credentials (TRAVELPAYOUTS_TOKEN, TRAVELPAYOUTS_MARKER, TRAVELPAYOUTS_TRS) to create a deep link to the requested Ostrovok city/date search page.
- Returns an explicit non-affiliate result if credentials are missing or conversion fails.
