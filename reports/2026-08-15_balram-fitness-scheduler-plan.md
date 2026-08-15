# Bal Ram Fitness: scheduler and booking plan

For the dev team. Plan only. Do not start coding from this file until the rules below are agreed.

This replaces the old idea of “buy an 8-pack and hope Tuesday exists.” Two products share one calendar:

1. **Group class** — many members, one room, Bal sets the time.
2. **Private training (PT)** — 1 or 2 people, customer requests, Bal approves.

The customer’s logged-in week is the only confirmation. No emails.

---

## 1. What we are building (plain English)

- A class has a **seat count** Bal can change. Default **10**. Ten different members can hold a seat on the same class at the same time.
- A class has a **duration** Bal can change. Default **2 hours**.
- Bal sets class days and start time. Default: **19:00–21:00, Monday, Tuesday, Wednesday, Thursday only**.
- PT is separate. **1 or 2 people** in the room. **58 minutes**. Customer **requests**. Bal **approves**. Until Bal approves, it is not a booking.
- Bal can **move** a customer’s recurring PT to a new weekday or time. The customer sees the new time on login. Nothing is emailed.
- Customers only see **valid, requestable** times. They never see night hours, blocked hours, or someone else’s PT.
- Bal sees the **global week**: classes, PT, requests, and his own blocks.
- Bal can block any time he is not available for PT.
- Default day shape (every day unless Bal changes it):
  - Hidden / blocked before **09:00**
  - Working **09:00–13:00**
  - Blocked **13:00–16:00** (break — do not offer PT)
  - Working **16:00–21:00**
  - Hidden after **21:00** (do not draw night hours)
- Calendar **labels** are every **30 minutes**: 09:00, 09:30, 10:00, 10:30 …
- A PT session is **58 minutes**, offset so Bal can manage gaps (see rule below).
- Saturday and Sunday stay off the customer picker unless Bal explicitly opens a day.

---

## 2. Scheduler to use (do not invent one)

