# Changelog

All notable changes to this project are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/), versioning follows [SemVer](https://semver.org/).

## [Unreleased]

## [0.14.0] - 2026-12-15

### Added
- The new order form recognises an order that exists already: when the order number read from a label (or
  typed) is taken, it offers **Add panel N to …** (or **Open order …** without a panel number) instead of the
  "already exists" error. The panel is added with its history note of a label photo, and the order opens

### Removed
- **Read from photo** in the add-panel form: every label is read in the new order form, which adds the panel
  to its order when the order exists

## [0.13.1] - 2026-12-15

### Added
- `make up-release` and `docker-compose.release.yml`: run the images published on ghcr.io without building
- The frontend image is published for linux/arm64 too, so it runs natively on Apple Silicon; its build stage
  runs on the builder's own platform. CI builds both platforms

### Changed
- README: a quick start, the panel label reading (brief 3.1) and the Search page described, the design details
  moved to `docs/design-decisions.md`

## [0.13.0] - 2026-12-14

### Added
- CI/CD with GitHub Actions: on every pull request the backend tests with PostgreSQL, the migrations up and
  down, frontend lint and build, a dependency audit and both Docker images; on a version tag the images on
  ghcr.io and the GitHub release from this file. Dependabot for actions, uv, npm and base images
- `make check`: the backend tests and the frontend lint and build, as CI runs them
- An upside-down label is read too: when nothing at all reads on a photo with text lying flat, it is read once
  more turned half way (the same values as upright on a current transformer photo); a photo that reads costs
  nothing more

### Fixed
- The API container now gets `OCR_CONFIDENCE_THRESHOLD`, `OCR_DETECTION_MAX_SIDE` and `OCR_ENABLE_MKLDNN`, as it
  reads panel labels since 0.12.0; the worker gets `OCR_DETECTION_MAX_SIDE` too

## [0.12.0] - 2026-12-14

### Added
- **Order and panel number from a photo** (brief 3.1): **Read from photo** in the new order and new panel
  forms reads a panel label (the order number, 10 digits, 7024… so far; the panel number after "TEK H. PANO")
  and fills the form in; a new order starts with the panel of its label. Doubtful numbers are marked, a label
  of another order is warned about, the history notes a number kept as read, and the photo is not stored
- `POST /api/panel-labels/read`, read while the request waits with OCR models the API loads when it starts
- Sample panel labels with made-up values, as the brief asks: `docs/images/sample-panel-label.jpg`, and for the
  test scenarios one order with four panels (one photographed sideways) and a panel of another order
  (`experiments/samples/make_panel_label.py [--set]`)
- **Search** page in the left menu (brief 4.5), down the hierarchy of 4.4: an order lists all its panels'
  devices with their values, then one of its panels and a device type narrow them down; text finds orders,
  and devices by ID, MLFB, serial number or yellow label in every order or the chosen one, the matched value
  marked. The criteria stay in the address. The order page links to the list of all its devices
- `GET /api/devices` takes `order_no`, `panel` and `device_type` besides `q`, and answers with each device's
  values
- A photo waiting in the upload tray can be shown large, to see which way it is up before turning it
- `OCR_DETECTION_MAX_SIDE`: photos are scaled to 1280 px for text detection; reading is 23–31% faster with the
  same results on all three device types (`0` scans at full size)
- The evaluation script reads the breakers' CSV labels, counts values found where none is expected, and tries a
  detection size (`--detection-max-side`) and a confidence threshold (`--threshold`)

### Changed
- A sideways label is read again turned only the way a value found already shows, not both ways: a sideways
  label photo 21 s → 6–13 s
- The panel number's confidence is that of its digits read again alone, not of the colon before them (0.79 →
  1.0 on the sample labels); a full-width colon ("：3", as the OCR often reads it) is accepted
- The Orders page filters its own list only; devices are found on the Search page

### Fixed
- The sample images under `docs/images` were ignored by `*.jpg` and never committed

