# Task activity and page readiness

Activity UI uses tool state and recorded timing. It does not invent model reasoning text. The thinking label uses a 3-second text shine inspired by the locally installed dsh-claude-style running-title shimmer (moving narrow highlight, 400% text background); reduced-motion and forced-color preferences use static text. Waiting for user input or browser verification stops the shine and suppresses time estimates.

Elapsed time comes from the actual turn start and recorded final duration. Estimates are explicitly approximate: initial ranges distinguish thinking and tool work, and after at least three completed local turns a median recent duration is labeled as such. An overrun is described as ongoing work, never a false completion countdown.

Each finished turn has a flat illustrated thumbs-up hand signature after its final message. Clicking expands its own tool records; a bottom control closes the same record and returns focus to its summary. New runs persist `message_end` so later turns cannot move old signatures. Legacy runs fall back to user-message boundaries. No hidden model chain of thought is exposed; the process list shows recorded tool names, inputs and durations.

The shell previously awaited iframe load and every image.decode(). A hanging decorative image could hold a fully initialized workspace behind the pending/inert frame. It now commits a DOM-ready document independently of images, with a bounded initial navigation wait. Duty artwork loads lazily. The duty API also uses a hard request/body deadline in addition to AbortController, releases its polling lock after failure and refreshes on focus/visibility return.

Validation includes a failing-then-passing DOM-ready/hung-image regression, stalled-response-body recovery, per-turn mapping and state/elapsed/estimate tests. A local HTTP fixture demonstrated the duty board visible while its decorative image was incomplete, and two turn signatures with independent records and bottom collapse. No real messages were sent during these checks.

The completion thumbs-up hand reuses the writing-hand illustration style, without pen, paper, lettering, background or shadows. The assistant author remains Kuplo.
