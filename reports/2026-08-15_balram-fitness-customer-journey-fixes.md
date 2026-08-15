# Bal Ram Fitness: customer journey fixes

**Site:** https://www.balramfitness.co.uk  
**Tested:** 15 August 2026, as a first-time customer  
**Job I came to do:** book two classes a week at 7pm Tuesday and Thursday, pay now, start training  
**What happened:** account saved, 8-class pack at £50 held, no timetable, no slots, Stripe locked until 1 September

This note names the fix for every gap. It does not linger on what already looks good. The visual system is fine. The journey is not.

---

## The one decision that unlocks the rest

### Anniversary Billing

**Definition:** The customer pays the full first month today. That payment starts *their* billing cycle. Access starts the moment the card succeeds. The next charge falls one month later, on the same date (15 Sep if they joined 15 Aug). Cancel means they keep what they paid for until that date, then stop. No charge on the 1st unless the 1st is their anniversary.

This is Stripe’s default subscription model and the model customers already understand: I paid, I train, it renews on this date.

**Why not “everyone renews on the 1st”:** that is an admin convenience that breaks the join path for most of the month. Today the site creates unpaid ghost accounts and tells people to speak to Bal. That is not a product. That is a queue at the desk.

**Why not prorate to the 1st:** two charges close together, a half-month of classes that does not match an 8-pack, and a support conversation every time. Only use this if Bal later insists every invoice must land on the 1st.

**What the customer must see at checkout:**

- Today’s charge: £50.00 (or whatever they built)
- Access starts: now
- Next charge: 15 September 2026
- Classes: 8 in this billing month
- Cancel: keeps access until 15 September, no further charge

Enable the Stripe button. Take the card. Do not save-and-wait.

**What dies with this decision:** “Online subscriptions open on the first.” “Speak to Bal to start mid-month.” “Payment opens 1 September.” “Finish it” on an account that cannot pay. Step 02 / 03 with a dead button.

---

## The journey, as it must work

A stranger lands. They want Tuesday 7pm and Thursday 7pm. They have a card. They should be in, paid, and holding those two seats in under three minutes.

| Step | Customer intent | What must happen | Named fix |
|---|---|---|---|
| 1. Land | “Is this the right gym, and when is class?” | See Bal, the room, the town, and this week’s times. Tue 19:00 and Thu 19:00 visible without an account. | **Two Frames** + **Find Us** + **Public Week Board** |
| 2. Choose | “Two classes a week. Those two.” | Tap Tue 19:00 and Thu 19:00. Pack of 8 selected because that is two a week. Price updates. | **Hold My Week** + **Price the Path** |
| 3. Account | “Put my name on it.” | Name, email, password. One screen. No plan fog. | **One Line Then Facts** |
| 4. Pay | “Take the money. I start now.” | Stripe. Card 4242 in test, real card in live. First month charged now. Cycle starts now. | **Anniversary Checkout** |
| 5. Confirm | “When do I turn up?” | Receipt plus my week: next Tuesday 19:00, next Thursday 19:00, address, what to bring. | **My Week** |
| 6. Return | “What’s my next session?” | Member home is the week, not a nag to finish payment. | **My Week** |

If any step cannot complete, the customer leaves. They do not email Bal. They do not wait until the 1st. They book the gym down the road.

---

## Named solutions

Each name is the product decision. The definition is what to build. The customer line is what they should feel.

### 1. Anniversary Checkout

**Fixes:** cannot pay mid-month; dead Stripe button; contradictory “save now / pay later / finish it” copy; unpaid accounts.

**Definition:** Checkout always charges the first month immediately. Successful payment creates the subscription, starts access, and sets the renewal date to today-plus-one-month. Failed payment leaves them on the same page with a real error, not a saved unpaid plan.

**Customer line:** “£50 today. You train from tonight. Next charge 15 September.”

**Do not build:** a third state called “plan saved, payment later.” If they abandon checkout, they have an account and an empty basket. That is enough.

---

### 2. Public Week Board

**Fixes:** no timetable; `/classes` 404; “How it works” repeating the homepage; customer cannot see if Tue/Thu 7pm exists.

**Definition:** A public, live week strip. Days across. Each cell: class name, time, coach, seats left. No login. This *is* the guide page. Home shows the next seven days. A full `/classes` route owns the same data.

**Customer line:** “Tuesday 19:00 Strength. 4 seats left. Thursday 19:00 Strength. 6 seats left.”

**Source of truth:** the admin master calendar already described on `/admin/signin` (“Customers. Sessions. One master calendar”). One calendar. Public face and member face. Do not invent a second timetable.

---

