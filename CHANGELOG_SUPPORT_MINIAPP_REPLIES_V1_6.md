# Support replies from Mini App

- Added authenticated `POST /api/support/tickets/{ticket_id}/replies` endpoint.
- Ticket ownership is checked against Telegram WebApp initData before forwarding.
- Mini App messages are sent into the private support group as replies to the original ticket.
- Messages are stored in the existing support reply history and Telegram group message mapping so operators can reply to them in-thread.
