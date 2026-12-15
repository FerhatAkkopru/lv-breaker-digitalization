# Design decisions

The choices behind the app, with the measurements and the reasons. The [README](../README.md) has the short version.

## Scope

### Devices

The brief names three device groups, and all three are read:
- **circuit breaker** (3WA): MLFB, option codes, ID number, rated current, yellow label;
- **current transformer:** ratio, serial number, yellow label;
- **voltage transformer:** serial number (and its yellow label, when it is on the photo).

I started with the breaker (the most fields), then made the device type pluggable: a type is a list of fields
with their formats in the core (`domain/device_types.py`) and its reading rules in the OCR adapter
(`ocr/field_rules.py`). Merging photos, trust, review, history and the report work the same for every type.

### Order and panel number from the panel label (brief 3.1)

When a person creates an order,
**Read from photo** reads the order number and the panel number ("TEK H. PANO") from a photo of the panel
label and fills in the form; the person checks the values and saves (`POST /api/panel-labels/read`). For the
order number the value next to or under "ORDER NUMBER / SİPARİŞ" wins, then one starting with 7024, then the
most confident; a value that is not 10 digits is not offered. A short panel number is read a second time on
its own, cut from the end of its line, because OCR is less sure of one or two digits inside a longer line.
A value that is not reliable is marked "check it against the label". When the order number belongs to an
order that exists already, the label is of its next panel: the form offers to add that panel to the order
instead of refusing a second order with the same number. Inside an order, a panel is added by its number. The label photo is not stored: it only fills a form, and the history notes
that the number came from a label photo. The brief asks the developer to provide a sample label: made-up
labels in the style of the brief's SIVACON S8 label are in `docs/images/panel-labels/`, drawn by
`experiments/samples/make_panel_label.py --set` (one order with three panels, a fourth photographed sideways,
and a panel of another order). This one reading runs in the API, not the queue, because the person is
waiting at the form; the API loads the OCR models in the background when it starts.

### Assumptions to confirm

The MLFB block lengths and option codes match the Siemens 3WA catalog. The
customer's sample list holds only breakers, so where transformers go in it is my assumption. The transformer
formats come from six sample photos of three makers.
The ID number (`OE/` + 12 digits), the order number (10 digits) and the yellow label format come from
the sample photos only. A value that doesn't match is not dropped: it goes to the user, who can still
confirm it with a warning.

### Data privacy

Company photos and documents are never committed to this repository.
Tests, examples and this README use made-up order, ID and serial numbers.

## Architecture

### Architecture

Hexagonal (ports & adapters). The business rules live in `core`
and don't depend on the framework, the database or the OCR engine.
The OCR engine, the LLM provider and the login method are the parts most likely to change,
so each of them sits behind an interface. `app/main.py` is the only place that picks the real
implementations and wires them together.

### Stack

Python + FastAPI for the backend, React + TypeScript + Siemens iX for the frontend,
PostgreSQL 18 for the database, Docker Compose to run everything.

### Security

I'm using the [OWASP Top 10:2025](https://owasp.org/Top10/2025/) as a checklist while building.

### Sign-in

For now a demo sign-in (`Authorization: Demo <name>`) with a fixed list of users, so every
change has a name on it. It sits behind an `Authenticator` port, so a real sign-in can replace it
without touching the rest.

## Reading the labels

### Reading approach

OCR first. If a field still needs review after the device's last photo, a vision LLM
gives a second opinion on that field only. Nothing is approved without a person.

### OCR engine

PaddleOCR. I compared PaddleOCR and EasyOCR on 15 breaker photos against values
I read by hand. PaddleOCR got 32 of 33 fields right with no wrong values; EasyOCR got 21, with 2 wrong
and 10 missed. The extraction rules measured there now live in the backend's OCR adapter.
A field skips the second check only if it matches its format, has a confidence of
at least 0.95 and needed no character fixes. The 0.95 comes from a blurred ID that PaddleOCR read
wrong with 0.92 confidence, so it will be revisited when there is more labelled data.
Every reading keeps the region of the photo it came from, so the screen can show the crop next to the value.

### When a field is trusted