### 3. Hold My Week

**Fixes:** 8-class pack with no days or times; customer cannot book Tue and Thu 7pm.

**Definition:** After (or while) choosing a pack, the customer pins recurring slots for this billing month. Two chips: Tue 19:00, Thu 19:00. Those seats are held through payment, then confirmed. Capacity is real. If a slot is full, say so before they pay.

**Customer line:** “Same two nights, every week, this month.”

**Rule:** a pack of 8 is not a gift voucher. It is eight seats across four weeks. If they only want drop-in, they pick the 1-class pack and book one date.

---

### 4. One Calendar, Two Faces

**Fixes:** admin calendar exists, members never see it; product feels like a price list with a locked till.

**Definition:** One session table. Admin edits. Public reads remaining seats. Member reads *their* bookings. Same IDs. Same times. If Bal cancels Thursday, the public board and the member week update together.

**Customer line:** “If it is on my week, it is on Bal’s board.”

---

### 5. My Week

**Fixes:** empty member area; “You chose this. Finish it.” after a blocked payment; no next session, no address, no contact.

**Definition:** Logged-in home is the next session, large, then the rest of the paid month as a thin list. Address. What to bring. Cancel / change slot. Payment date. Not a second marketing page.

**Customer line:** “Tuesday 19:00. That’s your next one. Door on [street].”

**If unpaid (abandoned checkout only):** one line, one button: “Pay £50 and lock Tue / Thu.” No theatrical “Finish it.”

---

### 6. Price the Path

**Fixes:** footer always says £30; membership vs class-pack maths is unclear; customer does not know whether to add membership.

**Definition:** Every surface that prints a price prints *this customer’s* price. Footer terms become a live strip: selected items, VAT, monthly total, next charge date. On the join page, say in one sentence when membership is worth it.

**Customer line, class-only:** “8 classes, £50 / month. Gym floor is not included.”  
**Customer line, member + classes:** “Membership £30 + 8 classes £30 = £60. You get the floor and the cheaper pack.”

Show the better path if they are about to pay £50 for classes and £30 more would also unlock the gym. Do not hide that. Do not force it.

---

### 7. Find Us

**Fixes:** no town, street, hours, phone, email, map; “speak to Bal at the gym” with no gym.

**Definition:** Footer and checkout confirmation always carry: street, town, postcode, hours, WhatsApp or phone, email. One map link. That is the whole component.

**Customer line:** “I know where to stand on Tuesday.”

---

### 8. Two Frames

**Fixes:** a brand with no face and no room; voice without proof.

**Definition:** Two photographs only. Bal coaching. The room. Full width. No collage, no stock abs, no six-image grid. Day mode already has the quiet studio feel; the photos finish it.

**Customer line:** “That’s him. That’s the place.”

---

### 9. One Line Then Facts

**Fixes:** slogan soup; every page repeating “You have chosen the best”; third-person Bal said eight times until it stops sounding like a person.

**Definition:** One punch line per page. Then facts: when, where, price, who coaches. Kill the top-bar slogan or say it once on home and nowhere else.

**Keep:** “Bal sees you, coaches you and expects your best. That is the deal.”  
**Keep:** “No fog. No surprises.”  
**Cut:** “You chose the best / You made the right choice / Own it / Make it official / Put your name on it / Finish it” as a rotating chorus.

**Customer line on home:** “Turn up. I will see the work. Tuesday and Thursday, 7pm.”  
**Customer line after pay:** “Your week is set. See you Tuesday.”

---

### 10. Day First

**Fixes:** night mode as the first impression; hero grey-on-black in dark theme is harder to read.

**Definition:** Default to day mode. Keep night as a toggle. Day already looks like a studio. Night looks like a nightclub flyer. First impression should be the quieter one.

**Customer line:** they should not notice the theme. They should notice the next class.

---

### 11. Readable Type

**Fixes:** low-contrast hero body in night mode; custom radios at opacity 0; day/night without a contrast check.

**Definition:** Body text meets WCAG AA against both themes. Headlines can be loud; paragraphs cannot be grey on black. Native radios or visible custom controls. Focus rings on every field and button. Password reveal already exists; keep it.

**Customer line:** “I can read this on my phone in the car park.”

This is the disability point. A customer with low vision, or anyone on a bright street, should not have to hunt for the price or the time. If they cannot read the pack options, they cannot buy.

---

### 12. Legal Floor

**Fixes:** `/privacy`, `/terms`, `/contact` 404; no robots.txt; no sitemap; every page titled the same.

**Definition:** Ship four pages before the next paid signup: Privacy, Terms, Contact, Classes. Footer links to all four. Unique `<title>` per route. A real sitemap and robots.txt.

