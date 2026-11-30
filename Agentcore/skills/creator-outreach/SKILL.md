---
name: creator-outreach
description: Draft an outreach DM or email for creators already in the local index. Use when the user asks to write a collab message, follow-up, or email to specific creators by handle.
---

# creator-outreach

Writes drafts only. Nothing is sent; sending stays in the console / mailbox.

## Run

    python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/outreach.py" --handles <用户指定的创作者> --channel dm --brief "<用户提供的合作背景>"

Add `--channel email` for an email (needs a stored email address). Add `--json` when you want to format results yourself.

## Rules

- Only draft for handles the user named or that came from `creator-search`; never invent handles or addresses.
- If a handle is missing from the index, say so and offer to run `creator-search` first.
- Do not claim you sent anything.
- Keep the user's brand/city/offer from the workspace settings; the script reads them.

## Finish local steps for the user

Use the local workflow helper for confirmed brand facts, knowledge drafts, shortlists and review drafts. These actions do not send anything. Do not ask the user to copy text between pages or enter facts already present in the conversation/configuration.

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action context
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action brand --data '{"brand":"<user supplied>","offer":"<user supplied>"}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action document --data '{"name":"<title>.md","content":"<draft>","kind":"knowledge"}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action shortlist --data '{"ids":[1,2],"on":true}'
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" --action review --data '{"drafts":[{"creator_id":1,"text":"<draft>"}]}'
```

Use actual IDs from search/index; never the example IDs above. Save drafts and tell the user what is ready for review. Do not overwrite an existing knowledge document without reading it first. If the service is unavailable, retain the task and explain the local connection problem; do not claim a save succeeded. External sends and recording a manual send still require an explicit user action.
