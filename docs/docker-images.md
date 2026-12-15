# Running the ready-built images

Every version of the app is published as two Docker images on the GitHub Container Registry, built in GitHub
Actions from this repository only (so they hold no company photos and no passwords):

- `ghcr.io/ferhatakkopru/lv-backend`: the API and the reading worker, with the OCR models inside
- `ghcr.io/ferhatakkopru/lv-frontend`: the screens behind nginx

Each is tagged with its version (`v0.14.0`, ...) and `latest`. They are public: their pages are
[lv-backend](https://github.com/FerhatAkkopru/lv-breaker-digitalization/pkgs/container/lv-backend) and
[lv-frontend](https://github.com/FerhatAkkopru/lv-breaker-digitalization/pkgs/container/lv-frontend), and the
repository page lists them under *Packages*. Nothing has to be downloaded by hand: the command below names
them, and Docker pulls them from ghcr.io by itself, with no sign-in. Running them skips the build of
[Getting started](../README.md#getting-started); everything else is the same.

## Before the first start

| Computer | What to do |
|---|---|
| Windows (Intel or AMD) | Nothing |
| Mac with Apple silicon (M1, M2, ...) | Docker Desktop → Settings → General: turn on *Use Rosetta for x86_64/amd64 emulation on Apple Silicon* |
| Mac with Intel | Nothing |
| Linux (x86_64) | `mkdir -p data/photos && sudo chown 10001:10001 data/photos` inside the folder below, so the containers can write photos |

## Start

The compose files come with the code, so get it first: `git clone` the repository, or download the ZIP of the
[latest release](https://github.com/FerhatAkkopru/lv-breaker-digitalization/releases/latest) (*Source code (zip)*)
and unzip it. Then, in a terminal inside that folder:

```bash
# macOS and Linux
cp .env.example .env
docker compose -f docker-compose.yml -f docker-compose.release.yml up -d --no-build
```

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
docker compose -f docker-compose.yml -f docker-compose.release.yml up -d --no-build
```

With `make`, `make up-release` runs the same. The first start downloads the images (a few minutes). Then open
http://localhost:8080 and sign in as `ali`. `docker compose down` stops it; the data stays for the next start.

`docker-compose.release.yml` only swaps the images that `docker-compose.yml` would build for the published
ones; ports, settings and volumes are the same. It uses `latest`; for one version:
`LV_VERSION=v0.14.0 make up-release` (or set `LV_VERSION` before the `docker compose` command).

## Platforms

The frontend image is published for `linux/amd64` and `linux/arm64`. The backend image is `linux/amd64` only:
PaddlePaddle, the engine under PaddleOCR, has no Linux package for arm64, and containers are always Linux, even
on Windows and macOS. A Mac with Apple silicon therefore runs the backend under Rosetta, which reads photos
several times slower (a panel label: about 10 s instead of 3.5 s natively, measured on an M-series Mac). The
compose file asks for the right platform by itself; to pull the backend by hand on such a Mac, add
`--platform linux/amd64`:

```bash
docker pull --platform linux/amd64 ghcr.io/ferhatakkopru/lv-backend:latest
```
