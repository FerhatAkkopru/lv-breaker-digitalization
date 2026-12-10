# LV Breaker Digitalization

A web application to read the identification and technical data of LV panel primary devices
from photos, let the user check and approve it, and store it by order and panel number.

This project is my case study for the Siemens Quality Control Part-Time Full Stack Developer position.

## Problem

In the current quality control process, the serial numbers, technical specifications
and yellow label information of the primary devices used in LV panels are checked manually.
The collected information is recorded in Excel files, then converted to PDF and shared with customers.

This means reading and typing everything by hand, a risk of data entry errors,
tracking files per order manually, preparing reports manually, and losing time
when looking for past records.

## Decisions so far

**Device:** I'm starting with the circuit breaker, since it has the most fields to read
(order and panel number, 3WA product code, ID number, rated current, yellow label).

**Architecture:** Hexagonal (ports & adapters). The business rules live in `core`
and don't depend on the framework, the database or the OCR engine.
The OCR engine, the LLM provider and the login method are the parts most likely to change,
so each of them sits behind an interface. `app/main.py` is the only place that picks the real
implementations and wires them together.

**Reading approach:** OCR first. If a field has low confidence or the wrong format,
a vision LLM gives a second opinion on that field only. Nothing is saved without the user's approval.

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

**Photos:** An upload is accepted only if Pillow can open it as a JPEG or PNG within the size and
pixel limits; the file name and declared type are ignored. Large photos are scaled down to 4000 px
on the long side instead of being refused. The photo is turned upright using its EXIF orientation and
written again as a new JPEG from its pixels, which removes GPS position, camera details and anything
hidden in the file. It is stored on disk under a random name, and OCR reads this stored copy.

**Sign-in:** for now a demo sign-in (`Authorization: Demo <name>`) with a fixed list of users, so every
change has a name on it. It sits behind an `Authenticator` port, so a real sign-in can replace it
without touching the rest.

**Docker image:** the OCR models are downloaded at build time and baked into the image (133 MB of
about 1.6 GB), so the container starts without internet access and every copy runs the same model.
PaddlePaddle publishes a Linux wheel only for x86_64, so the image is `linux/amd64`; on Apple Silicon
it runs under Rosetta. The container runs as an unprivileged user.

**Data privacy:** Company photos and documents are never committed to this repository.
Tests, examples and this README use made-up order, ID and serial numbers.

**Assumptions to confirm:** the MLFB block lengths and option codes match the Siemens 3WA catalog.
The ID number (`OE/` + 12 digits), the order number (10 digits) and the yellow label format come from
the sample photos only. A value that doesn't match is not dropped: it goes to the user, who can still
confirm it with a warning.

## What's in the repository now

```
.
├── backend/
│   ├── app/core/
│   │   ├── domain/    # order, panel, device, field status rules, format rules
│   │   ├── ports/     # interfaces for OCR, vision LLM, photo storage, order repository, sign-in
│   │   └── use_cases/ # create order, add panel/device, read photos, confirm, approve, list
│   ├── app/adapters/inbound/api/           # FastAPI routes, request/response schemas, error mapping
│   ├── app/adapters/outbound/persistence/  # PostgreSQL tables and order repository
│   ├── app/adapters/outbound/storage/      # photo checks, cleaning and storage on disk
│   ├── app/adapters/outbound/ocr/          # PaddleOCR, field extraction rules, crops for the LLM
│   ├── app/adapters/outbound/auth/         # demo sign-in
│   ├── app/settings.py # every setting, read from the environment
│   ├── app/main.py     # composition root: builds the real adapters and the app
│   ├── migrations/     # Alembic migrations
│   ├── tests/          # unit tests with in-memory fakes, architecture test,
│   │                   # integration tests against PostgreSQL
│   └── Dockerfile      # backend image with the OCR models baked in
├── docs/
├── experiments/        # OCR engine comparison, not used by the app
│   ├── paddle/         # runs PaddleOCR on a folder of photos
│   ├── easyocr/        # same for EasyOCR (separate env, both ship OpenCV)
│   └── evaluation/     # field extraction rules, tests, scoring against hand-written labels
├── docker-compose.yml  # PostgreSQL, a one-shot migration and the backend, reachable only from localhost
├── Makefile            # shortcuts for running, migrations and backups
├── .env.example
└── CHANGELOG.md
```

