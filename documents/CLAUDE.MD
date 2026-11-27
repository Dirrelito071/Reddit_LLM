# Developer notes

This repository contains the Bluesky Digest web application. The project and GHCR image retain the historical `Reddit_LLM` / `reddit-llm` names for compatibility.

## Application overview

- `news-server2.py` serves the web interface and API, and coordinates collection and summarization.
- `main.py` searches public Bluesky posts for configured topics, ranks candidates by engagement and age, and fetches discussion replies.
- `llm_processor.py` sends post and reply content to the configured OpenAI-compatible local LLM endpoint.
- `db.py` stores collected posts, summaries, and persistent settings in SQLite.
- `news-digest.html` contains the browser UI.
- `config.py` contains topic definitions and runtime defaults.

## Runtime and image

- Python base image: `python:3.11-slim`.
- Python packages are pinned in `requirements.txt` and installed by the `Dockerfile`.
- The server listens on port `8000` inside the container.
- Runtime configuration includes `OLLAMA_URL` and `MODEL`.
- The SQLite database is mounted from persistent host storage. `.dockerignore` excludes SQLite database files from image builds.

## Build and deployment

Pushing to `main` starts `.github/workflows/docker-publish.yml`, which builds and publishes `ghcr.io/dirrelito071/reddit-llm:latest`. After the workflow succeeds, `./deploy_new.sh` pulls the image and restarts the configured Compose service.

Server-specific deployment values belong in the local `.deploy.env` file. It is ignored by Git. Start from `.deploy.env.example` when setting up another checkout. Never commit credentials, access tokens, private keys, personal machine paths, server addresses, or private network addresses.

See [DEPLOYMENT.md](DEPLOYMENT.md) for the deployment procedure and [QUICKSTART.md](QUICKSTART.md) for common development commands.
