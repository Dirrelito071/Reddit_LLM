# Build and deploy

This project publishes a Docker image to GitHub Container Registry (GHCR), then the server pulls that image. The server does not build the application from source.

## Deployment at a glance

1. Make and commit the intended code changes on `main`.
2. Push `main` to GitHub. The `Build and Publish` workflow runs automatically.
3. Wait for the workflow to succeed. It builds and publishes `ghcr.io/dirrelito071/reddit-llm:latest` for the server's x86_64 architecture.
4. Run `./deploy_new.sh` from the project folder. It connects to the server, pulls `latest`, and recreates the `reddit-news-server` Compose service.
5. Check the status and logs printed by the deploy script, then open the app.

Pushing source and deploying the server are separate steps. A successful GitHub Actions run confirms the image was published; it does not restart the server.

## Prerequisites

On the development Mac:

- Git access to [the GitHub repository](https://github.com/Dirrelito071/Reddit_LLM).
- Docker Desktop installed and running only if building/testing an image locally. The normal publish workflow builds on GitHub, so Docker Desktop is not needed to publish.
- SSH access configured for the deployment script, with permission to run Docker Compose.
- The repository's `deploy_new.sh` executable.
- A local `.deploy.env` file for server-specific deployment settings. This file is ignored by Git.

On the server:

- Docker and the Docker Compose plugin.
- The Compose project at the path configured for deployment on the server.
- Access to the GHCR package `ghcr.io/dirrelito071/reddit-llm`.
- The local Ollama service reachable at the configured `OLLAMA_URL`.

### Local deployment settings

The deployment and log scripts read their private server settings from `.deploy.env`, which is intentionally excluded from Git. It is already present in this checkout. For a fresh checkout, create it from the safe template and fill in the values for your server:

```bash
cp .deploy.env.example .deploy.env
chmod 600 .deploy.env
```

The file contains the SSH target, server Compose project directory, remote Docker command, and Compose service name. It must not contain GitHub tokens or passwords. Keep the filled-in file local; do not commit it.

## Normal workflow: publish with GitHub Actions

From the project directory:

```bash
cd /path/to/Reddit_LLM
git status --short --branch
```

Review the output and make sure the changes you intend to publish are committed. Then push `main`:

```bash
git push origin main
```

This repository's [`.github/workflows/docker-publish.yml`](../.github/workflows/docker-publish.yml) runs on every push to `main`. It uses GitHub's built-in `GITHUB_TOKEN` with `packages: write` permission, builds the Dockerfile on an Ubuntu x86_64 runner, and pushes the `latest` tag. No personal access token is needed for this automated build.

Open the repository's **Actions** tab and wait for **Build and Publish** to finish successfully. If it fails, read the failing step and fix that before deploying. Once successful, deploy the published image:

```bash
./deploy_new.sh
```

The script reads the SSH target, server directory, Docker command, and service name from `.deploy.env`. It uses the Compose file in that server directory, pulls the service image, and runs `docker compose up -d` for that service. It then prints service status and the latest 10 log lines. It does not build the image on the server.

## GHCR token: manual image login or push

The normal GitHub Actions workflow does not need your personal token. A token is needed only when manually logging in to GHCR from Docker, for example to push a locally built image or to pull a private image from a machine that is not already authenticated.

Create a GitHub **personal access token (classic)** while signed into the account that can publish to the package. Give it:

- `write:packages` to push images (`read:packages` is also needed to pull private packages).
- `delete:packages` only if you specifically need to delete package versions; it is not needed for routine deployment.

Treat the token like a password. Do not paste it into chat, commit it, put it in a Compose file, or save it in shell history. For interactive login, Docker prompts for the token:

```bash
docker login ghcr.io -u Dirrelito071
```

At the password prompt, paste the token. Use `docker logout ghcr.io` when you want to remove the saved Docker credentials. If the GHCR package is public, the server can pull it without a token; private package pulls require server-side `docker login` once, using a token with `read:packages`.

## Optional: build and push manually from the Mac

Prefer the Actions workflow above, which builds for the server architecture. For a manual build, start Docker Desktop and verify Docker is ready:

```bash
docker info
```

Log in to GHCR as described above, then build specifically for Linux x86_64 and push the exact production tag:

```bash
docker buildx build \
  --platform linux/amd64 \
  --tag ghcr.io/dirrelito071/reddit-llm:latest \
  --push \
  .
```

The build context is the repository root (`.`). The [`.dockerignore`](../.dockerignore) excludes SQLite database files, including `reddit_posts.db`, so local database content is not copied into the image. After a successful push, run `./deploy_new.sh` to make the server pull and start it.

To build without pushing, omit `--push` and use a local-only tag, for example `reddit-llm:dev`. A local build alone does not update GHCR or the server.

## Runtime configuration and persistent data

The Compose file is on the server, not in this repository. Its `reddit-news-server` service is expected to use:

- Image: `ghcr.io/dirrelito071/reddit-llm:latest`
- Container name: `reddit-news-server`
- Port: bind the host's private Tailscale address to container port `8000` (as configured in the server Compose file)
- `OLLAMA_URL`: normally `http://host.docker.internal:11434/v1/chat/completions`
- `MODEL`: currently `qwen3-8b`
- Persistent database mount: `${FOLDER_FOR_DATA}/reddit-llm/reddit_posts.db:/app/reddit_posts.db`
- Persistent application data mount: `${FOLDER_FOR_DATA}/reddit-llm:/app/data/reddit-llm`

Keep the database in the host volume. The database is deliberately excluded from the Docker image, so rebuilding or publishing an image does not carry local DB contents to the server. When changing server environment variables or volume paths, edit and verify the Compose file on the server; those settings do not come from this repository's Dockerfile.

## Verify deployment and inspect logs

The deploy script prints Compose status and recent logs. Later, use `./logs.sh` to read the last 300 lines. To follow logs live, use an SSH session to the configured target and run Docker logs for the configured service.

The app is available through the private address and port configured in the server's Compose file.

## Troubleshooting

**GitHub Actions did not run:** confirm the commit was pushed to `main` in the `Dirrelito071/Reddit_LLM` repository.

**GHCR push is denied:** check the workflow's `packages: write` permission and package ownership. For a manual push, ensure the token has `write:packages` and belongs to an account allowed to publish this package.

**Server pull is denied:** if the package is private, log in to GHCR on the server with a token having `read:packages`. Do not put the token in the Compose file or this repository.

**Deploy script cannot connect:** check that SSH works with the target in `.deploy.env` and that the server is online. The script assumes the configured remote paths exist.

**Container starts but the digest fails:** inspect container logs and check that Ollama is running and reachable at the Compose `OLLAMA_URL`, and that the configured model is installed in Ollama.

## What this deployment changes

`deploy_new.sh` operates only on the `reddit-news-server` Compose service. It does not stop the other Compose services and does not delete the persistent database volume.