## Running with Docker

You need Docker Desktop. On Apple Silicon, turn on *Use Rosetta for x86_64/amd64 emulation* in
Docker Desktop settings. The first build takes a while (about 15 minutes under emulation); later
builds reuse the cached layers and take seconds.

```bash
cp .env.example .env   # change the password in all three places (letters, digits, - _ . ~ only)
make up                # db, then migrations, then the backend
```

Open http://localhost:8000/docs, click **Authorize** and enter `Demo ali`. The backend reports
*healthy* (`docker compose ps`) once the OCR models are loaded.

| Command | What it does |
|---|---|
| `make up` / `make down` | Start / stop everything; data stays in the `pgdata` and `photos` volumes |
| `make logs` | Follow the backend log |
| `make db-status` | Show the migration the database is at |
| `make db-upgrade` | Apply pending migrations |
| `make db-downgrade` | Undo the last migration (or `TO=<revision>`); asks first, takes a backup and stops the backend |
| `make db-backup` | Dump the database to `data/backups/` (git-ignored) |
| `make db-restore FILE=...` | Put a backup back |
| `make db-check-migrations` | In a throwaway database: all migrations up, all down, up again, then compare with the code |

Do not run `docker compose config` without `--quiet`: it prints the resolved file, passwords included.

## Running the backend locally

For development, run only the database in Docker and the backend with [uv](https://docs.astral.sh/uv/),
which reloads on every change:

```bash
docker compose up -d db
cd backend
uv run --env-file ../.env alembic upgrade head
uv run --env-file ../.env uvicorn app.main:create --factory --reload
```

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
| `OCR_PRELOAD` | `false` (`true` in Docker) | Load the OCR models at start-up instead of on the first photo |
| `OCR_DETECTION_MODEL` / `OCR_RECOGNITION_MODEL` | `PP-OCRv6_medium_det` / `_rec` | PaddleOCR models |
| `OCR_RECOGNITION_MODEL_DIR` | empty | A fine-tuned recognition model on disk, used instead of the named one |

## API

Interactive documentation is at `/docs`. Every change needs `Authorization: Demo <name>` and
`If-Match` with the order's current `ETag`, and returns the whole order with its new `ETag`.

| Method | Path | |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET / POST | `/api/orders` | List orders with counts / create an order |
| GET | `/api/orders/{order_no}` | One order with its panels, devices and fields |
| POST | `/api/orders/{order_no}/panels` | Add a panel |
| POST | `/api/orders/{order_no}/panels/{number}/no-devices` | Mark a panel as having no devices |
| POST | `/api/orders/{order_no}/panels/{number}/devices` | Add a device |
| POST | `/api/orders/{order_no}/devices/{device_id}/photos` | Upload photos and read them |
| PUT | `/api/orders/{order_no}/devices/{device_id}/fields/{field_name}` | Confirm or correct a field |
| POST | `/api/orders/{order_no}/devices/{device_id}/approve` / `reopen` | Approve a device / reopen it |
| GET | `/api/photos/{name}` and `/api/photos/{name}/crop` | A stored photo / the region a value was read from |

Errors share one shape (`error` code, `message`, optional `details`); unexpected errors never show internals.

## Running the backend tests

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

A smoke test runs the real PaddleOCR on one photo of your own (it stays in the git-ignored `data/` folder):

```bash
cd backend && OCR_SAMPLE_PHOTO=../data/raw/circuit_breaker/<photo>.jpeg uv run pytest -s tests/integration/test_paddle_ocr_smoke.py
```

## Running the OCR experiments

Needs [uv](https://docs.astral.sh/uv/). Photos and labels go under `data/`, which is git-ignored.

```bash
cd experiments/paddle && uv run python run_ocr.py
cd ../easyocr && uv run python run_ocr.py
cd ../evaluation && uv run pytest && uv run python evaluate.py
```

## Development

- `main` always works. New work is done on `feature/*` branches and merged with a merge commit.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).
- Versions are tagged and listed in [CHANGELOG.md](CHANGELOG.md).

## Use of AI

I used an AI assistant (Claude) throughout this project: to discuss design options, review my reasoning,
draft code and tests, and look things up in library source code. I made the decisions, ran and checked
every step myself, and can explain each part of the code. Measurements in this README (OCR accuracy,
image and model sizes) are from runs on my own machine.
