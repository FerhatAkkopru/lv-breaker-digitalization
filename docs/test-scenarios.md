# Test scenarios

Hand tests of every feature, with what should happen. Run them before a demo or a release, in order: later
scenarios use the order made in the earlier ones. The automated tests (`uv run pytest`, `npm run build && npm run
lint`) check the rules; these check that a person can actually do the work on the screens.

Put a tick in the last column as you go, and note anything unexpected under the table.

## Before you start

- `make up`, then open http://localhost:8080 (`make down` first if something already listens on 8000 or 8080).
- Have ready: 3–5 photos of one breaker (front label, side label, yellow label), one photo of a **different**
  breaker, one blurred photo, and a non-image file renamed to `.jpg`. Keep them in `data/`, never in the repo.
- Use a made-up order number such as `1234567890`. On slides and screenshots mask real ID numbers.
- A second browser window (or a private window) signed in as another demo user, for the scenarios marked *two
  people*.

## 1. Sign-in and screens

| # | Do | Expect | ✓ |
|---|---|---|---|
| 1.1 | Open the app without signing in | The sign-in screen; nothing else loads | |
| 1.2 | Sign in as `nobody` | "This name is not on the demo user list." | |
| 1.3 | Sign in as `ali` | The order list; the user icon shows `ali` | |
| 1.4 | Switch the theme with the sun/moon icon, reload | The theme stays after the reload | |
| 1.5 | Make the window phone-sized (or open on a phone) | The menu folds away; every screen below is usable with a thumb | |

## 2. Orders and panels

| # | Do | Expect | ✓ |
|---|---|---|---|
| 2.1 | **New order** with `123` | Refused: not a valid order number | |
| 2.2 | New order `1234567890`, customer and cubicle type filled in | The order page opens, "no panels yet" | |
| 2.3 | Create `1234567890` again | Refused: already exists | |
| 2.4 | Add panel 1, then panel 1 again | The second is refused | |
| 2.5 | Add panel 2, **Mark as having no devices** | Panel 2 is *Complete* without devices | |
| 2.6 | Add panel 3, remove it with the bin icon (answer the question) | Panel 3 is gone; history: "removed panel 3" | |
| 2.7 | Pen next to **+ Panel**: change the customer, **Save** | The new customer under the title; history: "corrected the order: customer: …"; the order number cannot be edited | |
| 2.8 | New order `1234567899`, then its bin icon; type `123` | **Delete order** stays off until the whole number is typed | |
| 2.9 | Type `1234567899`, **Delete order** | Back on the order list, the order is gone | |
| 2.10 | **New order** → **Read from photo** with `docs/images/sample-panel-label.jpg` | After a few seconds the order number is `7024012345`, *Read from the label photo*; history after creating: "…: number read from a photo of the panel label" | |
| 2.11 | **New order** → **Read from photo**, same photo again | "Order 7024012345 exists already"; instead of **Create order**: **Add panel 12 to 7024012345**, which adds panel 12 and opens the order | |
| 2.12 | **New order**, type `7024012345` by hand, no first panel | "Order 7024012345 exists already"; **Open order 7024012345** opens it, no **Create order** | |
| 2.13 | **Read from photo** with a photo of a breaker | "No order or panel number could be read"; the fields stay as they were | |

One order with several panels, and several devices in one panel (brief 3.3 and 3.4: each device its own
record). The labels are in `docs/images/panel-labels/`, drawn with made-up values
(`python experiments/samples/make_panel_label.py --set`).

| # | Do | Expect | ✓ |
|---|---|---|---|
| 2.14 | **New order** → **Read from photo** with `7024012345-panel-1.jpg`, **Create order** | Order number `7024012345` and **First panel** `1` filled in; the order opens with panel 1 | |
| 2.15 | **New order** → **Read from photo** with `7024012345-panel-2.jpg`, **Add panel 2 to 7024012345**; the same with `-3` | Panels 2 and 3 in the same order; history: "added panel N: number read from a photo of the panel label" | |
| 2.16 | **New order** → **Read from photo** with `7024012345-panel-4-sideways.jpg`, **Add panel 4 to 7024012345** | Panel 4, read although the label lies on its side (it may take one more read, ~6–14 s) | |
| 2.17 | **New order** → **Read from photo** with `7024054321-panel-1.jpg`, **Create order** | A new order 7024054321 with panel 1; order 7024012345 is not changed | |
| 2.17b | **New order** → **Read from photo** with `7024012345-panel-1.jpg`, **Add panel 1 to 7024012345** | Refused: panel 1 exists already; nothing changes | |
| 2.18 | Panel 1: **Add current transformer** twice and **Add voltage transformer** once; panel 2: **Add circuit breaker** twice | *Current transformer 1* and *2*, *Voltage transformer 1*, *Circuit breaker 1* and *2*: each with its own photos, values and approval | |
| 2.19 | Report of the order (Excel and PDF) | Every device on its own line under its panel | |

