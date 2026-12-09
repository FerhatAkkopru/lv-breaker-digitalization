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

**Architecture:** Hexagonal (ports & adapters). The business rules will live in `core`
and won't depend on the framework, the database or the OCR engine.
The OCR engine, the LLM provider and the login method are the parts most likely to change,
so each of them will sit behind an interface.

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

**Stack:** Python + FastAPI for the backend, React + TypeScript + Siemens iX for the frontend,
PostgreSQL 18 for the database, Docker Compose to run everything.

**Security:** I'm using the [OWASP Top 10:2025](https://owasp.org/Top10/2025/) as a checklist while building.

**Database:** Orders, panels, devices and field values are regular tables, so the search criteria
in the brief (order, panel, device type, serial number) are indexed columns. The machine readings behind
each field are only shown, never searched, so they are a JSONB list on the field row. An order is saved
as a whole in one transaction. Each order has a version number: if two people edit the same order,
the second save is refused instead of silently overwriting the first (optimistic locking).

**Photos:** An upload is accepted only if Pillow can open it as a JPEG or PNG within the size and
pixel limits; the file name and declared type are ignored. The photo is turned upright using its EXIF
orientation and written again as a new JPEG from its pixels, which removes GPS position, camera details
and anything hidden in the file. It is stored on disk under a random name, and OCR reads this stored copy.

**Data privacy:** Company photos and documents are never committed to this repository.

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
│   │   ├── ports/     # interfaces for OCR, vision LLM, photo storage, order repository
│   │   └── use_cases/ # create order, add panel/device, read photos, confirm, approve
│   ├── app/adapters/outbound/persistence/  # PostgreSQL tables and order repository
│   ├── app/adapters/outbound/storage/      # photo checks, cleaning and storage on disk
│   ├── app/adapters/outbound/ocr/          # PaddleOCR, field extraction rules, crops for the LLM
│   ├── migrations/    # Alembic migrations
│   └── tests/         # unit tests with in-memory fakes, architecture test,
│                      # integration tests against PostgreSQL
├── docs/
├── experiments/       # OCR engine comparison, not used by the app
│   ├── paddle/        # runs PaddleOCR on a folder of photos
│   ├── easyocr/       # same for EasyOCR (separate env, both ship OpenCV)
│   └── evaluation/    # field extraction rules, tests, scoring against hand-written labels
├── docker-compose.yml # PostgreSQL 18, reachable only from localhost
├── .env.example
└── CHANGELOG.md
```

## Running locally

You need Docker Desktop and [uv](https://docs.astral.sh/uv/). For now this starts the database and creates its tables.

```bash
cp .env.example .env   # change the password in all three places
docker compose up -d
cd backend && uv run --env-file ../.env alembic upgrade head
```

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

- `main` always works. New work is done on `feature/*` branches.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).
- Versions are tagged and listed in [CHANGELOG.md](CHANGELOG.md).