**Use [Schedule-X](https://github.com/schedule-x/schedule-x) for Bal’s global calendar only.**

- Repo: https://github.com/schedule-x/schedule-x
- Docs: https://schedule-x.dev
- Licence: MIT
- React / Next.js adapter exists
- Why this one, not FullCalendar: MIT for the views we need, modern week/day time grid, `dayBoundaries` to hide night, `gridStep: 30`, week starting Monday, `nDays: 5`, timezone support, drag-and-drop for Bal to move events, dark theme we can skin. FullCalendar is fine but the useful resource/timeline pieces are paid and the UI is heavier. Newer clones (ilamy) are too young to bet a gym on.

**Config Bal’s calendar must use:**

- `timezone: 'Europe/London'`
- `firstDayOfWeek: 1` (Monday)
- `dayBoundaries: { start: '09:00', end: '21:00' }` — night is not drawn
- `weekOptions.nDays: 5` — Mon–Fri default
- `weekOptions.gridStep: 30`
- `weekOptions.eventOverlap: false` for PT (two PT sessions must not sit on top of each other)
- Classes are one event spanning 19:00–21:00 (they occupy four 30-minute rows)

**Do not give customers Schedule-X.** A full week grid is how operators think, not how a member books. Customers get a **slot list** (Morning / Evening). Same data. Different face.

**Schedule-X must not own business rules.** Capacity, credits, approval, overlap, and “is this requestable?” live in our API. The calendar only renders what the API returns. If Bal drags a PT to a new time, the UI proposes the move; the API accepts or rejects.

---

## 3. Two faces, one clock

| Who | What they see | What they can do |
|---|---|---|
| Customer | Only requestable class seats and requestable PT labels. Morning band and evening band. No night. No 13:00–16:00. No other people’s names. | Book a class seat if they have credit and a seat is free. Request a PT label. See their confirmed week. See pending requests. See a move Bal made. |
| Bal | Global Mon–Fri, 09:00–21:00, 30-minute grid. Classes, confirmed PT, pending requests, break block, extra blocks. | Set class defaults. Change capacity and duration. Open / close days. Block time. Approve / decline / move PT. See who is in each class. |

Customer login = source of truth. If it is not on their week, it is not happening.

---

## 4. Time rules (lock these)

### 4.1 Labels vs real PT clock

- The grid **label** is the thing the customer taps: `09:00` or `09:30`.
- The **real session** is 58 minutes, starting one minute after the label.

| Label the customer sees | Real start | Real end |
|---|---|---|
| 09:00 | 09:01 | 09:59 |
| 09:30 | 09:31 | 10:29 |
| 16:00 | 16:01 | 16:59 |
| 16:30 | 16:31 | 17:29 |

That matches Bal’s examples (09:01–09:59, and a half-hour that ends at 10:29). One rule, no special cases.

- Store both: `label` (09:00) and `starts_at` / `ends_at` (09:01 / 09:59).
- Show the customer the real clock on their week: “Tuesday 09:01–09:59”.
- Show the label on the picker: “09:00”.
- Bal manages leftover minutes. The system does not auto-pack gaps.

### 4.2 Overlap (the system enforces this, not Bal’s memory)

- Two PT sessions must not overlap in real time.
- If 09:00 is taken (09:01–09:59), **09:30 is not requestable** that day (09:31–10:29 overlaps).
- Next legal label after a 09:00 PT is **10:00** (10:01–10:59).
- Next legal label after a 09:30 PT is **10:30** (10:31–11:29).
- A class 19:00–21:00 blocks every PT label that would overlap 19:00–21:00 on that day.
- Bal’s break 13:00–16:00 blocks every PT label that would overlap it.
- Reject at API level even if the UI is wrong.

### 4.3 Visible day (never draw the mess)

Customer picker, two bands only:

- **Morning:** labels 09:00, 09:30, 10:00, 10:30, 11:00, 11:30, 12:00, 12:30  
  Last morning session 12:30 → 12:31–13:29. That runs into the break. **Do not offer 12:30.** Last morning label is **12:00** (12:01–12:59).
- **Evening:** labels 16:00 … until a 58-minute session still ends by 21:00.  
  Last evening label is **20:00** (20:01–20:59). Do not offer 20:30.

Bal’s calendar may show 09:00–21:00 as one column with a solid **Break 13:00–16:00** block. Customers must not see that block as a slot. Prefer not drawing 13:00–16:00 on the customer picker at all.

### 4.4 Timezone

- All civil times are **Europe/London**.
- Persist UTC instants plus zone.
- Recurring weekly rules must survive BST/GMT. A “Tuesday 19:00” class stays 19:00 local after the clocks change.

---

## 5. Group class (multi-person)

### 5.1 Bal sets (variables, not hard-coded)

- Days of week (default Mon, Tue, Wed, Thu)
- Start time (default 19:00)
- Duration minutes (default 120)
- Seat capacity (default 10)
- Class name (default “Class” until Bal names it — Strength, Conditioning, etc.)
- Active / cancelled for a single date (bank holiday) without killing the series

### 5.2 What a class occurrence is

- One row per date: “Tuesday 18 Aug 2026, 19:00–21:00, 10 seats”.
- Generated from the weekly template.
- Seat list: up to `capacity` member IDs.
- `seats_taken` / `seats_left` is live.

### 5.3 Customer journey — class

- Public site and logged-in picker show this week and next: day, time, seats left.
- If `seats_left = 0`, show **Full**. Not a button.
- If the member has class credit for this billing month, they tap **Take a seat**. Instant. No Bal approval.
- Their week updates at once: “Tue 19:00–21:00. Seat held.”
- They can drop a future seat (Bal sets the cut-off; recommend **12 hours before start**). Seat returns to the pool. Credit returns to this month’s pack.
- They cannot book more class seats than their remaining pack credit.
- Two-a-week customer: they pin Tue and Thu. That is **Hold My Week** for classes — recurring seats on those class nights, still limited by pack size (8 seats / month ≈ 4 weeks × 2).
- Recurring class pin: system books the next occurrences in the current billing period only. Next paid month, auto-book the same nights if seats exist; if a night is full, show **Wait for Bal** on that date only. No email. It sits on their week as “Tue 1 Sep — class full, waiting”.

### 5.4 Bal journey — class

- Edit the weekly template (days, 19:00, 2 hours, 10 seats).
- See a class event on the global week with “7 / 10”.
- Open the class: list of names.
- Cancel one date: those members see “Cancelled” on that night on their week. Credit returned. No email.
- Change capacity from 10 to 8: allowed only if `seats_taken <= 8`. Otherwise Bal must remove people first.

Classes and PT share the clock. A class night 19:00–21:00 is not a PT window.

---

## 6. Private training (1 or 2 people)

### 6.1 What a PT slot is

- A **label** on a date (or a weekly weekday + label for recurring).
- Capacity **1 or 2**, Bal sets this when he approves (default **1**).
- Real clock = label + 1 minute, 58 minutes long.
- States, in order:

| State | Who sees it | Meaning |
|---|---|---|
| Blocked | Bal only | Bal is not available. Invisible to customers. |
| Requestable | Customers who may buy PT | Empty, inside a working band, no overlap. Can request. |
| Requested | That customer + Bal | Waiting on Bal. Other customers do not see it as free. |
| Confirmed | That customer + Bal | Booking. Occupies the calendar. |
| Moved | That customer + Bal | Bal changed weekday/time. Old label gone. New label is the truth. |
| Declined | That customer only | Bal said no. Slot returns to requestable for others. Customer sees “Declined — pick another time” on login. |

**Only Bal turns Requested into Confirmed.** That is “opening” the slot. Customers cannot confirm themselves.

### 6.2 Customer journey — PT (buy and request)

1. Customer adds PT to the plan (1 session, 2 sessions, weekly, or twice weekly — existing prices).
2. They pay now (Anniversary Billing). Payment buys **credit**, not a guaranteed clock time.
3. Same screen, or immediately after pay: **Request your time**. They only see requestable labels.
4. Weekly / twice-weekly: they pick weekday + label (e.g. Wed 09:00, and Fri 16:30). That is a **recurring request**.
5. One-off credits: they pick specific dates.
6. Status on their week: **Requested — waiting for Bal**.
7. When Bal approves: the same row becomes **Confirmed — Wed 09:01–09:59**.
8. If Bal declines: the row becomes **Declined — choose another time**, with the picker again.
9. If Bal moves the recurring slot: the row becomes **Moved — now Thu 16:01–16:59**. Old time disappears. This is the confirmation.

No email at any step. If they want to know, they open the app.

### 6.3 Bal journey — PT

- Global week shows pending requests as a distinct colour (request, not confirmed).
- Bal opens a request: customer name, requested label, 1 or 2 people, plan (weekly / twice weekly).
- Actions: **Approve** / **Decline** / **Approve at a different time** (this is a move at the point of opening).
- After confirm, Bal can **Move series** to a new weekday + label. API checks overlap. Customer week updates. No email.
- Bal can **End series** from a date. Customer week shows the last confirmed date. Unused PT credit stays on the account for them to request again.
- Bal sets capacity 1 or 2 on approve. If 2, a second member may request the remaining seat on that same label. Second seat also needs Bal’s approve.
- Bal cannot approve an overlap. Button fails with a plain reason: “That time hits the 13:00 break” / “That time hits class” / “That time hits J. Smith’s PT”.

### 6.4 Who may request

- Only members with unused PT credit, or members in the PT checkout step.
- They only see labels the API marks `requestable` for them.
- They never see: blocked, break, night, class overlap, another member’s confirmed or requested PT (unless it is a capacity-2 slot with a seat left — then they see “1 seat left, pair session”, not the other name, until Bal confirms both).

---

## 7. Bal’s blocks (his real diary)

Bal has a **weekly availability template** plus **one-off blocks**.

### 7.1 Default weekly template (ship this)

For each weekday Mon–Fri:

- Block 00:00–09:00 (also not drawn)
- Open 09:00–13:00
- Block 13:00–16:00
- Open 16:00–21:00
- Block 21:00–24:00 (also not drawn)

Sat / Sun: fully blocked and not drawn for customers.

Mon–Thu 19:00–21:00 is also occupied by the default class. PT labels in that window are not requestable.

### 7.2 What Bal can change

- Open or close a whole day.
- Move the break.
- Add a one-off block (“dentist, Thu 10:00–12:00”).
- Unblock a Saturday morning if he wants PT that day — only then do Saturday labels appear for customers.
- Finish earlier (e.g. 20:00) — last PT label moves with it.

Blocks always win. A block that hits a confirmed PT: Bal must **Move** or **End** that PT first. Do not silently eat a customer’s time.

---

## 8. Recurring vs one-off (keep this boring)

- **Class series:** weekly template → dated occurrences. Members hold seats on occurrences.
- **PT series:** weekly weekday + label, after Bal approves. Lives until Bal moves or ends it.
- **PT one-off:** one date + label, after Bal approves.
- Moving a series changes the weekday/label from a date forward. Past confirmed sessions stay as they were.
- Do not use “edit this event only” for PT unless Bal explicitly chooses **Move this week only**. Default is **Move the series**.

---

## 9. Customer login = one version of the truth

The member home is **My Week**. Not a marketing page. Not “Finish it.”

Each row is one of:

- Class seat confirmed — day, 19:00–21:00, class name, seats are irrelevant to them
- Class full / waiting — date, “Bal has not placed you”
- Class cancelled — date, credit back
- PT requested — label + “Waiting for Bal”
- PT confirmed — real clock 09:01–09:59
- PT moved — old time struck, new real clock
- PT declined — “Pick another time”
- PT ended — last date shown

Also on that screen, always:

- Address / how to find the gym
- Remaining class credits this month
- Remaining PT credits this month
- Next charge date
- Button: **Request a PT time** (only if PT credit remains)
- Button: **Take a class seat** (only if class credit remains and a seat exists)

If two devices load the page, they see the same API state. No local-only calendar.

**No emails.** No “we sent you a confirmation.” The week is the confirmation. If you add SMS later, that is a later product. Do not sneak mail into v1.

---

## 10. Customer journey, start to standing in the room

**Class-only (two nights a week)**

1. See Public Week Board: Mon–Thu 19:00–21:00, seats left.
2. Pay for 8-class pack now. Cycle starts today.
3. Pin Tuesday and Thursday. Seats taken if free.
4. My Week shows this Tue 19:00 and Thu 19:00.
5. They turn up. No email was required.

**PT (weekly)**

1. Pay for weekly PT now. Cycle starts today. Credit: one PT per week this month.
2. See Morning / Evening requestable labels only.
3. Request Wednesday 09:00.
4. My Week: “Wed 09:00 — waiting for Bal.”
5. Bal approves (or moves to Thu 16:00).
6. My Week: “Wed 09:01–09:59” or “Thu 16:01–16:59.”
7. They turn up at the time on the screen.

**Both**

- Class nights and PT requests on one week.
- System refuses a PT request that hits class time.

---

## 11. Data the API must own (logical, not a schema dump)

One calendar. Everything is an event with a type.

- `ClassTemplate` — days, start, duration, capacity, name
- `ClassOccurrence` — date, seats[], cancelled
- `AvailabilityTemplate` — weekly open/closed bands
- `Block` — one-off or weekly, Bal only
- `PtRequest` — member, label, date or weekday, capacity wanted (1 or 2), state
- `PtBooking` — member(s), real start/end, series id, state
- `CreditLedger` — class credits and PT credits for the current billing period

Read models:

- `GET /slots/classes` — public + member: occurrences with seats_left
- `GET /slots/pt` — member only: requestable labels (already filtered)
- `GET /me/week` — the truth
- `GET /admin/calendar?from&to` — everything for Schedule-X

Write models:

- Member: take/release class seat; create PT request; pick a new label after decline
- Bal: approve / decline / move PT; edit templates; add/remove blocks; cancel class date; set capacity

Every write re-checks overlap and capacity on the server.

---

## 12. What customers must never see

- Hours before 09:00 or after 21:00
- The 13:00–16:00 break as a bookable row
- Other members’ names on PT (except Bal’s admin view)
- Admin, Keith, or “Owner” links
- Empty grey night grid
- A time that would overlap a class, a break, a block, or another PT
- A “confirmed” PT Bal has not approved
- Email promises

---

## 13. What “good” looks like when you demo it

Bal’s screen: Monday–Friday, 09:00–21:00, 30-minute lines, lunch painted as Break, four class bars Mon–Thu 19:00–21:00, a couple of 58-minute PT bars sitting on the morning, a yellow request waiting. He drags that request to Thursday 16:00, confirms. Overlap with another PT is refused.

Customer’s screen: two short lists (Morning, Evening) of times that still exist. They tap 09:00. Their week says waiting. After Bal acts, the same row says 09:01–09:59. They never opened an email.

---

## 14. Build order

1. Clock and bands — London time, default blocks, 30-minute labels, 58-minute real PT, overlap engine. No UI polish until this is tested with fixtures.
2. Class template + occurrences + seat take/release + credits.
3. PT request / approve / decline / move + credits.
4. `GET /me/week` as the only customer confirmation.
5. Bal Schedule-X week on top of `GET /admin/calendar`. Drag calls the same move API.
6. Customer Morning / Evening picker on top of `GET /slots/pt` and `/slots/classes`.
7. Public Week Board on the marketing site (classes only).

If 1 is wrong, everything above it lies. Write the overlap tests first.

---

## 15. Decisions already made (do not reopen in the ticket)

- Pay now. Anniversary billing. Covered in `2026-08-15_balram-fitness-customer-journey-fixes.md`.
- No email.
- Customer week is the confirmation.
- Classes: instant seat if credit and capacity.
- PT: request then Bal approve.
- Bal can move a recurring PT.
- 10 seats and 2-hour class are defaults, not constants.
- 7pm–9pm Mon–Thu is the default class series, not the only possible series.
- 58-minute PT, 30-minute labels, +1 minute start.
- No night hours on any customer view.
- Schedule-X for Bal. Slot list for the customer. One API.
