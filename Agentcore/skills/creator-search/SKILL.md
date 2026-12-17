---
name: creator-search
description: Find, compare and shortlist creators or people for the user's task, on X, Instagram, YouTube, TikTok, LinkedIn or any relevant website, and save verified candidates to Kuplo.
---

# Multi-platform creator discovery

Use creator-search for explicit discovery requests. Find people only. Never contact anyone or send a private brief to a search provider. Do not open credential files. Work from the user's requested platforms and constraints, including exclusions.

1. Extract short public niche keywords. For each language run the local planner with a comma-separated list of relevant IDs. Use only the requested networks. For an explicit all-platform search omit --platform and use --brief "全平台". With no preference choose relevant platforms based on audience, geography and content. Do not interpret the language of the request as the target country.
   `python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-search/search.py" --routes --platform douyin,xiaohongshu,bilibili --query "宠物用品"`
   IDs: tiktok, instagram, youtube, x, facebook, linkedin, reddit, pinterest, twitch, douyin, xiaohongshu, bilibili, kuaishou, weibo, wechat_mp, wechat_channels, zhihu, xigua.
2. Inspect cached candidates first. Recheck stale metrics on public profiles. For multiple networks with insufficient cached results, repeat the planner command once with --discover in place of --routes, passing only the requested networks still needed and local filters. It starts all included account searches and returns job IDs. Poll each via research-status. Follow next=browser or youtube for the rest. Do not launch those jobs again. For a single managed route use workflow.py --action research --data '{"provider":"kuplo","platform":"douyin","mode":"accounts","query":"陶艺"}' with the correct platform. For TikTok only use viral to find breakout videos. Pass location, min_followers and max_followers separately for local filtering. Retain the returned job ID, poll research-status with {"id":"…"} and cancel with research-cancel. Never resubmit a failed job. A video without a measured baseline is not proof of an outlier.
3. For YouTube without managed access use search.py --providers youtube --platform youtube --brief "<public topic>" --json. For browser routes, missing results or incomplete profiles use browser-workspace to visit the returned public search URL using the existing authorized browser session. Use the site's search box if native_search is true or a link is stale. For WeChat distinguish official accounts and Channels. If only the native app can search, report that limitation. Login and verification require browser-handoff. Do not bypass restrictions. A blocked platform must not stop the rest.
4. Inspect actual author profiles. Save only verified public profiles with workflow.py --action browser-creators and {"rows":[...]}. Use one task_id across batches. Include platform, real account handle, url, name, visible followers, location and niche where known. Never use display names as IDs. Do not save unverified candidates. Do not re-import managed results already saved. Never expose private contact details, use seed fixtures or switch to a paid source automatically.
5. Combine candidates into one ranked list across platforms, citing actual profile links. Apply hard constraints before relevance and engagement. Keep unknown metrics unknown. Group cross-platform accounts only with corroborating public links, never by similar names alone. Report each platform's coverage, including blocked and empty results. No outreach.

## Monid
Only on explicit Monid requests use workflow.py --action research --data '{"mode":"viral","query":"pottery","budget":0.10}'. Use accounts for TikTok accounts, viral for TikTok outliers or instagram for a single known username. Only pass public keywords or username, never a full brief, messages or brand documents. Pass location, min_followers, max_followers and min_views separately. Reuse a UUID id for retries. Poll research-status with {"id":"…"} and use research-cancel to stop. Report spend, pending charges, dates, sample size and missing evidence. Do not count unverified locations as matches or contact candidates on a search request.

## Personal API keys
On explicit requests for Apify or Modash, confirm that the user wants a potentially billable search. Use workflow.py --action search --data '{"brief":"pottery","providers":["apify"],"limit":10}' with one named provider, public search terms only. Do not ask for secrets or read credentials. For personal TikHub requests direct users to 创作者 → 高级搜索 to confirm the charge themselves. Work environment → 数据来源 has the official key links. A saved key alone does not authorize spending.

## Explicit data-source requests

When the user specifically asks to use the public YouTube source, or an imported list, the optional deterministic source helper remains available:

```sh
python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-search/search.py" --brief "<complete user brief>" --json
```

This is not the default for arbitrary website tasks. The browser capability is agent-managed: do not call the deterministic API and treat its inability to select an arbitrary website's elements as a missing platform token.
