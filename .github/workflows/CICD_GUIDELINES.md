# CI/CD Quick Setup

## 1. Create CI/CD SSH key (required first)

On your server:
```bash
# Run only if ~/.ssh does not exist. It is safe and will not overwrite existing contents.
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C "github-actions" -f ~/.ssh/ci_cd_key -N ""
```
This will generate two files:
```
~/.ssh/ci_cd_key      ← private key → put in GitHub Secrets
~/.ssh/ci_cd_key.pub  ← public key → keep on your server
```

## 2. Add public key to server authorized keys

Copy the content of ~/.ssh/ci_cd_key.pub and append it to the deploy user key file on server:

```bash
grep -qxF "$(cat ~/.ssh/ci_cd_key.pub)" ~/.ssh/authorized_keys || cat ~/.ssh/ci_cd_key.pub >> ~/.ssh/authorized_keys

chmod 600 ~/.ssh/authorized_keys
```

## 3. Make sure deploy user is in docker group

On server, for the deploy user:

```bash
sudo usermod -aG docker <deploy_user>
```

Then relogin so Docker commands work without `sudo`.

## 4. Create deployment directory on server

```bash
mkdir -p /home/<deploy_user>/<project_folder>
```

Create and maintain `.env` there manually:

```bash
nano /home/<deploy_user>/<project_folder>/.env
```

## 5. Configure GitHub repository variables

In GitHub: Settings -> Secrets and variables -> Actions -> Variables

- `IMAGE_NAME` = `health.bhv.iti.gr/<image_name>`
- `REGISTRY_NAME` = `health.bhv.iti.gr`
- `DEPLOY_DIR` = `/home/<deploy_user>/<project_folder>`

## 6. Configure GitHub repository secrets

In GitHub: Settings -> Secrets and variables -> Actions -> Secrets

- `SERVER_HOST`
- `SERVER_USER`
- `SERVER_SSH_KEY` (private key content from ~/.ssh/ci_cd_key)
- `REGISTRY_USER`
- `REGISTRY_PASSWORD`

## 7. Push to main or run workflow manually

The deploy workflow will:

1. Build and push image tags (`latest` and commit SHA)
2. Copy `docker-compose.yml` and `nginx/nginx.prod.conf` to server deploy directory
3. Convert `nginx/nginx.prod.conf` to `nginx.conf` on server
4. Pull and restart services with Docker Compose

## 8. Quick troubleshooting

- SSH fails: verify `SERVER_SSH_KEY`, `authorized_keys`, and file permissions.
- Docker permission denied: verify user is in `docker` group and relogin.
- Compose deploy errors: check server has `docker-compose` installed and `.env` is valid.

## 9. Best practices

- Always push two tags for every build: `latest` and commit SHA.
- Use commit SHA tags for tracking exactly what was deployed and for reliable rollbacks.
- Keep `latest` for convenience and simple default deployments.
- For stable versioned tags (for example `v1`, `v1.1`), build/push/pull them manually as release promotions.
- Avoid building unnecessary duplicate images. For `web` and `celery`, always build one image and reuse it for both services.
- Keep dependencies minimal and maintain a proper `.dockerignore` to reduce image size and build time.
- Monitor the Docker registry regularly and clean old or unused tags/images to prevent accumulation.
- Set workflow `paths` filters wisely so builds are not triggered by irrelevant file changes.
- During deploy, remove dangling images (`docker image prune -f`) to prevent accumulation of untagged images on the server.
