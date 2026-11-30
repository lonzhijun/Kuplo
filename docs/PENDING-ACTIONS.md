# Pending-action routing

A pending item is an action, not a link to another pending list. Homepage, needs-you overview and duty handoff rows use the shared `handoff-actions.js` dispatcher and `/api/handoffs/open`.

- Browser verification carries both task ID and optional chat ID. The server validates the current or parked handoff, opens its exact URL in the original browser and brings that tab forward. Inbox setup has no chat ID; it opens its login browser and the inbox guide instead of an empty chat.
- A human DM review resolves its canonical archive key on the server and opens that record's saved conversation URL in the work browser. A `conversation-review:<key>` handoff reserves the browser while the person works. Background scans cannot replace the conversation. Handback through either the duty action or browser panel releases the matching reservation and returns the conversation to the duty workflow. The reservation does not create a duplicate pending item.
- Invalid/stale records and a browser occupied by another task produce an error in place. They do not fall back to home, create chats, resolve unrelated records, send messages or resume agents automatically.

Related paths checked: homepage/overview reciprocal links, duty manual rows, active and parked browser verification, exact tab selection versus parent inbox URLs, browser-panel resume, original-chat permission controls, model configuration return and dossier selection. Original-chat approvals retain their existing task target; model setup retains its saved resume context; archive selection retains the same filtered archive page. This is a review of these navigation and handoff flows, not a proof against every possible model/tool reasoning loop.

Validation includes real clicks from homepage and overview for the chatless inbox-login handoff, plus regression coverage for exact conversation selection, parked verification restoration without agent dispatch, stale-task rejection, manual browser reservation/handback, and client errors without list navigation. No private messages were sent for validation.