A field is marked *ready* only if one OCR reading has the right format,
a confidence of at least 0.95 and needed no character fixes, or if OCR and the LLM read the same value.
Two photos read by the same OCR engine don't count as a second opinion, since the engine tends to
repeat its own mistakes. An LLM reading alone is never enough. Everything else is marked *needs review*.
A device stays a draft until a person approves it, and approval is refused while any field needs review.

### Second opinion

The LLM sits behind a `VisionReader` port; the adapter uses Pydantic AI, so the model is a
setting (`LLM_MODEL=ollama:qwen3-vl:4b-instruct`, `openrouter:...`, `anthropic:...`) and the code stays the same.
Development runs a local model with Ollama, so no photo leaves the machine and there is no quota; a field takes
about 6 s on an Apple Silicon Mac. Only the region OCR read a field from is sent (the crop of the most confident
reading), never a whole photo; a field OCR did not find at all goes to a person without a second opinion. The
model reads with no tools, no reasoning, temperature 0 and a time limit, and must answer `{"value": ...}`; text
on the label is treated as data, and the answer goes through the same format rules as an OCR reading. The worker
asks after the OCR readings are saved, outside any save, so a slow answer never holds the order and nobody's
change makes it ask twice. While it asks, the device is marked so the screen keeps polling; if the LLM is busy,
unreachable or too slow, the reason is stored on the device, shown on screen, and a person can ask again. Free
cloud models were tried first: reasoning models ran out of tokens before answering, then providers answered
`429`; both cases ended as a missing second opinion, never as a failed reading.

### Reading in the background

Reading a photo takes seconds (measured on an Apple Silicon Mac: 4.7–8.7 s per photo, five photos in 35 s
with one worker; much longer under x86 emulation), so the upload does not wait for it. The API checks, cleans and stores the photos,
marks them as waiting and answers at once (`202 Accepted`). A separate reading worker takes waiting photos
from a queue one by one, reads them and saves the readings. The queue is a PostgreSQL table read with
`SELECT ... FOR UPDATE SKIP LOCKED`, so no extra infrastructure is needed and two workers never take the same
photo; more workers can run side by side. A photo held by a worker that stopped answering is given to another
one after a lease; a photo that fails three times is marked as failed with the reason, and a person can try
again. While photos are being read, the device cannot be approved, and the screen asks for the order every
two seconds until every photo is read and the LLM has answered.

### Reading speed

Text detection (finding where text is) took ~80% of the time, because PaddleOCR scans the
photo at full size by default. Scaling it to 1280 px on its longest side for detection, measured on all labelled
photos on an Apple Silicon Mac (`experiments/evaluation/evaluate_reader.py`):

| Device type (photos) | Full size | 1280 px | Results |
|---|---|---|---|
| Circuit breaker (15) | 6.5 s | 5.0 s | the same: 32 of 33 labelled fields right, none wrong |
| Current transformer (5) | 7.6 s | 5.6 s | the same: 15 of 15 |
| Voltage transformer (1, sideways, read turned) | 11.6 s | 8.0 s | the same: 2 of 2 |

960 px was faster still but lost small print (3 of 17 transformer fields in the sandbox), so 1280 is the
default. Several photos of one upload are read in parallel by more workers (`make workers N=3`): each photo
takes as long, the upload is done sooner.

### Photos

An upload is accepted only if Pillow can open it as a JPEG or PNG within the size and
pixel limits; the file name and declared type are ignored. Large photos are scaled down to 4000 px
on the long side instead of being refused. The photo is turned upright using its EXIF orientation and
written again as a new JPEG from its pixels, which removes GPS position, camera details and anything
hidden in the file. It is stored on disk under a random name, and OCR reads this stored copy.
An upload is all or nothing: if one photo is refused, the ones already written are deleted again.

### Turning a photo before upload

Chosen photos wait in a tray where each can be turned a quarter at a time
(or left out) before they are sent, and a tap shows one large to check it; the turns go with the upload and the
server stores the photo turned, so the label is read once. A photo that comes in turned anyway is handled by the
reader: if fields are missing and most of the text stands on its side, it reads the photo turned a quarter
(the direction is taken from the text boxes it found, so usually one extra pass); if nothing could be read
from a photo that has text, it reads it once more turned 180°. On a real upside-down transformer photo this
gave the same values as the upright one.