## [0.11.0] - 2026-12-13

### Added
- Current transformers (ratio, serial number, yellow label) and voltage transformers (serial number, yellow
  label), the other two device groups of the brief: their own formats and reading rules, measured on six
  sample photos (17 of 17 fields right); the add tile of a panel offers all three types
- Labels photographed on their side are read again turned a quarter; their crops are shown and sent upright
- Chosen photos can be turned upright (or left out) before upload; the server stores them turned, so they are
  read once (`turns` form field of the upload)
- Device types are pluggable: fields and formats in the core, reading rules per type in the OCR adapter
- History: who did what and when (uploads, readings, decisions with their values, approvals, removals, report
  downloads), written with each change and never edited; `GET /api/orders/{order_no}/history` and a "History"
  section on the order and breaker pages; on the order page each line names its breaker
- Correct an order's customer or cubicle type (`PATCH /api/orders/{order_no}`), and delete an order with
  everything in it (`DELETE /api/orders/{order_no}`, the number typed in to confirm); refused while a breaker
  is approved or being read
- Take a decision on a field back (`DELETE .../fields/{name}/confirmation`, **Undo choice** on the chosen card):
  the field is decided from its readings again
- Device search across all orders by part of the ID number, MLFB, serial number or yellow label
  (`GET /api/devices?q=`), shown under the order list
- A warning when the photos of a breaker seem to show more than one breaker (different IDs or MLFBs on
  different photos)
- Frontend container: the built screens behind nginx with the API on the same origin; `make up` now starts
  everything, the screens are on http://localhost:8080
- `make audit` for known vulnerabilities in the backend and frontend dependencies
- Documentation in `docs/`: architecture, reading and review, security (OWASP Top 10:2025), user guide

### Changed
- When readings disagree, a value that holds the others whole is suggested first (`D80 F40 S08` before `S08`)
- LLM answers get the same character fixes as OCR text (`O` for `0`, a dropped dash) before the format rules
- `make db-check-migrations` builds the image first, so a new migration is always included
- The iX components are a separate, long-cached file; images are fetched once and shared between thumbnails,
  cards and viewers
- OCR results no longer carry an unused copy of each crop; crops are cut from the stored photo when needed
- Removing a photo can be undone for six seconds instead of being asked about first; nothing is sent until then
- Removing a photo takes back a decision that rested on that photo alone (a value read only there): the field
  goes back to review with the value offered to check, and the history names it. Typed values stay

### Fixed
- A large crop no longer spills out of its frame on the reading card

### Security
- Content-Security-Policy without inline scripts, and `X-Frame-Options`, `nosniff`, `no-referrer`,
  `Permissions-Policy` and `Cross-Origin-Opener-Policy` on every answer of the screens
- The API sends `nosniff`, `DENY`, `no-referrer` and `Cache-Control: no-store` on order data itself
- 30 API requests per second per address at nginx, then `429`

## [0.10.0] - 2026-12-13

### Added
- Remove a panel (`DELETE .../panels/{number}`) or a breaker (`DELETE .../devices/{device_id}`) with its photos,
  their files and readings, after one more question on screen; a panel goes with all its breakers or not at all
- Refused while a breaker is approved (`409 device_approved`, reopen it first) or still being read or asked
  about (`409 device_busy`); the screen says why before the button is pressed

## [0.9.0] - 2026-12-13

### Added
- The customer's report (PL list) of an order as PDF and Excel, in the customer's own layout: seven panel
  blocks per page, the yellow label without dashes on two lines, option codes after `Z `, the ID green when a
  person confirmed it, "Controlled by" from the people who approved devices
- `GET /api/orders/{order_no}/report.pdf` and `report.xlsx`; a "Report" menu on the order page
- Drafts: an order that is not ready gives a report marked on every page and in its file name, without the
  values of devices that are not approved; the menu says how many panels are still open

