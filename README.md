# FedMORE

**Model Orchestration, Review & Execution in Federated Health Data Networks.**

FedMORE is a Django service for OHDSI Patient Level Prediction (PLP) workflows, developed within the PREPARE Rehab project. It imports and reviews PLP model submissions, stores use cases/scenarios/models, runs asynchronous evaluation and inference jobs, and exposes the web UI/API under `/fedmore`.

The Django project package is `FedMORE/` (settings, URLs, WSGI/ASGI, Celery app).

## Tech Stack

- Backend: Python 3.11, Django 4.2, Django REST Framework, Celery, Redis, PostgreSQL, Gunicorn
- Frontend: Django templates, Bootstrap 5.3.8, static CSS/JS, Plotly
- DevOps: Docker, Docker Compose, Traefik, Nginx, GitHub Actions, HADES/R container

## Local Development

Create an environment file first:

```sh
cp .env.example .env
```

Fill in the required credentials in `.env`. The stack joins the external `traefik_net` network, so a Traefik instance must be running locally (see the BHVResearchGroup/Traefik-Host repository). Then run:

```sh
make dev-build
make dev-up
make dev-migrate
make dev-collectstatic
```

Open `http://localhost:8080/fedmore/`.

Useful dev commands:

```sh
make dev-logs-web
make dev-logs-celery
make dev-down
```

## Production Docker

Build and serve the production Compose stack locally:

```sh
make prod-build
make prod-up
make prod-migrate
make prod-collectstatic
```

Stop it with:

```sh
make prod-down
```

Production images are controlled by `.env` values such as `APP_VERSION` and `DOCKER_REGISTRY_TAG`.

## Docker Compose & Traefik

- `docker-compose.dev.yml` is the local development stack (`make dev-*`), with the source folder mounted for live reload.
- `docker-compose.prod.yml` builds and runs production images outside the CI/CD flow (`make prod-*`).
- `docker-compose.yml` is the deployment stack used by the GitHub Actions pipeline. It pulls prebuilt images from the registry.
- `docker-compose.traefik.yml` is the Traefik routing overlay used with all three stacks. It routes `/fedmore/static` and `/fedmore/media` to nginx and everything else under `/fedmore` to Django. Traefik strips the prefix and Django adds it back to the URLs it builds (`FORCE_SCRIPT_NAME`).

Containers, volumes and the network are named after `APP_PREFIX` (`fedmore_web`, `fedmore_celery_worker`, `fedmore_hades`, `fedmore_pgdata`, …). `APP_PREFIX` is also the URL path, and `URL_PREFIX` must match it (`/fedmore`).

## Branding & Theme

- Brand source assets: `static/images/FedMORE-brand/`
- Web assets used by the templates: `static/images/fedmore-logo.png`, `static/images/fedmore-icon.png`, `static/images/favicon.ico`
- Bootstrap theme: `static/bootstrap-5.3.8/scss/bootstrap-fedmore.scss` compiles to `static/bootstrap-5.3.8/dist/css/bootstrap-fedmore(.min).css`. Rebuild steps are in the SCSS file header.
- Brand CSS tokens (`--fm-navy`, `--fm-purple`, `--fm-sky`, …) and the tricolor stripe utilities live in `static/css/base-ui.css`.

| Role | Color | Bootstrap |
|------|-------|-----------|
| Purple | `#6a3f8a` | `primary` |
| Navy | `#1f2559` | `secondary` |
| Sky | `#74cef4` | `info` |
| Mist (background) | `#f5f5fa` | `light` |

## CI/CD

A GitHub Actions CI/CD pipeline exists in `.github/workflows` (`deploy.yml`). It builds and pushes the Docker image, syncs deployment files, and deploys the Compose stack on pushes to `main` or manual workflow dispatch.
