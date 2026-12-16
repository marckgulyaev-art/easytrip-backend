# Remove Tutu deeplink support

- Removed Tutu from the provider allow-list for the partner deeplink endpoint.
- Existing Aviasales, Ostrovok, Yandex, Level.Travel and Travelata integrations are unchanged.


Correction: remove only Tutu. Keep the per-flight group search button "Поиск Aviasales" for trips with more than one passenger. The Mini App renders this button as `.flight-group-search-btn` and routes it through `openProviderFlightSearch()` with the selected origin, destination, departure/return dates, and passenger counts.