### Photos of another breaker

A check no single field can make. Different ID numbers (or MLFBs) read on
different photos mean a photo of another breaker probably got in; a warning names the photos, and removing the
wrong one removes the conflict. It does not block approval. The app reads and records what is on the label; it
does not check values against the product catalog (e.g. whether the rated current matches the MLFB), since
the brief does not ask for it.

## Data

### Database

Orders, panels, devices and field values are regular tables, so the search criteria
in the brief (order, panel, device type, serial number) are indexed columns. The machine readings behind
each field are only shown, never searched, so they are a JSONB list on the field row. An order is saved
as a whole in one transaction. Each order has a version number: if two people edit the same order,
the second save is refused instead of silently overwriting the first (optimistic locking).
Schema changes are Alembic migrations, and every migration can be undone (checked by `make db-check-migrations`).

### Working on the same order at the same time

Every answer about an order carries its version as an
`ETag`. Every change must send it back in `If-Match`. A change made on an outdated screen is refused with
`412` and says who changed the order and when, so nobody approves 1000 A while someone else has just
corrected it to 1250 A. A change without `If-Match` is refused with `428`. Each order also records who
changed it last.

### History

Every change writes a line saying who did what and when: photos uploaded, read or removed,
values confirmed (with the value) or taken back, approvals, removals and report downloads. The line is written in the same
transaction as the change, so the history and the order can never disagree; it is never edited, and goes
only when its order is deleted. A removed
breaker's lines stay. The order page and each breaker's page show it behind a "History" toggle; on the order
page each line names its breaker.

### Search (brief 4.5)

