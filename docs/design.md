# Design

**Status: approved 2026-12-23, open to changes later.** Clickable mockup: `docs/design/mockup.html` (open it in a browser). It is a drawing with sample data, not the real app.

## Inspiration

[cercli.com](https://www.cercli.com/), looked at on 2026-12-23.

| Taken as an idea | How Launchpad does it differently |
|---|---|
| Hovering a menu item explains it before you click | A list on the left and a live **glimpse** on the right that changes with each item. Theirs is a fixed grid of links |
| Dark, calm background with one yellow accent | Slate instead of their green (chosen 2026-12-23). Yellow only means "act here" or "happening now" |
| Large, tight headings and a lot of space | Only on the front page. Working pages are denser |

Not taken: their logo, font, pictures, wording, ring background and page layouts. Theirs is a marketing site and Launchpad is a tool, so only our front page may behave like marketing.

## Two ideas that run through everything

1. **Explain before the click.** Menu items, templates and launch steps show what they do on hover, on keyboard focus and, on a phone, as text that is always visible. Nothing is available by hover alone.
2. **The launch curve.** One rising line with seven points, one per real step. It lights up only when a step has really finished. It never creeps forward to look busy.

## Colour

| Name | Dark (default) | Light | Use |
|---|---|---|---|
| `bg` | `#212A31` | `#D3D9D4` | Page |
| `raised` | `#2B363F` | `#E9EDEA` | Menu, form, rows on hover |
| `text` | `#F1F4F2` | `#212A31` | Text |
| `muted` | `#B4C0C4` | `#45525A` | Secondary text |
| `accent` | `#F7DC4F` | `#212A31` | Main button |
| `on-accent` | `#212A31` | `#F7DC4F` | Text on the main button. A yellow button would vanish on the light page (contrast 1.05), so light mode flips it |
| `accent-ink` | `#F7DC4F` | `#124E66` | Accent as text or line, running step. Yellow is unreadable on the light page |
| `good` | `#7FE0AC` | `#0A5C39` | Healthy, done |
| `warn` | `#FFB07A` | `#7E3A06` | Needs attention |
| `bad` | `#FFA095` | `#9A2518` | Failed, destructive |
| `glimpse` | `#D3D9D4` | `#212A31` | The glimpse is always the opposite of the page |

A status is always a shape, a word and a colour, never colour alone.

## Type

- **Instrument Sans** for everything, **JetBrains Mono** for commits, digests, addresses and logs. Both are free (SIL Open Font License). The real app serves them itself, so no request goes to Google.
- Front page heading 44 to 84 px, page title 40 px, section 22 px, text 16 px, small 14 px. Nothing smaller than 13 px.
- Durations use fixed-width digits, so they don't jiggle while counting.

## Space and shape

- Steps of 4 px. Page width at most 1180 px.
- Buttons are pills, inputs and panels have 12 px corners, the menu has 20 px. Rows are separated by lines, not put into cards.

## Motion

- Menu opens in 160 ms, the glimpse changes in 180 ms. They slide and never start invisible, so a stalled animation cannot hide them. A step that finishes draws its part of the curve in 500 ms.
- With "reduce motion" on, everything changes at once and nothing pulses.

## Menu behaviour

- **Mouse:** opens on hover, and stays open while the pointer moves from the item to the panel.
- **Keyboard:** Enter or Down opens it, arrows move, Esc closes it and returns the focus.
- **Phone:** one Menu button with the same items, each with its explanation.
- A menu item appears only when its page works. Security arrives in Phase 4, Map in Phase 5, Incidents in Phase 6, Previews in Phase 7.

## Screens

| Screen | Main thing on it |
|---|---|
| **Front page** (signed out) | What Launchpad does, the curve playing a recorded launch, "Sign in with GitHub" |
| **Create service** | Template, name, extras. Beside it, a list of exactly what will be created, updated while typing |
| **Launch** | The curve, the seven steps with their durations, the log |
| **My services** | One row per service: health, version, owner, last deploy. Shows how many of the 3 places are used |
| **Service page** | Overview, Deployments, Settings. Logs, metrics and rollback join in Phase 5 |
| **Activity** | Who did what |

## States

| State | What the page shows |
|---|---|
| Loading | Grey shapes with the size of the real content, so nothing jumps |
| Empty | What belongs here, and the button that makes the first one |
| Error | What happened, what still works, and "Try again" |
| Offline | The last known data, its age, and that it reconnects by itself |
| Failed launch | The step that failed, why, what was cleaned up and what is left over |

## What the backend still needs for these screens

- GitHub login, roles and an audit log.
- Live service health. The API now knows only its own status (`creating`, `live`, `deleting`).
- A list of all runs of a service, for Deployments.
- Server-Sent Events for a run.
- The parts inside "build" (test, build, scan, push, sign), read from GitHub's job steps. **To check first:** whether GitHub gives out a job's log while it still runs. If not, the parts light up live and the log appears when the job ends.