### Security
- Every Excel cell is written as text, so values from photos or people can never run as formulas
- Reports are made on request, never stored, and sent with `Cache-Control: no-store`

## [0.8.0] - 2026-12-13

### Added
- Remove a photo (`DELETE .../photos/{photo_id}`): the photo, its file and its OCR and LLM readings go, and every
  field is decided again without them; values a person confirmed stay
- Light and dark theme, switched from the header (on a phone from the avatar menu); the choice is kept in the
  browser, otherwise the system setting decides
- Photo viewer over the whole screen, and a large view of any crop with a way on to its whole photo
- Search in the order list (order number, customer, cubicle type)
- The ID number and the MLFB appear under a device's name once they are decided

### Changed
- Every screen redesigned for phones first: one main action per page in a header that stays in place, rows and
  cards to tap instead of tables, the field review opening under the field on a phone
- Photos as a strip of thumbnails with their reading status; "Add photos" offers the camera on a phone
- Readings with the same value form one card whatever their source ("OCR + LLM"); the source is a quiet line,
  not a badge
- Status as a dot and a word; orange only for "waits for your decision"
- Changes made by the reading worker are shown as "photo reading", not under its internal name

## [0.7.0] - 2026-12-12

### Added
- Second opinion of a vision LLM through Pydantic AI: after a device's last photo, each field that still needs
  review is read again from the region OCR found it in; the model is a setting (`LLM_MODEL`), developed with a
  local Ollama model (`qwen3-vl:4b-instruct`)
- The screen shows while the LLM is asked and keeps polling until its answers arrive
- When the LLM is busy, unreachable or too slow, the reason is stored on the device and shown, with a button to
  ask again (`POST .../second-opinion`)
