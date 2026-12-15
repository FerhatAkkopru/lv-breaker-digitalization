# Documentation

| Document | For | What it covers |
|---|---|---|
| [design-decisions.md](design-decisions.md) | reviewers, developers | every choice with its reason and measurements: scope, architecture, reading, data, screens, report, Docker |
| [architecture.md](architecture.md) | developers, reviewers | containers, hexagonal layers, the path from photo to report, data model, concurrency, deployment |
| [reading-and-review.md](reading-and-review.md) | developers, quality control | fields and formats, OCR and extraction, merging photos, when a value is trusted, the LLM's second opinion, warnings |
| [security.md](security.md) | reviewers, IT | OWASP Top 10:2025 checklist, browser protections, limits, privacy, what is left for production |
| [user-guide.md](user-guide.md) | quality control | the screens step by step, from a new order to the customer's report |
| [docker-images.md](docker-images.md) | everyone who runs the app | the ready-built images from ghcr.io: start them without building, by computer |
| [test-scenarios.md](test-scenarios.md) | everyone who tries the system | hand tests of every feature with expected results, to run before a demo or a release |

[`images/panel-labels/`](images/panel-labels/) holds made-up panel labels (the brief asks the developer to
provide one, 3.1) to try **Read from photo** without company photos: one order with three panels, a fourth
panel photographed sideways and a panel of another order. `images/sample-panel-label.jpg` is the single
example. They are drawn by `experiments/samples/make_panel_label.py`.

Start with the [README](../README.md) for how to run the app; the diagrams here are
Mermaid, which GitHub draws in place.
