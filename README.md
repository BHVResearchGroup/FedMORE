# FedMORE

**Model Orchestration, Review & Execution in Federated Health Data Networks.**

FedMORE is a Django service for OHDSI Patient Level Prediction (PLP) workflows, developed within the PREPARE Rehab project. It imports and reviews PLP model submissions, stores use cases/scenarios/models, runs asynchronous evaluation and inference jobs, and exposes the web UI/API under `/middleware`.

The Django project package is `FedMORE/` (settings, URLs, WSGI/ASGI, Celery app).

## Tech Stack

- Backend: Python 3.11, Django 4.2, Django REST Framework, Celery, Redis, PostgreSQL, Gunicorn
- Frontend: Django templates, Bootstrap 5.3.8, static CSS/JS, Plotly
- DevOps: Docker, Docker Compose, Nginx, GitHub Actions, HADES/R container

## Local Development

Create an environment file first:

```sh
cp .env.example .env
```

Fill in the required credentials and ports in `.env`, then run:

```sh
make dev-build
make dev-up
make dev-migrate
make dev-collectstatic
```

Open `http://localhost:<ITI_SERVER_PORT>/middleware/` using the port from `.env`.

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

Production images and ports are controlled by `.env` values such as `APP_VERSION`, `DOCKER_REGISTRY_TAG`, `ITI_SERVER_PORT`, and `ITI_SERVER_PORT_SSL`.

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
