# Aviasales Data API integration

- Added authenticated `GET /api/flights/search` endpoint.
- Travelpayouts API token is read only from `TRAVELPAYOUTS_TOKEN` on the backend.
- The endpoint requests cached Aviasales prices and returns normalized results.
- Added timeout and readable handling for authorization, rate-limit, network and provider errors.
- Added Render environment placeholders for `TRAVELPAYOUTS_TOKEN` and `TRAVELPAYOUTS_MARKER`.
- Mini App flight search form now requests cached prices and displays them; it keeps a fallback link to Aviasales.

Important: this uses Aviasales Data API cached prices, not live inventory. Prices must be checked again with the seller before purchase. The marker is currently only detected/configuration-checked; affiliate attribution on the outbound link needs a separately verified URL format and should be completed before relying on commission tracking.
