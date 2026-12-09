# Changelog

All notable changes to this project are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/), versioning follows [SemVer](https://semver.org/).

## [Unreleased]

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
