# PREPARE Middleware

Django middleware for PREPARE prediction workflows. It imports and reviews PLP model submissions, stores use cases/scenarios/models, runs asynchronous evaluation and inference jobs, and exposes the web UI/API under `/middleware`.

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

## CI/CD

A GitHub Actions CI/CD pipeline exists in `.github/workflows` (`deploy.yml`). It builds and pushes the Docker image, syncs deployment files, and deploys the Compose stack on pushes to `main` or manual workflow dispatch.
