# Aviasales integration updates

## Current flight search
- Replaced the broad `week-matrix` lookup with `aviasales/v3/prices_for_dates`, which returns date-oriented cached flight records and a ticket/search link.
- Requests exact selected departure and (when provided) return dates; backend independently filters returned timestamps to those exact calendar dates so automatic nearby-date fallback is never displayed as a match.
- Returns airline, flight number, airports, transfers, duration and the provider link when present.
- Data API results remain cached references, not live inventory or a booking confirmation. The Mini App states this clearly.
- Added Travelpayouts Partner Links API conversion when `TRAVELPAYOUTS_MARKER` and `TRAVELPAYOUTS_TRS` are configured. If conversion is unavailable, the backend returns the ordinary Aviasales URL and flags it as non-affiliate.
- Added `TRAVELPAYOUTS_TRS` to Render environment configuration.
- Mini App opens the returned Aviasales deep link for the specific cached result; fallback route links use Aviasales' documented `DDMM` route format.
- Removed generic destination price ranges, the invented percentage split of budget into flight/hotel/food, and the misleading flight-duration dash. The card now says trip cost is not calculated until real supplier data is available.
- Clarified that cached fare price is per ticket and the final total for all passengers must be checked with the seller.

## Important limitations
- Aviasales Data API uses cached data (the `prices_for_dates` method documents data from the previous 48 hours).
- A returned link can lead to an Aviasales result/search page; it does not guarantee that the exact fare is still available or bookable.
- Live search API access is a separate product with separate eligibility requirements.
