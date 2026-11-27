# Quick start

## Make a change and deploy it

From the project folder, review and commit the changes you intend to publish, then push `main`:

```bash
cd /path/to/Reddit_LLM
git status --short --branch
git add <files-to-include>
git commit -m "Describe the change"
git push origin main
```

Pushing to `main` starts the GitHub Actions **Build and Publish** workflow. Wait for it to succeed; it publishes `ghcr.io/dirrelito071/reddit-llm:latest` for Linux x86_64. Then pull and start that image on the server:

```bash
./deploy_new.sh
```

The server needs SSH access and GHCR read access if the package is private. The normal GitHub Actions build uses its built-in token, so no personal token is needed for that step. For complete prerequisites, token setup, manual builds, server settings, and troubleshooting, see [DEPLOYMENT.md](DEPLOYMENT.md).

## Check the running app and logs

**Tailscale:** open the private address configured in the server's Compose file, on port `8000`.

```bash
bash logs.sh
```

## Run locally

Use Python 3.11, install the pinned dependencies, then start the server:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python3 news-server2.py
```

Then open [http://localhost:8000](http://localhost:8000). Make sure an OpenAI-compatible Ollama endpoint and the configured model are available. Docker builds install the same dependencies from `requirements.txt` automatically.

## Key files

| File | Purpose |
|---|---|
| `news-digest.html` | Digest interface |
| `news-server2.py` | HTTP server and collection/summarization orchestration |
| `main.py` | Bluesky search, ranking, and post collection |
| `llm_processor.py` | Local LLM requests |
| `db.py` | Database operations and persistent settings |
| `Dockerfile` | Application image definition |
| `.dockerignore` | Excludes local databases from image builds |
| `.github/workflows/docker-publish.yml` | Builds and publishes the GHCR image on pushes to `main` |
| `deploy_new.sh` | Pulls the published image and restarts the server service |
| `logs.sh` | Reads the server container logs |