The Search page (the magnifier in the left menu) follows the brief's hierarchy. Choosing
an order lists every device of every panel in it with its values; the panel list then offers only that order's
panels (a panel number means something only inside its order), and a device type narrows it further. A text box
finds devices in every order by part of their serial number, ID number, MLFB or yellow label ("which panel holds
...789012?"), from three characters on. The criteria live in the address, so the Back button returns to the same
results and a search can be sent as a link; an order's page links to its search. Only decided values are
searched, not readings nobody kept; the query is parameterised and `%` and `_` are searched as they are. The
order list keeps its own simple filter.

## Screens

### Screens

React + TypeScript with the open-source Siemens iX design system (community theme; the Siemens
brand theme is a matter of one CSS file and one attribute). The browser talks to one origin only: in
development Vite passes `/api` on to the backend, so the backend needs no CORS. The API types are generated
from the backend's OpenAPI schema, so a renamed field breaks the build, not the screen. Server data lives in
TanStack Query's cache; every change sends the ETag of the version on screen.

### Review screen

The device page lists the fields on the left and opens the chosen one on the right (the
choice is kept in the address, `?field=id_no`). Readings with the same value become one card, whoever read
them: the card says which sources agree ("OCR + LLM"), on how many photos and how sure OCR was, so a
disagreement shows at a glance. Each card shows the regions of the photos the value was read from, cut out by
the backend; a tap shows a region large, and from there the whole photo. A person takes a reading as it is,
corrects it, types a value, or confirms an optional field as not on the label. The format rule stays in the
backend: when it refuses a value, the screen asks whether to keep it anyway instead of showing an error. After
each decision the next field that needs review opens. Why a field needs review, and why a device cannot be
approved yet, is said on screen; the backend checks the same rules again. Once the ID number and the MLFB are
decided they appear under the device's name, on its page and on the order page.

### Phones first

The label photos are taken at the panel, so the screens are built for a phone first and
widened for a computer. Every page has one main action at the top; on a phone it becomes a full-width button
under the title. Lists are rows and cards to tap, not tables. On a phone a field's review opens right under
it; on a wide screen it sits next to the list. "Add photos" uses the browser's own file picker, which on a
phone offers the camera or the gallery; on a computer photos can also be dropped on the page. Colour is kept
for meaning: orange only for "waits for your decision".

### Light and dark theme

Both colour schemes of the iX theme are loaded and the `data-ix-color-schema`
attribute picks one. The choice is kept in the browser; without one, the system setting decides. A small
script (`public/theme.js`, a file so the Content-Security-Policy can forbid inline scripts) applies it before the first paint, so the page never flashes in the wrong colours. The
app's own styles use only theme tokens (plus a light petrol tint in the light theme), so both schemes follow.

### Removing a photo

A photo of another device or a blurred one can be removed from its thumbnail. For six
seconds it can be undone: the screen waits before it sends the removal, so undoing only forgets the request
and nothing has to be put back (leaving the page sends it at once). The photo, its file and everything read from it, by OCR and by the LLM, go; every field is
decided again from the readings left, so a conflict caused by the wrong photo goes with it. A value a person
confirmed stays, unless they took it from a reading of that photo alone: then it goes back to review (the
value waits in the input to be checked), and the history says which field. A photo still being read cannot be removed (its
readings would come back), and neither can a photo of an approved device. The record is saved before the file
is deleted, so a failure can leave a file without a record, never a record without its file.

### Correcting and deleting an order

The customer and the cubicle type can be corrected; the history says what
changed. The order number is the order's identity (links, report file names, history), so it is not edited: an
order with a wrong number is deleted and created again. Deleting needs the order number typed in, takes the
order with its panels, breakers, photos, readings and history (the deletion itself goes to the log), and is
refused while a breaker is approved or still being read.

### Removing panels and devices

A panel or a breaker added by mistake can be removed, after one more
question, with its photos, their files and everything read from them; a panel goes with all its breakers or
not at all. An approved breaker is someone's checked work, so it must be reopened first, and a breaker whose
photos are still being read (or whose LLM answer is awaited) is refused, because the worker could still write
to it. The breakers of a panel are numbered by position, so "Circuit breaker 2" becomes 1 when the first goes.

### Taking a decision back

A value chosen by mistake can be taken back (**Undo choice**); the field is decided
from its readings again (`DELETE .../fields/{name}/confirmation`).

## Report

### Customer report

The order's list is made in the customer's own format (the "PL" sheet): a header with
order, customer, cubicle type and who checked it, then pages of seven panel blocks. A block is one breaker:
the yellow label on two lines without its dashes (`-QA1 / -MCB01` → `QA1`, `MCB01`), the rated current, the
ID number, the MLFB and the option codes after `Z `. A current transformer fills the same block with its
yellow label and ratio, and its serial number in the ID cell; a voltage transformer with its yellow label and
serial number. A panel marked as having no devices carries the
customer's own sentence; a panel with two breakers gets two blocks. The ID cell is green when a person
confirmed it, white when it was only read reliably. "Controlled by" names the people who approved devices.
Every rule of this lives in one place in the core (`domain/report.py`); the Excel and the PDF writer only draw
the result on the same grid, so the two files cannot disagree. The PDF is drawn with reportlab and an embedded
font that has the Turkish letters, so no office suite is needed in the image. A report can be downloaded
before the order is finished: it is then a draft, marked on every page and in its file name, and a device
that is not approved shows no values. Every Excel cell is written as text, so a value starting with `=` can
never run as a formula (formula injection). Reports are made on request and never stored or cached.

## Deployment

### Screens in Docker

The frontend image builds the screens and serves them with nginx (unprivileged), which
also passes `/api` to the backend, so the browser talks to one origin. nginx adds the security headers (a
Content-Security-Policy without inline scripts, `X-Frame-Options`, `nosniff`, `no-referrer`, a
`Permissions-Policy` that allows only the camera) and limits each address to 30 API requests a second. The
API sets its own basic headers and `Cache-Control: no-store` too, for when it is reached directly. See
[security.md](security.md).

### Docker image

One image runs the API and the reading worker. The OCR models are downloaded at build time
and baked into it (133 MB of about 2.7 GB), so a container starts without internet access and every copy runs
the same model; at start-up the worker reads a test image, so a broken OCR stops it there instead of on the
first real photo. PaddlePaddle publishes a Linux wheel only for x86_64, so the image is `linux/amd64`; on Apple
Silicon it runs under Rosetta. The containers run as an unprivileged user. PaddlePaddle 3.3 crashes on x86
with oneDNN turned on (Paddle issue #77340, fixed but not released yet), so oneDNN is off by default
(`OCR_ENABLE_MKLDNN`).
