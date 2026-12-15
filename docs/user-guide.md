# User guide

For the quality control person who checks the breakers of an order. The screens work on a phone (to take the
photos at the panel) and on a computer (to review at a desk). Values in this guide are made up.

## 1. Sign in

Open the app and enter your name. Every change you make is recorded under this name. The sun/moon button
switches between the light and the dark theme (on a phone it is in the menu behind your avatar).

## 2. Find or create the order

**Orders** lists every order with how many of its devices are approved; the box above it filters the list by
number, customer or cubicle type.

**Search** (the magnifier in the left menu) finds saved data again, down the same hierarchy the data is kept
in: order, panel, device type. Choose an **order** to list all its panels' devices with their values; then
one of **its panels** (the list holds that order's panels only: every order has its own panel 3) or a
**device type** to narrow them down. The text box finds orders by number or customer and, from three
characters on, devices by ID number, MLFB, serial number or yellow label, in every order or in the chosen
one, e.g. `789012` finds the breaker with ID `OE/123456789012` and tells you its order, panel and position;
the value the text was found in is marked. The search stays in the address, so **Back** from a device
returns to the same results. The magnifier on an order's page opens it with that order chosen.

**New order** asks for the 10-digit order number, the customer and the cubicle type. **Read from photo** fills
in the order number and the **First panel** from a photo of the panel label (a few seconds; the photo is not
kept), so the order starts with the panel the label is on. A number read
surely shows *Read from the label photo*; a doubtful one is marked in orange: compare it with the label before
creating the order. When the order exists already (you read the label of its next panel), the form says so
and offers **Add panel N to …** instead: the panel is added to that order and its page opens. With no panel
number it offers **Open order …**. The history notes a number kept as it was read. On the order page,
**+ Panel** adds a panel by its number.

On the order page, the pen next to **+ Panel** corrects the customer or the cubicle type. The order number
cannot change; an order created with a wrong number is deleted with the bin icon next to it and created again.
To delete, type the order number: the order goes with its panels, breakers, photos and history, and cannot be
brought back. An order with approved breakers is deleted only after they are reopened.

## 3. Panels and devices

On the order page, **+ Panel** adds the next panel (you can change its number). In each panel, the last tile
adds a device: **Circuit breaker**, **Current transformer** or **Voltage transformer**; the new device opens.
Devices are numbered per type in their panel (*Current transformer 2*). A panel without any breaker for the list is marked with **Mark as
having no devices**; the report then prints the customer's sentence for it.

Something added by mistake is removed with the bin icon (panel: next to its title; device: at the top of its
page), after one more question. Its photos and readings go with it. An approved device must be reopened first.

## 4. Photos

On the breaker's page, **Add photos**: on a phone choose the camera, on a computer pick files or drop them on
the page. Take every label of the breaker: the front type label (MLFB, ID, In), the options (`Z=`), the yellow
label. Up to five photos at a time. The chosen photos wait in a tray first: turn any photo whose label lies
on its side with the turn button until the text reads upright (or leave one out with ×), then **Upload**.
Click a photo (or its magnifier) to see it large first, when the small one does not show which way is up.
Upright photos are read faster.

The photos are read in the background (a few seconds each); you can leave the page. Each thumbnail shows its
state: a spinner while it is read, a tick when it is read, a red frame if it could not be read (tap it and
**Try again**). Tap a thumbnail to see the photo large. The bin icon on a thumbnail removes that photo and
everything read from it, e.g. a photo of the neighbouring breaker. For a few seconds the photo stays greyed out
with **Undo** below it; only then is it really removed. Leaving the page sends the removal at once.

## 5. Review

The fields of the breaker are listed with their state:

- **Read reliably** (blue): read with high confidence, or OCR and the LLM agree. No action needed, but you can
  still look and change it.
- **Needs review** (orange): your decision is needed. The reason is written above the readings.
- **Confirmed** (green): decided by a person, with their name.

Tap a field to open it. Every different value that was read is a card with the crops of the photos it came
from (tap a crop to enlarge it, then **Whole photo** for context). Then:

- **Use this value** on the right card (the suggested one is highlighted), or the pencil to correct it first;
- **Type another value** if no card is right;
- **Not on the label** for an optional field that the breaker does not have.

If a value does not look like the expected format, you are asked whether to keep it anyway. After each
decision the next open field opens by itself.

Chose the wrong card? **Undo choice** on that card takes your decision back (for a typed value, **Undo** next to
"Confirmed"). If you remove the photo a chosen value was read from, and no other photo shows it, the field asks
for review again: the value waits in the input, check it on the label and **Save**.

An orange bar at the top warns when *the photos may show more than one breaker*: different ID numbers were
read on different photos. Remove the photo of the other breaker.

## 6. Approve

When no field needs review and every photo is read, **Approve** at the top becomes active. An approved breaker
is read-only; **Reopen** makes it editable again (it then needs to be approved again).

## 7. Report

On the order page, **Report → PDF** or **Excel** downloads the customer's list (PL) in their own layout. Until
every panel is complete the file is a **draft**: it says so on every page and in its name, and breakers that
are not approved show "ONAY BEKLİYOR" instead of values. The ID cell is green when a person confirmed it.

## 8. History

At the bottom of the order page and of each breaker's page, **History** shows who did what and when: photos
uploaded and read, values confirmed or taken back, approvals, removals and report downloads. On the order page
each line names its breaker (*Panel 1 · Circuit breaker 2*, a link to it), or says *removed breaker*.
