# Architecture

How the system is put together, how a photo becomes an approved value in the customer's report, and why it
is built this way. For the reading rules see [reading-and-review.md](reading-and-review.md), for security
[security.md](security.md), for the screens from a user's side [user-guide.md](user-guide.md).

## Containers

```mermaid
flowchart LR
    phone["Phone or computer<br/>(browser)"]
    subgraph compose["docker compose (reachable only from localhost)"]
        frontend["frontend<br/>nginx: screens + /api proxy<br/>security headers, rate limit"]
        backend["backend<br/>FastAPI API"]
        worker["worker<br/>reading queue, PaddleOCR"]
        db[("db<br/>PostgreSQL 18")]
        migrate["migrate<br/>Alembic, runs once"]
        photos[("photos volume")]
    end
    llm["Vision LLM<br/>Ollama on the host<br/>(optional)"]

    phone -- "HTTPS in production<br/>:8080 here" --> frontend
    frontend -- "/api" --> backend
    backend --> db
    worker --> db
    backend --> photos
    worker --> photos
    worker -- "crops of uncertain fields only" --> llm
    migrate --> db
```

- **One origin.** The browser only talks to nginx. nginx serves the built screens and passes `/api` to the
  backend, so the API needs no CORS and one Content-Security-Policy covers everything.
- **API and worker are one image, two processes.** The API never waits for OCR: an upload is checked, cleaned,
  stored and queued, and the answer comes at once (`202`). The worker reads queued photos one by one. More
  workers can run side by side (`make workers N=2`).
- **No extra infrastructure.** The queue is a PostgreSQL table read with `SELECT ... FOR UPDATE SKIP LOCKED`;
  photos are files on a volume. A message broker or object storage can replace them behind their ports.

## Hexagonal layers

```mermaid
flowchart TB
    subgraph inbound["Inbound adapters"]
        api["FastAPI routes<br/>schemas, error mapping"]
        workerproc["worker.py"]
    end
    subgraph core["Core (no framework, database or OCR imports)"]
        usecases["Use cases<br/>orders, photos, reading, second opinion,<br/>review, report, history, search"]
        domain["Domain<br/>order, panel, device, field rules,<br/>formats, report layout, warnings, history"]
        ports["Ports<br/>OrderRepository, ReadingQueue, PhotoStorage,<br/>OcrReader, VisionReader, ReportWriter, Authenticator"]
    end
    subgraph outbound["Outbound adapters"]
        pg["PostgreSQL<br/>repository, queue"]
        disk["Photo storage<br/>Pillow"]
        ocr["PaddleOCR<br/>field extraction"]
        vision["Pydantic AI<br/>Ollama / OpenRouter"]
        writers["Excel (openpyxl)<br/>PDF (reportlab)"]
        auth["Demo sign-in"]
    end
    api --> usecases
    workerproc --> usecases
    usecases --> domain
    usecases --> ports
    pg -.implements.-> ports
    disk -.implements.-> ports
    ocr -.implements.-> ports
    vision -.implements.-> ports
    writers -.implements.-> ports
    auth -.implements.-> ports
```

The parts most likely to change, the OCR engine, the LLM provider, the sign-in and the report format, each sit
behind a port. `app/main.py` is the only place that picks the real implementations. A test in
`tests/architecture` fails the build if anything in `app/core` imports a framework, a database driver or an
adapter.

## From photo to report

```mermaid
sequenceDiagram
    actor QC as Quality control
    participant UI as Screens
    participant API
    participant DB as PostgreSQL
    participant W as Worker
    participant LLM as Vision LLM

    QC->>UI: take photos of a breaker's labels
    UI->>API: POST photos (If-Match: version)
    API->>API: check type and size, turn upright,<br/>re-encode (drops EXIF and GPS), store
    API->>DB: photos "pending" + history line, one transaction
    API-->>UI: 202 + order (new ETag)
    loop every 2 s while photos are read
        UI->>API: GET order
    end
    W->>DB: take next photo (SKIP LOCKED)
    W->>W: PaddleOCR, field extraction rules
    W->>DB: readings, field decisions, history line
    W->>LLM: crop of each field still in doubt
    LLM-->>W: one value as JSON
    W->>DB: LLM readings, decisions again
    QC->>UI: compare crops, decide each open field
    UI->>API: PUT field (If-Match)
    QC->>UI: approve the breaker
    UI->>API: POST approve (refused while a field is open)
    QC->>UI: Report → PDF / Excel
    UI->>API: GET report.pdf
    API-->>UI: the customer's PL list (never cached)
```

## Data model

```mermaid
erDiagram
    ORDERS ||--o{ PANELS : has
    PANELS ||--o{ DEVICES : holds
    DEVICES ||--o{ PHOTOS : "has"
    DEVICES ||--o{ FIELDS : "has one per spec field"
    ORDERS ||--o{ HISTORY : "who did what"
    PHOTOS ||--o| READING_JOBS : "queued as"

    ORDERS {
        string order_no PK "10 digits"
        int version "optimistic locking"
        string last_changed_by
    }
    PANELS {
        string order_no FK
        int number
        bool no_devices
    }
    DEVICES {
        uuid id PK
        string device_type
        int position
        string status "draft or approved"
        string approved_by
    }
    PHOTOS {
        uuid id PK
        string stored_name
        string status "pending, read or failed"
    }
    FIELDS {
        string name
        string value
        string status "ready, needs_review, confirmed"
        jsonb readings "OCR and LLM, with crop boxes"
    }
    HISTORY {
        bigint id PK
        string user_name
        string action
        uuid device_id "kept after removal"
        string detail
    }
```

- An **order is saved as a whole** in one transaction, with its version raised by one. The repository refuses
  a save whose version is not the one in the database (another person saved first).
- **Readings are a JSONB list** on their field: they are shown, never searched. Field values, the things people
  search for (ID, MLFB, yellow label), are ordinary indexed columns.
- **History** is written in the same transaction as the change it describes and is never changed; it goes
  only with its order (`ON DELETE CASCADE`), and the deletion of an order is written to the log.
  It has no foreign key to devices, so a removed breaker's history stays.

## Working together on one order

Every answer about an order carries its version as an `ETag`; every change must send it back in `If-Match`.
A change made on an outdated screen is refused with `412` and names who changed the order and when, so nobody
approves 1000 A while someone else has just corrected it to 1250 A. A change without `If-Match` gets `428`.
The worker uses the same versions: when a person saved in between, it loads the order again and re-applies its
readings, so neither side's work is lost.

## Deployment

| Service | Image | Port | Notes |
|---|---|---|---|
| `frontend` | `frontend/Dockerfile` (Node build → nginx unprivileged) | `127.0.0.1:8080` | screens, `/api` proxy, CSP and other headers, 30 req/s per address |
| `backend` | `backend/Dockerfile` (`linux/amd64`, OCR models baked in) | `127.0.0.1:8000` | API, also reachable directly for `/docs` |
| `worker` | same image, `python -m app.worker` | none | reads a test image at start, so a broken OCR stops it at once |
| `migrate` | same image, `alembic upgrade head` | none | runs once before the API and worker start |
| `db` | `postgres:18` | `127.0.0.1:5432` | data in the `pgdata` volume; the port is for local development (`make dev-api`) |

All ports are bound to localhost. In production a TLS-terminating proxy (or the company's ingress) sits in
front of `frontend`; nothing else needs to be reachable.
