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

**Stack:** Python + FastAPI for the backend, React + TypeScript + Siemens iX for the frontend,
PostgreSQL 18 for the database, Docker Compose to run everything.

**Security:** I'm using the [OWASP Top 10:2025](https://owasp.org/Top10/2025/) as a checklist while building.

**Data privacy:** Company photos and documents are never committed to this repository.

## What's in the repository now

```
.
├── backend/app/
│   ├── core/          # domain, ports, use_cases (empty for now)
│   └── adapters/      # inbound/api, outbound/ocr, llm, persistence, storage, reports, auth (empty for now)
├── docs/
├── experiments/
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


- Versions are tagged and listed in [CHANGELOG.md](CHANGELOG.md).