- Settings `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, `OLLAMA_BASE_URL`, `OPENROUTER_API_KEY`; the API and the worker
  share them in docker-compose
- Migrations for the device's second-opinion state (`second_opinion_error`, `second_opinion_pending`)

### Changed
- Only cropped regions are sent to the LLM, never whole photos; a field OCR did not find goes to a person
- The LLM is asked outside the save of the OCR readings, so a slow answer never holds the order and a change
  made meanwhile never makes it ask twice; a decision a person made meanwhile is kept

### Security
- The model reads with no tools and no reasoning, at temperature 0 and within a time limit; its answer must be
  `{"value": ...}`, is checked like any OCR reading, and alone never makes a field reliable
- Failures are logged by kind only: no image, no API key, no provider message

## [0.6.0] - 2026-12-11

### Added
- Review screen: choose a field next to the field table and see every reading as a card, grouped by source and
  value, with how many photos agree, the confidence and the regions of the photos it was read from
- Decide a field: take a reading as it is, edit it, type a value, or confirm an optional field as not on the label
- A value with an unexpected format is not an error on screen: the person is asked whether to keep it anyway
- After a decision the next field that needs review opens by itself
- Approve and reopen a device, from the top of the page and below the review once every field is decided;
  the screen says why a device cannot be approved yet, and names the open fields if the backend refuses
- The chosen field is kept in the address, so a reload or a shared link opens the same field

### Changed
- The field table shows field, value and status; confidence and readings moved to the cards
- README gives the measured reading times (4.7–8.7 s per photo, five photos in 35 s with one worker)

## [0.5.0] - 2026-12-10

### Added
- Screens with React, TypeScript and Siemens iX: demo sign-in, order list, new order, order page with panels
  and devices, device page with photo upload
- The screen warns when a change was refused because the order changed meanwhile, and shows the current state
- API types for the screens generated from the backend's OpenAPI schema
- `GET /api/me`; the error shape is described in the OpenAPI schema
- Reading queue: uploads are stored and answered at once (`202`), a separate reading worker reads the photos;
  PostgreSQL table with `SKIP LOCKED`, leases for workers that stop answering, three tries before giving up
- Reading status of each photo (waiting, read, failed with the reason) and `POST .../photos/{id}/retry`
- Upload progress, reading progress and a "Try again" button on the device page; the page refreshes itself
  while photos are being read
- Worker service in Docker Compose, `make workers N=2`, and `make dev-api`, `dev-worker`, `dev-ui` for local work
- Each photo's reading time in the worker log

### Changed
- An upload is all or nothing: photos written before a refusal are deleted again
- A device cannot be approved while its photos are being read
- The API no longer loads the OCR models; `OCR_PRELOAD` is gone
- Photos are kept in `data/photos`, shared by the API, the worker and a locally run backend
- The second opinion of the LLM is asked once the device's last photo is read, on the region cut from the stored photo
- Dockerfile copies the models before the code, so a code change does not rebuild the model layer

### Fixed
- OCR crashed in Docker: PaddlePaddle 3.3 fails on x86 with oneDNN; oneDNN is off by default (`OCR_ENABLE_MKLDNN`),
  and the worker reads a test image at start-up so such a failure shows at once
- A screen refresh that started before a change could overwrite the newer order in the screen's cache

## [0.4.0] - 2026-12-10

### Added
- REST API with FastAPI: orders, panels, devices, photo upload and reading, field confirmation,
  device approval and reopening, photos and crops; interactive documentation at `/docs`
- Changes made on an outdated view of an order are refused: every answer carries the order version as an
  `ETag`, every change must send it in `If-Match` (`412` when outdated, `428` when missing)
- Each order records who changed it last and when
- Demo sign-in behind an authenticator port (`Authorization: Demo <name>`)
- Every reading keeps the region of the photo it came from, so the screen can show a crop next to the value
- Order summaries with panel, device and approval counts for the order list
- Domain errors mapped to HTTP answers with one error shape; unexpected errors hide internals
- Settings read from the environment, with limits and the OCR threshold configurable
- OCR models chosen by setting, optionally loaded at start-up
- Backend Docker image with the OCR models baked in, running as an unprivileged user
- Docker Compose runs migrations once, then the backend, after the database is healthy
- Make targets for running the system, migrations, undoing migrations, backups and restores,
  and a check that every migration can be undone
- Migration adding `updated_by` to orders

### Changed
- Photos larger than the limit are scaled down to 4000 px on the long side instead of being refused
- The database container receives only the PostgreSQL settings instead of the whole `.env`
- README: running with Docker, settings, API overview, use of AI

## [0.3.0] - 2026-12-09

### Added
- PostgreSQL order repository with SQLAlchemy Core: tables for orders, panels, devices, photos and fields
- Optimistic locking with an order version, so concurrent saves cannot overwrite each other
- Alembic with the initial migration
- Integration tests against PostgreSQL
- Photo storage on disk: only real JPEG/PNG images within size and pixel limits, turned upright,
  metadata removed, random file names
- PaddleOCR adapter: the field extraction rules moved from the experiment into the backend; each value
  comes with a crop of its region for the second opinion
- Smoke test that runs the real PaddleOCR on a local photo

### Changed
- OCR reads the stored, cleaned copy of a photo instead of the raw upload

## [0.2.0] - 2026-12-09

### Added
- Backend uv project with pytest
- Format rules for the breaker fields and a circuit breaker field definition
- Field readings and status rules (ready / needs review / confirmed)
- Order, panel and device with approval rules
- Ports for OCR, vision LLM, photo storage and order repository
- Use cases for setting up orders, reading device photos and reviewing devices
- Architecture test that keeps the core free of adapter and third-party imports

## [0.1.0] - 2026-12-09

### Added
- Hexagonal project structure (core / adapters)
- PostgreSQL 18 service with Docker Compose
- README and changelog
- OCR experiments: PaddleOCR and EasyOCR runners in separate environments
- Field extraction rules for the 3WA breaker (MLFB, options, ID, In, yellow label) with unit tests
- Evaluation script comparing both engines with hand-written labels
