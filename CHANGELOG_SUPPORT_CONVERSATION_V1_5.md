# Support conversation v1.5

- Route customer replies to quoted EasyTrip operator messages from the private bot chat back to the original support ticket.
- Forward customer follow-ups to the configured private support group as replies to the original ticket card.
- Persist customer follow-ups with `source='user'` and restore the ticket to `in_progress`.
- Map each follow-up Telegram group message ID to its ticket so operators can reply directly to the latest customer message.
- Keep operator replies routed to the ticket owner and persisted for Mini App history.
- Create the message mapping table automatically at startup; existing tickets remain supported through the legacy message ID lookup.
