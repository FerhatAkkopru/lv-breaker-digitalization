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
and 10 missed. A field skips the second check only if it matches its format, has a confidence of
at least 0.95 and needed no character fixes. The 0.95 comes from a blurred ID that PaddleOCR read
wrong with 0.92 confidence, so it will be revisited when there is more labelled data.

**Stack:** Python + FastAPI for the backend, React + TypeScript + Siemens iX for the frontend,
PostgreSQL 18 for the database, Docker Compose to run everything.

**Security:** I'm using the [OWASP Top 10:2025](https://owasp.org/Top10/2025/) as a checklist while building.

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
│   ├── app/adapters/  # empty for now
│   └── tests/         # unit tests with in-memory fakes, architecture test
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

You need Docker Desktop. For now this only starts the database.

```bash
cp .env.example .env   # change the password in .env
docker compose up -d
```

## Running the backend tests

The core is plain Python with no third-party dependencies, so it is tested without OCR, an LLM or a database.

```bash
cd backend && uv run pytest
```

`tests/architecture` fails if anything in `app/core` imports an adapter or a third-party package.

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
