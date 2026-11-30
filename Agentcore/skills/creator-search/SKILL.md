---
name: creator-search
description: Find, compare and shortlist creators or people for the user's task, on X, Instagram, YouTube, TikTok, LinkedIn or any relevant website, and save verified candidates to Kuplo.
---

# Find creators through the browser

Use browser-workspace and its Playwright session as the default. Reuse the user's current browser login, task requirements and saved brand facts. Do not request platform API credentials. Ask only for missing facts that materially change the result; do not force a fixed platform/region/niche/follower questionnaire.

1. Read current task and saved brand context.
2. Inspect current browser tabs and relevant search pages with browser-workspace. The site can be any website; choose actions from fresh snapshots.
3. Open actual profiles. Record real URL, handle, visible followers and relevant evidence. Unknown fields stay unknown. Exclude unknown or out-of-range follower counts when the user requires a threshold.
4. Save verified candidates through workflow.py --action browser-creators with {"rows":[...]}.
5. Report concise matches and sources. Continue shortlisting and preparing drafts if the user requested them, without asking permission for each local reversible step.

Never invent handles, counts, locations, emails or facts. Do not use seed results for a real task. Login and verification require browser-handoff; stop and let the user complete the step in their original browser, then continue the same task.

## Explicit data-source requests

When the user specifically asks to use the public YouTube source, an imported list, or a configured paid API, the optional deterministic source helper remains available:

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-search/search.py" --brief "<complete user brief>" --json
```

This is not the default for arbitrary website tasks. The browser capability is agent-managed: do not call the deterministic API and treat its inability to select an arbitrary website's elements as a missing platform token.
