# LV Breaker Digitalization

A web application to read the identification and technical data of LV panel primary devices
from photos, let the user check and approve it, and store it by order and panel number.

This project is my case study for the Siemens Quality Control Part-Time Full Stack Developer position.

Documentation: [architecture](docs/architecture.md) · [reading and review](docs/reading-and-review.md) ·
[security](docs/security.md) · [user guide](docs/user-guide.md) · [test scenarios](docs/test-scenarios.md)

## Quick start

You need Docker Desktop. On Apple Silicon, turn on *Use Rosetta for x86_64/amd64 emulation* in its settings.

```bash
cp .env.example .env   # change the password in all three places (letters, digits, - _ . ~ only)
make up                # builds the images, then starts the database, migrations, API, worker and screens
```

Open http://localhost:8080 and sign in as `ali`. To try it without company photos, create an order with
**Read from photo** and one of the made-up panel labels in [`docs/images/panel-labels/`](docs/images/panel-labels/);
the [user guide](docs/user-guide.md) walks through the rest and [test scenarios](docs/test-scenarios.md) lists
what to expect. If you received the ready-built images instead of building them, see
[Running the released images](#running-the-released-images).

## What the brief asks, and where it is

| Brief | What the app does |
|---|---|
| 3.1 Order and panel number | Read from a photo of the panel label when an order or a panel is created; every device is stored under its order and panel. Sample labels: `docs/images/panel-labels/` |
| 3.2 Circuit breaker | Yellow label, ID number, rated current (In), MLFB (3WA) and option codes; front and side photos are merged into one device |
| 3.3 Current transformer | Ratio, serial number, yellow label; one record per transformer |
| 3.4 Voltage transformer | Serial number (and the yellow label, when it is on the photo); one record per transformer |
| 4.1 Upload | JPG, JPEG and PNG, several photos at once, each turned before upload if needed |
| 4.2 AI image processing | PaddleOCR on the server, field rules per device type, a vision LLM's second opinion on doubtful fields |
| 4.3 Check and approval | Every value is shown with the region it was read from; a person corrects, types or confirms it and approves the device. Doubtful values are never saved as certain |
| 4.4 Order → Panel → Device type → Device | The data model and every screen follow this hierarchy |
| 4.5 Search | Search page: choose an order, then one of its panels and a device type; or find a device in every order by part of its serial number, ID, MLFB or yellow label |
| 4.6 Report | Excel and PDF per order, in the customer's own list format |
| Outputs: documentation | This README and [`docs/`](docs/README.md) |

## Problem

In the current quality control process, the serial numbers, technical specifications
and yellow label information of the primary devices used in LV panels are checked manually.
The collected information is recorded in Excel files, then converted to PDF and shared with customers.

This means reading and typing everything by hand, a risk of data entry errors,
tracking files per order manually, preparing reports manually, and losing time
when looking for past records.

## Design decisions

**Devices:** the brief names three device groups, and all three are read:
- **circuit breaker** (3WA): MLFB, option codes, ID number, rated current, yellow label;
- **current transformer:** ratio, serial number, yellow label;
- **voltage transformer:** serial number (and its yellow label, when it is on the photo).

I started with the breaker (the most fields), then made the device type pluggable: a type is a list of fields
with their formats in the core (`domain/device_types.py`) and its reading rules in the OCR adapter
(`ocr/field_rules.py`). Merging photos, trust, review, history and the report work the same for every type.

**Order and panel number from the panel label (brief 3.1):** when a person creates an order or adds a panel,
**Read from photo** reads the order number and the panel number ("TEK H. PANO") from a photo of the panel
label and fills in the form; the person checks the values and saves (`POST /api/panel-labels/read`). For the
order number the value next to or under "ORDER NUMBER / SİPARİŞ" wins, then one starting with 7024, then the
most confident; a value that is not 10 digits is not offered. A short panel number is read a second time on
its own, cut from the end of its line, because OCR is less sure of one or two digits inside a longer line.
A value that is not reliable is marked "check it against the label", and a label of another order gives a
warning in the add-panel form. The label photo is not stored: it only fills a form, and the history notes
that the number came from a label photo. The brief asks the developer to provide a sample label: made-up
labels in the style of the brief's SIVACON S8 label are in `docs/images/panel-labels/`, drawn by
`experiments/samples/make_panel_label.py --set` (one order with three panels, a fourth photographed sideways,
and a panel of another order). This one reading runs in the API, not the queue, because the person is
waiting at the form; the API loads the OCR models in the background when it starts.

**Architecture:** Hexagonal (ports & adapters). The business rules live in `core`
and don't depend on the framework, the database or the OCR engine.
The OCR engine, the LLM provider and the login method are the parts most likely to change,
so each of them sits behind an interface. `app/main.py` is the only place that picks the real
implementations and wires them together.

**Reading approach:** OCR first. If a field still needs review after the device's last photo, a vision LLM
gives a second opinion on that field only. Nothing is approved without a person.

**When a field is trusted:** a field is marked *ready* only if one OCR reading has the right format,
a confidence of at least 0.95 and needed no character fixes, or if OCR and the LLM read the same value.
Two photos read by the same OCR engine don't count as a second opinion, since the engine tends to
repeat its own mistakes. An LLM reading alone is never enough. Everything else is marked *needs review*.
A device stays a draft until a person approves it, and approval is refused while any field needs review.

**OCR engine:** PaddleOCR. I compared PaddleOCR and EasyOCR on 15 breaker photos against values
I read by hand. PaddleOCR got 32 of 33 fields right with no wrong values; EasyOCR got 21, with 2 wrong
and 10 missed. The extraction rules measured there now live in the backend's OCR adapter.
A field skips the second check only if it matches its format, has a confidence of
at least 0.95 and needed no character fixes. The 0.95 comes from a blurred ID that PaddleOCR read
wrong with 0.92 confidence, so it will be revisited when there is more labelled data.
Every reading keeps the region of the photo it came from, so the screen can show the crop next to the value.

**Stack:** Python + FastAPI for the backend, React + TypeScript + Siemens iX for the frontend,
PostgreSQL 18 for the database, Docker Compose to run everything.

**Security:** I'm using the [OWASP Top 10:2025](https://owasp.org/Top10/2025/) as a checklist while building.

**Database:** Orders, panels, devices and field values are regular tables, so the search criteria
in the brief (order, panel, device type, serial number) are indexed columns. The machine readings behind
each field are only shown, never searched, so they are a JSONB list on the field row. An order is saved
as a whole in one transaction. Each order has a version number: if two people edit the same order,
the second save is refused instead of silently overwriting the first (optimistic locking).
Schema changes are Alembic migrations, and every migration can be undone (checked by `make db-check-migrations`).

**Working on the same order at the same time:** every answer about an order carries its version as an
`ETag`. Every change must send it back in `If-Match`. A change made on an outdated screen is refused with
`412` and says who changed the order and when, so nobody approves 1000 A while someone else has just
corrected it to 1250 A. A change without `If-Match` is refused with `428`. Each order also records who
changed it last.

**Reading in the background:** reading a photo takes seconds (measured on an Apple Silicon Mac: 4.7–8.7 s per photo, five photos in 35 s
with one worker; much longer under x86 emulation), so the upload does not wait for it. The API checks, cleans and stores the photos,
marks them as waiting and answers at once (`202 Accepted`). A separate reading worker takes waiting photos
from a queue one by one, reads them and saves the readings. The queue is a PostgreSQL table read with
`SELECT ... FOR UPDATE SKIP LOCKED`, so no extra infrastructure is needed and two workers never take the same
photo; more workers can run side by side. A photo held by a worker that stopped answering is given to another
one after a lease; a photo that fails three times is marked as failed with the reason, and a person can try
again. While photos are being read, the device cannot be approved, and the screen asks for the order every
two seconds until every photo is read and the LLM has answered.

**Second opinion:** the LLM sits behind a `VisionReader` port; the adapter uses Pydantic AI, so the model is a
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

**Photos:** An upload is accepted only if Pillow can open it as a JPEG or PNG within the size and
pixel limits; the file name and declared type are ignored. Large photos are scaled down to 4000 px
on the long side instead of being refused. The photo is turned upright using its EXIF orientation and
written again as a new JPEG from its pixels, which removes GPS position, camera details and anything
hidden in the file. It is stored on disk under a random name, and OCR reads this stored copy.
An upload is all or nothing: if one photo is refused, the ones already written are deleted again.

**Sign-in:** for now a demo sign-in (`Authorization: Demo <name>`) with a fixed list of users, so every
change has a name on it. It sits behind an `Authenticator` port, so a real sign-in can replace it
without touching the rest.

**Screens:** React + TypeScript with the open-source Siemens iX design system (community theme; the Siemens
brand theme is a matter of one CSS file and one attribute). The browser talks to one origin only: in
development Vite passes `/api` on to the backend, so the backend needs no CORS. The API types are generated
from the backend's OpenAPI schema, so a renamed field breaks the build, not the screen. Server data lives in
TanStack Query's cache; every change sends the ETag of the version on screen.

**Review screen:** the device page lists the fields on the left and opens the chosen one on the right (the
choice is kept in the address, `?field=id_no`). Readings with the same value become one card, whoever read
them: the card says which sources agree ("OCR + LLM"), on how many photos and how sure OCR was, so a
disagreement shows at a glance. Each card shows the regions of the photos the value was read from, cut out by
the backend; a tap shows a region large, and from there the whole photo. A person takes a reading as it is,
corrects it, types a value, or confirms an optional field as not on the label. The format rule stays in the
backend: when it refuses a value, the screen asks whether to keep it anyway instead of showing an error. After
each decision the next field that needs review opens. Why a field needs review, and why a device cannot be
approved yet, is said on screen; the backend checks the same rules again. Once the ID number and the MLFB are
decided they appear under the device's name, on its page and on the order page.

**Phones first:** the label photos are taken at the panel, so the screens are built for a phone first and
widened for a computer. Every page has one main action at the top; on a phone it becomes a full-width button
under the title. Lists are rows and cards to tap, not tables. On a phone a field's review opens right under
it; on a wide screen it sits next to the list. "Add photos" uses the browser's own file picker, which on a
phone offers the camera or the gallery; on a computer photos can also be dropped on the page. Colour is kept
for meaning: orange only for "waits for your decision".

**Light and dark theme:** both colour schemes of the iX theme are loaded and the `data-ix-color-schema`
attribute picks one. The choice is kept in the browser; without one, the system setting decides. A small
script (`public/theme.js`, a file so the Content-Security-Policy can forbid inline scripts) applies it before the first paint, so the page never flashes in the wrong colours. The
app's own styles use only theme tokens (plus a light petrol tint in the light theme), so both schemes follow.

**Turning a photo before upload:** chosen photos wait in a tray where each can be turned a quarter at a time
(or left out) before they are sent, and a tap shows one large to check it; the turns go with the upload and the
server stores the photo turned, so the label is read once. A photo that comes in turned anyway is handled by the
reader: if fields are missing and most of the text stands on its side, it reads the photo turned a quarter
(the direction is taken from the text boxes it found, so usually one extra pass); if nothing could be read
from a photo that has text, it reads it once more turned 180°. On a real upside-down transformer photo this
gave the same values as the upright one.

**Removing a photo:** a photo of another device or a blurred one can be removed from its thumbnail. For six
seconds it can be undone: the screen waits before it sends the removal, so undoing only forgets the request
and nothing has to be put back (leaving the page sends it at once). The photo, its file and everything read from it, by OCR and by the LLM, go; every field is
decided again from the readings left, so a conflict caused by the wrong photo goes with it. A value a person
confirmed stays, unless they took it from a reading of that photo alone: then it goes back to review (the
value waits in the input to be checked), and the history says which field. A photo still being read cannot be removed (its
readings would come back), and neither can a photo of an approved device. The record is saved before the file
is deleted, so a failure can leave a file without a record, never a record without its file.

**Correcting and deleting an order:** the customer and the cubicle type can be corrected; the history says what
changed. The order number is the order's identity (links, report file names, history), so it is not edited: an
order with a wrong number is deleted and created again. Deleting needs the order number typed in, takes the
order with its panels, breakers, photos, readings and history (the deletion itself goes to the log), and is
refused while a breaker is approved or still being read.

**Removing panels and devices:** a panel or a breaker added by mistake can be removed, after one more
question, with its photos, their files and everything read from them; a panel goes with all its breakers or
not at all. An approved breaker is someone's checked work, so it must be reopened first, and a breaker whose
photos are still being read (or whose LLM answer is awaited) is refused, because the worker could still write
to it. The breakers of a panel are numbered by position, so "Circuit breaker 2" becomes 1 when the first goes.

**Taking a decision back:** a value chosen by mistake can be taken back (**Undo choice**); the field is decided
from its readings again (`DELETE .../fields/{name}/confirmation`).

**History:** every change writes a line saying who did what and when: photos uploaded, read or removed,
values confirmed (with the value) or taken back, approvals, removals and report downloads. The line is written in the same
transaction as the change, so the history and the order can never disagree; it is never edited, and goes
only when its order is deleted. A removed
breaker's lines stay. The order page and each breaker's page show it behind a "History" toggle; on the order
page each line names its breaker.

**Search (brief 4.5):** the Search page (the magnifier in the left menu) follows the brief's hierarchy. Choosing
an order lists every device of every panel in it with its values; the panel list then offers only that order's
panels (a panel number means something only inside its order), and a device type narrows it further. A text box
finds devices in every order by part of their serial number, ID number, MLFB or yellow label ("which panel holds
...789012?"), from three characters on. The criteria live in the address, so the Back button returns to the same
results and a search can be sent as a link; an order's page links to its search. Only decided values are
searched, not readings nobody kept; the query is parameterised and `%` and `_` are searched as they are. The
order list keeps its own simple filter.

**Photos of another breaker:** a check no single field can make. Different ID numbers (or MLFBs) read on
different photos mean a photo of another breaker probably got in; a warning names the photos, and removing the
wrong one removes the conflict. It does not block approval. The app reads and records what is on the label; it
does not check values against the product catalog (e.g. whether the rated current matches the MLFB), since
the brief does not ask for it.

**Customer report:** the order's list is made in the customer's own format (the "PL" sheet): a header with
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

**Screens in Docker:** the frontend image builds the screens and serves them with nginx (unprivileged), which
also passes `/api` to the backend, so the browser talks to one origin. nginx adds the security headers (a
Content-Security-Policy without inline scripts, `X-Frame-Options`, `nosniff`, `no-referrer`, a
`Permissions-Policy` that allows only the camera) and limits each address to 30 API requests a second. The
API sets its own basic headers and `Cache-Control: no-store` too, for when it is reached directly. See
[docs/security.md](docs/security.md).

**Docker image:** one image runs the API and the reading worker. The OCR models are downloaded at build time
and baked into it (133 MB of about 1.6 GB), so a container starts without internet access and every copy runs
the same model; at start-up the worker reads a test image, so a broken OCR stops it there instead of on the
first real photo. PaddlePaddle publishes a Linux wheel only for x86_64, so the image is `linux/amd64`; on Apple
Silicon it runs under Rosetta. The containers run as an unprivileged user. PaddlePaddle 3.3 crashes on x86
with oneDNN turned on (Paddle issue #77340, fixed but not released yet), so oneDNN is off by default
(`OCR_ENABLE_MKLDNN`).

**Reading speed:** text detection (finding where text is) took ~80% of the time, because PaddleOCR scans the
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

**Data privacy:** Company photos and documents are never committed to this repository.
Tests, examples and this README use made-up order, ID and serial numbers.

**Assumptions to confirm:** the MLFB block lengths and option codes match the Siemens 3WA catalog. The
customer's sample list holds only breakers, so where transformers go in it is my assumption. The transformer
formats come from six sample photos of three makers.
The ID number (`OE/` + 12 digits), the order number (10 digits) and the yellow label format come from
the sample photos only. A value that doesn't match is not dropped: it goes to the user, who can still
confirm it with a warning.

## Repository layout

```
.
├── backend/
│   ├── app/core/
│   │   ├── domain/    # order, panel, device, photo and field rules, formats, report layout, warnings, history
│   │   ├── ports/     # interfaces for OCR, vision LLM, photo storage, order repository, reading queue,
│   │   │              # report writers, sign-in
│   │   └── use_cases/ # orders, photos, reading, second opinion, review and approval, lists, search, history,
│   │                  # report
│   ├── app/adapters/inbound/api/           # FastAPI routes, request/response schemas, error mapping
│   ├── app/adapters/outbound/persistence/  # PostgreSQL tables, order repository and reading queue
│   ├── app/adapters/outbound/storage/      # photo checks, cleaning and storage on disk
│   ├── app/adapters/outbound/ocr/          # PaddleOCR, field extraction rules, crops for the LLM
│   ├── app/adapters/outbound/llm/          # vision LLM through Pydantic AI (Ollama, OpenRouter, ...)
│   ├── app/adapters/outbound/report/       # the customer's report drawn as Excel (openpyxl) and PDF (reportlab)
│   ├── app/adapters/outbound/auth/         # demo sign-in
│   ├── app/settings.py # every setting, read from the environment
│   ├── app/main.py     # composition root: builds the API and the reading worker
│   ├── app/worker.py   # the reading worker process
│   ├── migrations/     # Alembic migrations
│   ├── tests/          # unit tests with in-memory fakes, architecture test,
│   │                   # integration tests against PostgreSQL
│   └── Dockerfile      # image for the API and the worker, with the OCR models baked in
├── frontend/           # React + TypeScript + Siemens iX
│   ├── Dockerfile      # builds the screens, serves them with nginx
│   ├── nginx.conf      # one origin: screens and /api; rate limit
│   ├── security-headers.inc  # Content-Security-Policy and other headers
│   └── src/
│       ├── api/        # the only code that talks to the backend; types generated from OpenAPI
│       ├── session/    # demo sign-in
│       ├── common/     # page header, status chips, theme switch, image loading, history
│       ├── orders/     # order list, new order (read from a label photo), order page, search page, report menu
│       └── devices/    # device page: photos, photo and crop viewers, fields and their review
├── docs/               # architecture, reading and review, security, user guide, test scenarios
│   └── images/panel-labels/  # made-up panel labels to try "Read from photo"
├── experiments/        # measurements and tools, not used by the running app
│   ├── paddle/         # runs PaddleOCR on a folder of photos
│   ├── easyocr/        # same for EasyOCR (separate env, both ship OpenCV)
│   ├── evaluation/     # scoring against hand-written labels: the engine comparison and the app's own reader
│   └── samples/        # draws the made-up panel labels
├── .github/            # CI on every pull request, images and release on a version tag, Dependabot
├── docker-compose.yml  # PostgreSQL, a one-shot migration, the API, the worker and the screens, localhost only
├── Makefile            # shortcuts for running, local development, migrations and backups
├── .env.example
└── CHANGELOG.md
```

## Running with Docker

You need Docker Desktop. On Apple Silicon, turn on *Use Rosetta for x86_64/amd64 emulation* in
Docker Desktop settings. The first build takes a while (about 15 minutes under emulation); later
builds reuse the cached layers and take seconds.

```bash
cp .env.example .env   # change the password in all three places (letters, digits, - _ . ~ only)
make up                # db, then migrations, then the API, the reading worker and the screens
```

Open http://localhost:8080 and sign in as `ali`. The API's own documentation is at http://localhost:8000/docs
(**Authorize** with `Demo ali`). Photos are kept in `data/photos` (git-ignored), shared by the
API and the worker. Under emulation on a Mac the worker reads a photo much more slowly than natively; for
day-to-day work use the local setup below.

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop everything; data stays in the `pgdata` and `photos` volumes |
| `make logs` | Follow the API and worker logs |
| `make workers N=2` | Run N reading workers (each loads its own OCR models, about 0.5 GB) |
| `make db-status` | Show the migration the database is at |
| `make db-upgrade` | Apply pending migrations |
| `make db-downgrade` | Undo the last migration (or `TO=<revision>`); asks first, takes a backup and stops the API and worker |
| `make db-backup` | Dump the database to `data/backups/` (git-ignored) |
| `make db-restore FILE=...` | Put a backup back |
| `make db-check-migrations` | In a throwaway database: all migrations up, all down, up again, then compare with the code |
| `make audit` | Look for known vulnerabilities in the backend and frontend dependencies |

Do not run `docker compose config` without `--quiet`: it prints the resolved file, passwords included.

### Running the released images

Every version tag builds both images in GitHub Actions and publishes them as
`ghcr.io/<owner>/lv-backend:<version>` and `ghcr.io/<owner>/lv-frontend:<version>` (and `latest`). They are built
from this repository only, so they hold no company photos and no passwords. To run them without building,
`docker-compose.yml` expects them under the names it builds (`lv-backend:dev`, `lv-frontend:dev`):

```bash
# either pull them (needs read access to the packages: docker login ghcr.io)
docker pull ghcr.io/<owner>/lv-backend:v0.13.0
docker pull ghcr.io/<owner>/lv-frontend:v0.13.0
# or load them from a saved file
docker load -i lv-images-v0.13.0.tar.gz

docker tag ghcr.io/<owner>/lv-backend:v0.13.0 lv-backend:dev
docker tag ghcr.io/<owner>/lv-frontend:v0.13.0 lv-frontend:dev
cp .env.example .env            # change the password in all three places
docker compose up -d --no-build # then http://localhost:8080
```

The saved file is made with
`docker save ghcr.io/<owner>/lv-backend:v0.13.0 ghcr.io/<owner>/lv-frontend:v0.13.0 | gzip > lv-images-v0.13.0.tar.gz`
(about 0.7 GB). The backend image is `linux/amd64`, so on Apple Silicon it runs under Rosetta.

## Running locally

For development, run the database in Docker and everything else natively (fast OCR, reload on change),
each in its own terminal:

```bash
make dev-api       # database in Docker, migrations, API with --reload on :8000
make dev-worker    # the reading worker
make dev-ui        # the screens on http://localhost:5173
```

After a change to the API, `cd frontend && npm run api:types` regenerates the screen's API types.

For the LLM's second opinion with a local model (optional; empty `LLM_MODEL` turns it off):

```bash
brew install ollama && brew services start ollama
ollama pull qwen3-vl:4b-instruct          # 3.3 GB
# in .env: LLM_MODEL=ollama:qwen3-vl:4b-instruct, OLLAMA_BASE_URL=http://localhost:11434/v1
```

In Docker the API and the worker reach the Mac's Ollama as `host.docker.internal`.

### Settings

All settings are environment variables, read in `backend/app/settings.py`.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | PostgreSQL connection |
| `PHOTO_DIR` | `../data/photos` (`/data/photos` in Docker) | Where cleaned photos are stored |
| `DEMO_USERS` | `ali,ayse` | Names accepted by the demo sign-in |
| `OCR_CONFIDENCE_THRESHOLD` | `0.95` | Minimum OCR confidence for a field to skip review |
| `PHOTO_MAX_MB` | `40` | Largest accepted upload |
| `PHOTO_MAX_SIDE` | `4000` | Long side photos are scaled down to |
| `PHOTOS_PER_UPLOAD` | `5` | Photos per upload request |
| `OCR_DETECTION_MODEL` / `OCR_RECOGNITION_MODEL` | `PP-OCRv6_medium_det` / `_rec` | PaddleOCR models |
| `OCR_RECOGNITION_MODEL_DIR` | empty | A fine-tuned recognition model on disk, used instead of the named one |
| `OCR_ENABLE_MKLDNN` | `false` | oneDNN on x86; turn on once a PaddlePaddle release fixes issue #77340 |
| `OCR_DETECTION_MAX_SIDE` | `1280` | Longest side, in pixels, the photo is scaled to for text detection (320–4000; `0` = full size). Detection is most of the reading time; see "Reading speed" |
| `READING_IDLE_SECONDS` | `1` | How often an idle worker looks at the queue |
| `READING_LEASE_MINUTES` | `10` | A photo held longer by a silent worker is given to another one |
| `READING_MAX_ATTEMPTS` | `3` | Tries before a photo is marked as failed |
| `LLM_MODEL` | empty (off) | Pydantic AI model for second opinions, e.g. `ollama:qwen3-vl:4b-instruct` |
| `LLM_TIMEOUT_SECONDS` | `20` | Longest wait for one answer (60 suits a local model that loads on first use) |
| `OLLAMA_BASE_URL` | empty | Ollama's OpenAI-compatible address, e.g. `http://localhost:11434/v1` |
| `OPENROUTER_API_KEY` | empty | Only for `openrouter:` models; read by the provider, never kept in the settings or logged |

## API

Interactive documentation is at `/docs`. Every change needs `Authorization: Demo <name>` and
`If-Match` with the order's current `ETag`, and returns the whole order with its new `ETag`.

| Method | Path | |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET | `/api/me` | Who the sign-in header belongs to |
| POST | `/api/panel-labels/read` | Read the order and panel number from a photo of a panel label (multipart `file`, optional `turn`); nothing is stored (`503 panel_label_reading_off` without OCR) |
| GET / POST | `/api/orders` | List orders with counts / create an order, optionally with its first panel |
| GET | `/api/orders/{order_no}` | One order with its panels, devices, fields and warnings |
| GET | `/api/orders/{order_no}/history` | Who did what, newest first (`?device_id=` for one device) |
| GET | `/api/devices?q=&order_no=&panel=&device_type=` | Devices with their values: by part of their ID, MLFB, serial number or yellow label in every order, or down one order, its panel and a device type |
| POST | `/api/orders/{order_no}/panels` | Add a panel |
| POST | `/api/orders/{order_no}/panels/{number}/no-devices` | Mark a panel as having no devices |
| DELETE | `/api/orders/{order_no}/panels/{number}` | Remove a panel with its devices (`409` while one is approved or busy) |
| POST | `/api/orders/{order_no}/panels/{number}/devices` | Add a device |
| DELETE | `/api/orders/{order_no}/devices/{device_id}` | Remove a device with its photos (`409 device_approved` / `device_busy`) |
| POST | `/api/orders/{order_no}/devices/{device_id}/photos` | Upload photos; answers `202` at once, the worker reads them |
| POST | `/api/orders/{order_no}/devices/{device_id}/photos/{photo_id}/retry` | Queue a photo the reader gave up on again |
| DELETE | `/api/orders/{order_no}/devices/{device_id}/photos/{photo_id}` | Remove a photo and what was read from it (`409 photo_being_read` while it is read) |
| PUT | `/api/orders/{order_no}/devices/{device_id}/fields/{field_name}` | Confirm or correct a field |
| POST | `/api/orders/{order_no}/devices/{device_id}/approve` / `reopen` | Approve a device / reopen it |
| POST | `/api/orders/{order_no}/devices/{device_id}/second-opinion` | Ask the LLM again, e.g. after it was unreachable (`409 second_opinion_off` without an LLM) |
| GET | `/api/orders/{order_no}/report.pdf` / `report.xlsx` | The customer's report; a draft (`_DRAFT`, `X-Report-Draft: true`) while the order is not ready |
| GET | `/api/photos/{name}` and `/api/photos/{name}/crop` | A stored photo / the region a value was read from |

Errors share one shape (`error` code, `message`, optional `details`); unexpected errors never show internals.

## Running the tests

The core is plain Python with no third-party dependencies, so it is tested without OCR, an LLM or a database.

```bash
cd backend && uv run pytest
```

`tests/architecture` fails if anything in `app/core` imports an adapter or a third-party package.

The integration tests need a separate, empty database. They are skipped when `TEST_DATABASE_URL` is not set:

```bash
docker compose exec db createdb -U lvapp lvapp_test   # once, from the repository root
cd backend && uv run --env-file ../.env pytest
```

The screens are checked by the TypeScript compiler and oxlint:

```bash
cd frontend && npm run build && npm run lint
```

A smoke test runs the real PaddleOCR on one photo of your own (it stays in the git-ignored `data/` folder):

```bash
cd backend && OCR_SAMPLE_PHOTO=../data/raw/circuit_breaker/<photo>.jpeg uv run pytest -s tests/integration/test_paddle_ocr_smoke.py
```

`make check` runs the backend tests and the frontend lint and build in one go, as CI does.

## CI/CD

GitHub Actions, in `.github/workflows/`; no secret has to be set up.

| Workflow | When | What |
|---|---|---|
| `ci.yml` | every pull request and push to `main` | **backend**: `uv sync --locked`, all tests with the integration tests against a throwaway PostgreSQL 18, every migration up, down to nothing, up again and `alembic check`; **frontend**: `npm ci`, oxlint, type-check and build; **audit**: pip-audit and `npm audit` on what ships; **images**: both Docker images build |
| `release.yml` | a version tag `v*.*.*` | publishes `ghcr.io/<owner>/lv-backend` and `lv-frontend` with the version and `latest`, then the GitHub release with that version's notes from `CHANGELOG.md` (skipped when the release was made by hand) |
| `dependabot.yml` | weekly | pull requests for outdated GitHub Actions, uv and npm packages (the Siemens iX ones together) and base images; CI checks each |

A release is then: notes under `## [x.y.z] - date` in `CHANGELOG.md`, the version in `backend/app/version.py`,
merge, then `git tag -a vx.y.z -m "..." && git push origin vx.y.z`.

## Running the OCR experiments

Needs [uv](https://docs.astral.sh/uv/). Photos and labels go under `data/`, which is git-ignored.

```bash
cd experiments/paddle && uv run python run_ocr.py
cd ../easyocr && uv run python run_ocr.py
cd ../evaluation && uv run pytest && uv run python evaluate.py
```

## Development

- `main` always works and is protected: no direct pushes, every change comes through a pull request, the
  backend, frontend and image checks must pass, and pull requests are squash-merged so `main` stays linear.
  (The first versions were merged with merge commits.)
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).
- Versions are tagged and listed in [CHANGELOG.md](CHANGELOG.md).

## Use of AI

I used an AI assistant (Claude) throughout this project: to discuss design options, review my reasoning,
draft code and tests, and look things up in library source code. I made the decisions, ran and checked
every step myself, and can explain each part of the code. Measurements in this README (OCR accuracy,
image and model sizes) are from runs on my own machine.
