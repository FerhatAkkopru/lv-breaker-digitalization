# Security

What protects the data and the system, checked against the [OWASP Top 10:2025](https://owasp.org/Top10/2025/),
and what is deliberately left for later. The data is a customer's device data and photos taken inside a
factory, so confidentiality and correctness matter more than anything else.

## In place

| Risk (OWASP Top 10:2025) | What the system does |
|---|---|
| **A01 Broken access control** | Every API call except `/api/health` needs a signed-in user; every change is signed with that name and written to the history. Changes need the order's current version (`If-Match`), so an outdated screen cannot overwrite newer work (`412`, `428` without it). Approved breakers are read-only until reopened. |
| **A02 Security misconfiguration** | All ports bound to localhost. Containers run as unprivileged users. nginx hides its version. No secrets in the repository: `.env` is git-ignored, `.env.example` has placeholders; `docker compose config` is only ever run with `--quiet`. |
| **A03 Software supply chain failures** | Dependencies pinned in `uv.lock` and `package-lock.json`, installed exactly as locked (`uv sync --locked`, `npm ci`). `make audit` runs `pip-audit` and `npm audit` (no known vulnerabilities at the time of writing). OCR models are downloaded at build time and baked into the image, so a running container fetches nothing. |
| **A04 Cryptographic failures** | No secrets are stored by the app. The LLM API key (only for cloud models) is read from the environment by the provider, never kept in settings or logged. TLS is expected from the proxy in front of nginx in production. |
| **A05 Injection** | SQL only through SQLAlchemy Core with bound parameters; the device search escapes `%` and `_`, so text is searched as it is. Every Excel cell is written as text, so a value starting with `=`, `+`, `-` or `@` can never run as a formula (formula injection; tested). Text on a label sent to the LLM is treated as data, the model has no tools, and its answer goes through the same format rules as OCR text. React escapes everything it renders. |
| **A06 Insecure design** | Nothing is approved without a person; an LLM reading alone never makes a field trusted. Reports print only approved values; a report of an unfinished order says DRAFT on every page. Removing approved or busy breakers is refused, and so is deleting an order that has any; deleting an order needs its number typed in. |
| **A07 Authentication failures** | Demo sign-in only (see *Not yet* below), behind an `Authenticator` port. |
| **A08 Software and data integrity failures** | Uploads are opened with Pillow and accepted only as real JPEG/PNG within size and pixel limits; the file name and declared type are ignored. Every photo is written again from its pixels, which removes EXIF, GPS position and anything hidden in the file. Stored under random names; the photo endpoint accepts only such names (no path traversal). |
| **A09 Logging and alerting failures** | The history records who did what and when (field decisions, approvals, removals, report downloads), in the same transaction as the change, and is never edited; it goes only when its order is deleted, which is logged with who did it. Logs carry error types, not photo contents, values or keys. |
| **A10 Mishandling of exceptional conditions** | Domain errors map to clear `4xx` answers with a code; unexpected errors are logged on the server and answered with a generic `500` (`internal_error`), never a stack trace. A failing OCR marks one photo as failed with its reason; a failing LLM leaves a stored reason and never fails the reading. |

## Browser protections

Set by nginx on every answer (`frontend/security-headers.inc`):

- `Content-Security-Policy`: scripts only from the app itself, no inline scripts (the theme script is a file
  for this reason) and no `eval`; images also from `blob:` (photos fetched with the sign-in header) and `data:`
  (icons); no plugins, no framing, forms only to the app. Inline styles are allowed because the Siemens iX
  web components set them at run time.
- `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `Cross-Origin-Opener-Policy: same-origin`, and `Permissions-Policy` allowing only the camera, for this app.

The API sets `nosniff`, `DENY` and `no-referrer` itself too, and `Cache-Control: no-store` on order data and
reports, so nothing about an order stays in a browser or proxy cache. Photos (which never change) may be cached
privately for a day.

## Limits

| | |
|---|---|
| API requests | 30 per second per address, bursts of 60, then `429` (nginx) |
| Upload | 5 photos per request, 40 MB each, long side scaled down to 4000 px |
| Search | at least 3 characters, at most 100, at most 20 results |
| History | the newest 200 lines per request |

## Privacy

- Company photos and documents are never committed; `data/` is git-ignored. Tests and documents use made-up
  order, ID and serial numbers; real ID numbers are masked in screenshots.
- Photos lose their metadata (EXIF, GPS) when stored.
- The LLM gets only the crop of one field, never a whole photo, and by default runs locally (Ollama), so no
  image leaves the machine. A cloud model is a deliberate setting.

## Not yet (and how it would be done)

- **Real sign-in.** The demo sign-in trusts the name in the header from a fixed list. In the company it would
  be replaced by the company's identity provider (OpenID Connect, e.g. Entra ID) behind the same
  `Authenticator` port, with roles (quality control, admin) checked in the use cases.
- **TLS** at the proxy in front of nginx, with HSTS.
- **Encryption at rest** for the photo volume and database backups, as the company's infrastructure provides.
- **Retention.** How long photos and history are kept is the company's decision; both are on their own
  volume/table so a clean-up job can be added without touching the rest.
