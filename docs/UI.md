# Kuplo UI spec

Built with the [unslop](https://github.com/heydamir/unslop) method (installed at
`.claude/skills/unslop`, by Damir Sokolovsky, CC BY 4.0). Run `/unslop` on any new screen.

## Direction

- **Product**: an assistant that watches your DMs, replies and follows up from your playbook, and only comes to you when it can't decide.
- **Character**: calm, exact, present.
- **World**: a switchboard on the night shift. Graphite surfaces people can look at for hours; colour only where a line is live.
- **Moments**: the duty board on 私信. The lead (值班长) watches the inboxes and sends; its outbox shows replies being typed with the caret and a countdown to send. Each desk is one agent session holding one conversation and shows who it is answering and what they said. Spot illustrations (`static/art/`, one consistent set) show the lead and the desks; they sit in a quiet frame and invert for dark mode. The home composer is the second moment.
- **Signature**: the ink caret (`.caret`). It only appears where the agent is writing right now.

Source of truth: `Agentcore/console/static/workspace.css`. Every page loads it and then **one** page stylesheet.

## Tokens (variables only, never hex in page CSS)

- Neutrals: graphite ramp `--bg` (white page), `--bg-sidebar`, `--surface`, `--surface-2/3`, `--fill*`, text roles `--text`, `--text-2`, `--text-3` (`--text-4` for placeholders), hairlines `--line`, `--line-strong`. Dark mode is a neutral graphite ramp (#191919 page), depth from surface steps and hairlines, no shadows.
- Actions are graphite: `--btn`, `--btn-text`. Secondary buttons are a hairline.
- **One accent**: signal blue `--ink` / `--ink-fill` / `--ink-line`. Use it for the agent working, selection and focus. Nothing else. (`--blue` is an alias.)
- Semantic: `--green` (on duty), `--amber` (needs you), `--red`, each with `-fill`.
- Radius by size: tags 4, controls 6, the few real boxes 10 (dialogs, menus), composer 14. Only dots, avatars and the duty switch are round.
- Type: system sans only (SF / PingFang). Page titles 24/600, home headline 30/600, dialog titles 16/600, everything else 400 or 500. No serif. `--mono` (IBM Plex Mono) for dates, times, counts, file names and desk numbers (`.meta`, `time`).
- Icons: 16px stroke, 1.5, `currentColor`. No sparkles, no emoji, no glyph characters (✕ ↑ ＋) as icons.
- Motion: one curve `--ease`, 120 to 200ms for feedback. Only live things loop (the caret, a running task dot).

## Page grid

- Rail 248 wide. Rows 32 high, 2 apart, icon column at a fixed x, active row is `--fill-active` (not a white card).
- `.page`: max 1080 content wide, 48 gutters (16 on phones), 40 from the top.
- `.page-head` on every page: title, one line of meta (`p` or `.page-sub`), `.page-actions` on the right, 32 below.
- `.section-title` for a heading above a card or list (14/500 with a mono count).
- Switching the whole body of a page: `.tabs` (underlined). Filtering a list: `.seg`.
- Settings forms (剧本 · 目标与阶段): label and hint in a 240 column on the left, the control on the right.

## Information architecture

The rail has 新任务, then 私信, 剧本, 知识库 and 创作者. 需要你处理 appears only when something does. Below that is the task list. The duty desk's own unattended sessions stay off the list unless they need you. The account menu holds 设置, 任务模板, 操作记录 and the theme.

Home shows the date, the duty status, one headline, the composer, what's waiting on you and four starting suggestions.

Principle: anything complicated belongs to the agent. Prefer "tell the assistant" over another form.

## Components (in workspace.css)

- Buttons: `.wb-primary` / `.primary` / `.primary-btn` (graphite), `.wb-button` / `.ghost`
  (hairline), `.text-btn` (transparent), modifiers `.btn-sm` (32), `.btn-icon`.
  36px high, radius 8, 14/500.
- Inputs: base `input`, `textarea`, `select` already styled (36 high, radius 8, `--line-strong`,
  focus ring `--ink-fill`). Page CSS should not restyle them unless needed.
- `.seg > button[aria-pressed]` segmented control (filters, tabs).
- `.card`, `.pill` / `.wb-tag` / `.badge` with `data-tone=green|amber|red|blue`.
- `dialog` default: radius 12, `--shadow-pop`, sticky header/footer.
- `.rich-text`, `.browser-workspace`, `.task-notice`, `.web-notice`, `.empty`.
- Shell: `ui.js` builds the sidebar (`.ui-rail`) on standalone pages and adds
  `body.standalone`; embedded pages (inside DSH iframes) get `body.embed` and no rail.

## Layout rules

- See "Page grid" above for the container and header.
- **Don't box content.** Lists are rows between hairlines (`.list` / `.list-row`): no card, no radius, hover is a fill. Forms are sections split by hairlines. Side panels are separated by a vertical hairline, not a box. The only boxes are the composer, dialogs and menus.
- Lists > tables > grids of cards. Avoid stat-tile walls; one row of figures at most, split by hairlines.
- Illustrations (`static/art`, `.art`): one per page at most, as the page's status (需要你处理, 私信) or in an empty state (`.empty-art`: 创作者, 知识库). New ones must come from the same set and style.
- Status shown as a small pill or a 6px dot, never as coloured borders or banners.
- Motion: 150ms colour transitions, 180ms dialog pop. Nothing bounces or lifts on hover.
- Every page works at 375px wide with no horizontal page scroll; dark mode via
  `:root[data-theme=dark]`.
