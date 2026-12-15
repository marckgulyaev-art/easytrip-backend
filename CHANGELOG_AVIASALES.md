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

## Aviasales offer-link alignment
- Preserve the offer URL returned by Aviasales Data API and pass it through Travelpayouts Partner Links API when configured.
- When Aviasales does not return an offer URL, build a route-search fallback with the exact requested dates and passenger count; mark it as a fallback rather than a specific cached offer.
- Return explicit link type and optional outbound/return airline metadata to the Mini App.
- Keep cached-price and availability limitations explicit.
\n## Passenger count in Aviasales links\n- For searches with more than one adult, ignore cached offer deep links that default to one passenger and generate a route-search deep link with the selected adult count.\n- Keep exact cached offer links for single-adult searches.\n
## Restore selected Aviasales offer deep links
- Prefer the cached offer deep link for all passenger counts so users land on the selected offer/tariff page.
- Fall back to a date- and passenger-specific route search only when the API provides no offer link.


## Passenger-group deep links
- `/api/flights/search` now accepts `adults`, `children`, and `infants` and validates the Aviasales passenger limits.
- Single-adult searches retain the cached offer deep link. Multi-passenger searches receive an Aviasales route-search deep link containing the adult, child, and infant counts, converted to a Travelpayouts partner link when configured.
- The cached Data API fare remains an adult-oriented price reference; child and infant fares are not calculated by multiplying the adult cache price.


## Update — remove Yandex hotel API (2026-12-15)
- Removed dormant Yandex Travel OAuth configuration and hotel-search endpoints. EasyTrip no longer calls or presents Yandex Travel as a hotel provider.
- Aviasales search behavior and passenger-aware outbound links remain unchanged.
- Ostrovok is currently handled through its affiliate handoff in Mini App; no Ostrovok API credentials or live hotel inventory are assumed.
