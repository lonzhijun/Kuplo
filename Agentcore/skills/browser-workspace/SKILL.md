---
name: browser-workspace
description: >-
  Use the user's existing browser via Playwright for any website task: Instagram, X, TikTok,
  LinkedIn, communities, search, profiles, inboxes, messages, forms and any other web interface.
  This is the default browser execution path and reuses website login sessions.
---

# Browser workspace

Use the Playwright-backed local browser workspace, not a platform API or an Instagram-specific scraper. Reuse the browser's selected tabs and existing login. Each website can look different: inspect it, then decide the next real action. A reachable page does not prove every action is supported.

Call the local helper below. It returns actual Playwright output and fresh page snapshots. The runtime supplies the local endpoint and browser session; do not ask the user for site credentials or API tokens.

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-status
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser --data '{"action":"tab-list"}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser --data '{"action":"tab-select","args":["0"]}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser --data '{"action":"snapshot"}'
```

For a requested webpage task, when browser-status is disconnected, try browser-start before asking the user to open anything. Provide the task's known starting URL, or omit it when unknown. The managed browser keeps its own persistent profile. It can run in the background without a visible window; browser commands still work. Do not activate the desktop or switch it to a visible window during automatic work. A human can explicitly open its window from 工作环境 or the verification handoff. If the result remains disconnected because the user chose their existing browser or stopped browser use, preserve the task and point to 工作环境 → 浏览器 to reconnect. The service never copies Chrome profiles or exports cookies.

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-start --data '{"url":"<actual task URL>"}'
```

If a command reports that the managed browser closed, call browser-start with the original task URL and take a fresh snapshot before continuing. A browser can close immediately after a click. For a send, post, or submission, verify whether the previous action took effect before deciding what to do next.

## Execute from observed page state

Use refs from the latest snapshot. Re-snapshot after navigation or DOM changes. Useful actions: goto, tab-new, tab-select, snapshot, find, click, fill, press, hover, select, go-back, go-forward, reload. The args field is a JSON list of strings. For example, only after observing the actual refs:

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser --data '{"action":"goto","args":["<actual https URL>"]}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser --data '{"action":"fill","args":["<fresh ref>","<user requested text>"]}'
```

Read text and context via snapshot; use eval only for targeted DOM extraction when necessary. Do not read credentials, cookies or unrelated tabs. Do not guess handles, messages, follower counts or sender identity. Do not close user tabs. A click succeeding is not evidence that a message was sent.

## Human takeover

At a login page, CAPTCHA, 2FA or browser permission step, call browser-handoff with the actual URL and a short action the user needs to complete. Stop browser commands and finish the turn with the required action. Do not also ask a redundant confirmation question. The user clicks「我已完成，继续原任务」in the UI, which resumes the same task; then take a fresh snapshot and continue.

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-handoff --data '{"reason":"请在原网页完成登录，完成后点击继续","url":"<actual page URL>"}'
```

## Save observed results and drafts

Persist actual visible conversation context so it appears in 私信, irrespective of platform. Use the actual conversation URL, actual recipient, and messages with from=creator|studio, text, and at when visible. Unknown timestamps stay absent.

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-thread --data '{"url":"<actual conversation URL>","recipient":"<verified handle>","messages":[{"from":"creator","text":"<actual visible text>"}]}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-reply --data '{"id":"<returned thread id>","revision":"<returned revision>","text":"<draft>"}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action browser-creators --data '{"rows":[{"handle":"<verified handle>","url":"<actual profile URL>","followers":12345}]}'
```

Never use the placeholder data or example follower count as a real result. Save creator facts only after observing them. Platform derives from profile URL. You can continue shortlisting and writing review drafts with creator-outreach when requested.

The browser-thread and browser-reply responses are the saved records. Once the response contains the observed messages or requested draft, report the result. Use the configured workflow helper for the current workspace.

## Sending

Send when the task calls for it: an autopilot round (prompt starts with 【自动值班】), or a user task that asks you to reply, follow up or reach out. The playbook and knowledge base define what may be said; inside that scope send directly, without asking for confirmation. Prefer `fill` (fresh ref, complete text) to enter a prepared reply in one operation, preserving newlines. Never overwrite an unexpected existing draft. Snapshot and verify the exact draft before pressing Enter; snapshot again to confirm it appeared in the conversation. `type-human` remains a compatibility option for editors that reject bulk entry. Before falling back, inspect the current draft and sent messages so a partial entry or uncertain send cannot cause duplicate text or a duplicate message. Neither input method guarantees that a platform will not detect automation.

Before sending, re-read the live conversation and verify the recipient. If they wrote something new since the reply was written, reply to the new message instead (in autopilot: requeue the job). After sending, verify the new message visibly exists before reporting it as sent. Never mark sent from a button click or timeout alone, and never resend an uncertain message without checking whether it already appeared.

## Contact lookup and background operation

For a named recipient, search existing contacts and inbox conversations first. An explicit empty result or two unsuccessful contact lookups ends this attempt: report that no message was sent and offer global search, an adjusted account, or deferral. In autopilot, report duty-sent with ok=false and blocker=contact_not_found. Never expand to profile/global search without the user's explicit choice (search_scope=global).

Automated work stays in the managed background browser. Never use desktop mouse/keyboard automation, OS activation, foreground windows or an alternate GUI driver to recover a failed browser action. Report the blocker instead. A visible window is reserved for the user's explicit takeover or login/verification. After the user hands control back, resume in background mode. A user stop immediately revokes further automatic commands; never retry through another browser or tool.
