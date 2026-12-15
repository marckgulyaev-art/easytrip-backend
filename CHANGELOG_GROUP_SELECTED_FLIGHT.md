# Group passenger selected-flight handoff

- Preserve Aviasales' cached ticket deep link separately from the passenger-count-aware group route search.
- Generate a Travelpayouts affiliate link for the cached ticket deep link when the partner-link API is configured.
- Return both destinations so the Mini App can offer the selected cached fare and a group-search fallback.
- Cached prices remain indicative; Aviasales must revalidate availability and the final group fare.
