# LV Breaker Digitalization

A web application to read the identification and technical data of LV panel primary devices
from photos, let the user check and approve it, and store it by order and panel number.

This project is my case study for the Siemens Quality Control Part-Time Full Stack Developer position.

Documentation: [architecture](docs/architecture.md) · [reading and review](docs/reading-and-review.md) ·
[design decisions](docs/design-decisions.md) · [security](docs/security.md) · [user guide](docs/user-guide.md) ·
[test scenarios](docs/test-scenarios.md)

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

- **Devices:** all three device groups of the brief are read. A device type is its fields and formats in the
  core and its reading rules in the OCR adapter, so the transformers were added without touching the breaker code.
- **Architecture:** hexagonal (ports and adapters). The business rules in `core` depend on no framework,
  database or OCR engine, an architecture test keeps it so, and `app/main.py` wires the real adapters.
- **Reading:** PaddleOCR on the server. On 15 breaker photos it read 32 of 33 fields right and none wrong
  (EasyOCR: 21 right, 2 wrong). A vision LLM gives a second opinion only on doubtful fields, from a crop.
- **Trust:** a field is *ready* only if one OCR reading has the right format, at least 0.95 confidence and no
  character fixes, or if OCR and the LLM agree. Nothing is approved without a person.
- **Background reading:** an upload answers at once; reading workers take photos from a PostgreSQL queue
  (`SKIP LOCKED`), so more workers read in parallel with no extra infrastructure.
- **Working together:** every order carries its version as an `ETag`; a change from an outdated screen is
  refused (`412`) instead of overwriting someone else's. Every change is written to the history.
- **Photos:** checked with Pillow, scaled to 4000 px and written again, so GPS and hidden data are gone.
  Company photos never enter this repository; tests and examples use made-up numbers.
- **Report:** the customer's own list format. One model in the core is drawn as both Excel and PDF, so the two
  cannot disagree, and only approved values are printed.
- **Screens:** React, TypeScript and Siemens iX; built for a phone first, light and dark theme.
- **Docker:** one backend image for the API and the worker with the OCR models inside, so it starts without
  internet; unprivileged containers behind nginx with security headers.

The reasons, the measurements and the smaller decisions are in
[docs/design-decisions.md](docs/design-decisions.md).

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
├── docs/               # design decisions, architecture, reading and review, security, user guide, test scenarios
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
`docker save ghcr.io/<owner>/lv-backend:v0.13.0 ghcr.io/<owner>/lv-frontend:v0.13.0 | gzip > lv-images-v0.13.0.tar.gz`.
The backend image is `linux/amd64`, so on Apple Silicon it runs under Rosetta.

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

`main` is protected: no direct pushes, every change comes through a pull request, the backend, frontend and
image checks must pass, and pull requests are squash-merged.

## Running the OCR experiments

Needs [uv](https://docs.astral.sh/uv/). Photos and labels go under `data/`, which is git-ignored.

```bash
cd experiments/paddle && uv run python run_ocr.py
cd ../easyocr && uv run python run_ocr.py
cd ../evaluation && uv run pytest && uv run python evaluate.py
```

## Use of AI

I used an AI assistant (Claude) throughout this project: to discuss design options, review my reasoning,
draft code and tests, and look things up in library source code. I made the decisions and ran and checked
every step myself. The measurements in this repository (OCR accuracy, speed, image and model sizes) are from
runs on my own machine.