## 3. Photos and reading

| # | Do | Expect | ✓ |
|---|---|---|---|
| 3.1 | Panel 1 → **Add circuit breaker** | *Circuit breaker 1*, no photos yet | |
| 3.2 | Upload the non-image file | Refused, nothing is stored | |
| 3.3 | Upload six photos at once | "Upload at most 5 photos at once." | |
| 3.3b | Choose a photo whose label lies on its side, turn it in the tray until the label reads upright, upload | The thumbnail is upright; the values are read in about the time of one upright photo | |
| 3.3c | Choose an upside-down photo, click it in the tray | It is shown large; **Turn a quarter** twice makes the label read upright, there and in the thumbnail | |
| 3.3d | Upload an upside-down photo without turning it | Its values are read all the same (one more OCR run); their crops are shown upright | |
| 3.4 | Upload the 3–5 photos of the breaker | Thumbnails with a spinner, then ticks one by one; you can leave the page meanwhile | |
| 3.5 | Watch the fields while photos are read | **Approve** stays off until every photo is read | |
| 3.6 | Tap a thumbnail | The photo opens large; the arrows (or ← →) go to the next one, the back arrow closes it | |
| 3.7 | Upload the blurred photo | Read, but its values are weak or missing; nothing becomes trusted from it alone | |
| 3.8 | Stop the worker (`docker compose stop worker`) during a reading, start it again | The photo is read after the restart, not lost | |

## 4. Review

| # | Do | Expect | ✓ |
|---|---|---|---|
| 4.1 | Look at the field list | Each field is *Read reliably*, *Needs review* or empty, with a reason on the right when it needs review | |
| 4.2 | Open a field read on several photos | One card per different value, "N readings, photos …", a crop per photo | |
| 4.3 | Tap a crop, then **Whole photo** | The crop large, then the whole photo it came from | |
| 4.4 | **Use this value** on a *Needs review* field | *Confirmed · ali*; the next open field opens by itself | |
| 4.5 | On that card, **Undo choice** | Back to how the readings decided it; history: "took back the decision on: …" | |
| 4.6 | Pencil on a card, change one character, **Save** | The corrected value is confirmed | |
| 4.7 | **Type another value** with a wrong format (e.g. `OE/1`) | Asked whether to keep it anyway; **Cancel** keeps nothing | |
| 4.8 | Same again, **Keep it anyway** | Confirmed with "unexpected format, kept on purpose"; history says so | |
| 4.9 | **Undo** next to "Confirmed" for that typed value | The field needs review again | |
| 4.10 | On *MLFB options (Z=)*, **Not on the label** | Confirmed as empty; for a required field the button is not there | |
| 4.11 | With `LLM_MODEL` set: a field in doubt after the last photo | An *LLM* reading appears on the same crop; LLM alone never makes a field *Read reliably* | |
| 4.12 | With the LLM unreachable (stop Ollama) | A bar says why there is no second opinion; **Ask again** works once it is back | |

## 5. Removing photos

| # | Do | Expect | ✓ |
|---|---|---|---|
| 5.1 | Upload the photo of the **other** breaker | An orange bar: the photos may show more than one breaker, naming the photos; the ID field shows two cards | |
| 5.2 | Remove that photo (bin on its thumbnail) | The photo greys out, "Photo N removed … Undo" with a bar running out | |
| 5.3 | **Undo** before the bar runs out | The photo is back as it was; nothing was sent, no history line | |
| 5.4 | Remove it again and wait | The photo, the orange bar and its card are gone; the field is decided from the rest | |
| 5.5 | Remove a photo and go back to the order at once | The removal still happens (check the breaker again) | |
| 5.6 | Look at a photo while it is being read | No bin icon: it cannot be removed until it is read | |
| 5.7 | Confirm a value that only one photo shows, then remove that photo | The field needs review again, the value waits in the input with "The photo this value was read from was removed…"; history: "decision to check again: …" | |
| 5.8 | Confirm a value two photos show, remove one of them | The decision stays | |
| 5.9 | Type a value yourself, then remove a photo | The typed value stays | |

## 5b. Transformers