**Terms must match Anniversary Billing:** paid month starts today; renewal on the anniversary; cancel keeps the paid month; class credits die at period end unless you choose rollover (default: no rollover, say so).

**Customer line:** “I know what I just agreed to.”

A live Stripe business without privacy or terms is not a polish issue. It is a reason a careful customer closes the tab.

---

### 13. Quiet Admin

**Fixes:** “Bal or Keith?” on public member sign-in; Owner / Admin in the public footer.

**Definition:** Admin sign-in is a typed URL only, or a discreet link on the member sign-in page with no names. Footer for customers: classes, contact, terms, privacy. Not the back office.

**Customer line:** they should never meet Keith unless they meet him in the room.

---

### 14. Honest Titles

**Fixes:** every route titled “Bal Ram Fitness | Membership, training and classes”.

**Definition:** Title equals the job of the page.

- Home: Bal Ram Fitness  
- Classes: Class times | Bal Ram Fitness  
- Join: Start training | Bal Ram Fitness  
- Checkout: Pay | Bal Ram Fitness  
- Account: Your week | Bal Ram Fitness  
- Sign in: Sign in | Bal Ram Fitness

---

### 15. HttpOnly Session

**Fixes:** auth sitting in `localStorage` (`bal-ram-fitness-auth-session-v1`).

**Definition:** Session cookie, httpOnly, secure, same-site. Member state from the server. Local storage is not a login.

**Customer line:** they never think about this. A stolen laptop should not be a stolen membership.

---

## Ambiguity to kill

These are the moments a customer hesitates. Hesitation is where you lose the sale.

| What they think | Why the site causes it | Kill it with |
|---|---|---|
| “Can I even join today?” | Home says wait for the 1st. Join says save now. Account says pay. Checkout says September. | Anniversary Checkout. One story everywhere. |
| “Do Tue and Thu 7pm exist?” | Prices for 8 / 4 / 1. No clock. No day. | Public Week Board. |
| “If I buy 8, do I get *those* nights?” | Pack is an allowance, not a booking. | Hold My Week. |
| “Is £50 or £60 the right number?” | Member pack £30 vs non-member £50, plus £30 floor, footer still £30. | Price the Path. Live total. |
| “When does this renew?” | Copy says “the first of each month” even for a mid-month join. | Print the real next-charge date. |
| “Where is the gym?” | Speak to Bal at the gym. No address. | Find Us. |
| “Have I finished?” | Step 02 / 03, disabled pay, then Finish it. | Charge now. Confirmation is My Week. |
| “Who is Keith?” | Public admin prompt. | Quiet Admin. |
| “What did I just buy?” | Classes with no name, no time, no place. | Named class + time + door on the receipt. |

If two sentences on the site disagree, the customer believes the scarier one and leaves.

---

## Copy that replaces the fog

Use these. Do not add a fifth version.

**Home, under the one punch line**  
Tuesday and Thursday, 7pm. One hour. Pay today, train this week.

**Join, above the total**  
This is your monthly plan. You pay now. Your month starts today.

**Checkout button**  
Pay £50.00 and start today

**Checkout subtext**  
Next charge 15 September. Cancel any time before then to stop the next one.

**Account, paid**  
Tuesday 19:00. Thursday 19:00. That’s your week.

**Account, unpaid basket only**  
Pay £50 to lock Tuesday and Thursday.

Delete every mid-month exception. There is no mid-month exception under Anniversary Billing.

---

## Build order

Do these in this order. Each one makes the next one true.

1. **Anniversary Checkout** — take money today, start the cycle today.  
2. **Public Week Board** + **Hold My Week** — let them pick Tue / Thu 7pm from the same calendar admin already has.  
3. **My Week** — paid customers land on their sessions, not a dead pay wall.  
4. **Price the Path** + live footer total.  
5. **Find Us** + **Legal Floor**.  
6. **Two Frames** + **One Line Then Facts** + **Day First** + **Readable Type**.  
7. **Quiet Admin** + **Honest Titles** + **HttpOnly Session**.

1–3 are the business. 4–5 are trust. 6–7 are craft. Do not ship more slogans before the customer can pay and see Tuesday.

---

## Test account from the walkthrough

- Name: Site Reviewer  
- Email: site.reviewer.aug15.2026@example.com  
- Plan: 8 classes / month, non-member, £50, start recorded as 1 September 2026  
- Card: none taken  

Delete it after you have used it to check the admin calendar. Then walk the new path yourself: pick Tuesday 19:00, Thursday 19:00, pay with 4242 in test, land on My Week.