| # | Do | Expect | ✓ |
|---|---|---|---|
| 5b.1 | In a panel, the add tile → **Current transformer** | *Current transformer 1* opens with Ratio, Serial number, Yellow label | |
| 5b.2 | Upload a current transformer photo with "Ratio …/… A" and "S.N…" | Ratio and serial number read; the yellow label too when it is on the photo | |
| 5b.3 | Upload one with the ratio as a fraction (number over 1 or 5, "A" on the left) and "Nr." | Ratio read as `…/5A`, serial number as `../......` | |
| 5b.4 | **Voltage transformer**, upload a photo where the label lies on its side | Serial number read; its crop is shown upright | |
| 5b.5 | Add a second current transformer | Named *Current transformer 2*; breakers keep their own numbering | |
| 5b.6 | Approve one of each type, download the report | Each in its own block; serial numbers in the ID cell, the ratio under the yellow label | |
| 5b.7 | Search part of a transformer's serial number | Found, with "Serial number · … · Current transformer 1" | |

## 6. Approve, reopen, remove

| # | Do | Expect | ✓ |
|---|---|---|---|
| 6.1 | **Approve** while a field needs review | Off, with the reason on hover | |
| 6.2 | Decide every field, **Approve** | *Approved by ali*; nothing can be changed, photos cannot be added or removed | |
| 6.3 | Try to remove the approved breaker, then to delete the order | Both off, saying to reopen first | |
| 6.4 | **Reopen**, change a value, approve again | Works; history shows reopen and the new approval | |
| 6.5 | Add a second breaker by mistake, remove it | It is gone with its photos; *Circuit breaker 2* becomes 1 if the first is removed | |

## 7. Report

| # | Do | Expect | ✓ |
|---|---|---|---|
| 7.1 | While a panel is open: **Report → PDF** and **Excel** | File names end in `_PL_DRAFT`; "DRAFT" on every page; unapproved breakers show "ONAY BEKLİYOR" | |
| 7.2 | Complete every panel, download both again | `…_PL.pdf` / `.xlsx` without DRAFT | |
| 7.3 | Lay the PDF next to the customer's sample | Same columns and order; yellow label on two lines without dashes; the ID cell green when a person confirmed it; "Controlled by" lists the approvers | |
| 7.4 | Type `=1+1` as a value (keep it anyway), open the Excel | Shown as text, not a formula | |
| 7.5 | Order list | The order shows *Ready for report* | |

## 8. Search, history, two people

| # | Do | Expect | ✓ |
|---|---|---|---|
| 8.1 | **Search** (magnifier in the left menu), 2 characters | Only matching orders; devices are searched from 3 characters | |
| 8.2 | Search part of an ID number, of an MLFB, of a yellow label | Matching devices from every order, each a link to its page; **Back** from one returns to the same results | |
| 8.2b | **Search**: order `7024012345` of scenarios 2.14–2.18, nothing else | Every device of the order, panel by panel, with its values | |
| 8.2c | The panel list before and after choosing the order | Off before; then only that order's panels | |
| 8.2d | Order `7024012345`, *Panel 1*, *Current transformer* | Current transformer 1 and 2 of panel 1, nothing else | |
| 8.2e | Clear the order, type part of a serial number | Devices with it in every order; the panel choice went with the order | |
| 8.3 | Order page → **History** | Newest first; every breaker line names *Panel · Circuit breaker* as a link, or *removed breaker* | |
| 8.4 | Breaker page → **History** | Only that breaker's lines | |
| 8.5 | *Two people*: both open the same breaker; `ali` confirms a field, then `ayse` confirms another without reloading | `ayse` is told `ali` changed the order in between; after a reload her change goes through | |

## 9. Security and operations

| # | Do | Expect | ✓ |
|---|---|---|---|
| 9.1 | `curl -i localhost:8080/api/orders` (no sign-in) | `401` | |
| 9.2 | `curl -sI localhost:8080 \| grep -i -E "content-security\|x-frame\|nosniff"` | All three headers are there | |
| 9.3 | Browser console on every screen | No errors, no CSP violations | |
| 9.4 | Upload a photo with GPS data; in the viewer save it (right-click → Save image) and check its EXIF | No EXIF, no GPS | |
| 9.5 | `make audit` | No known vulnerabilities | |
| 9.6 | `make db-backup`, then `make db-restore FILE=...` | The orders are the same afterwards | |
| 9.7 | `make db-check-migrations` | Every migration up, down and up again; no difference to the code | |
| 9.8 | `git status` and `git log -p` on the release branch | No photos, PDFs, `.env` or real ID numbers | |

## Notes

<!-- What went wrong, with the scenario number, e.g. "4.6: the input lost focus on a phone" -->
