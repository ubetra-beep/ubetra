# UBETRA

**Version:** `1.20` (beta)

Self-hosted private planner for consensual adult relationship dynamics. Runs as a Progressive Web App (PWA) on your own hardware — **not** a hosted SaaS.

**User guide (features & workflows with screenshots):** [Wiki](https://github.com/ubetra-beep/ubetra/wiki) · source also in [`wiki/`](wiki/) in this repo. Start with [How to](https://github.com/ubetra-beep/ubetra/wiki/How-to), [Settings](https://github.com/ubetra-beep/ubetra/wiki/Settings), and the optional [Marbles](https://github.com/ubetra-beep/ubetra/wiki/Marbles) game.

UBETRA is free. There is no paid tier and no cloud account for the app itself. If you want to tip the developer:

**[Buy me a coffee on Ko-fi](https://ko-fi.com/ubetradev)**

---

## Who this is for

People who want to **self-host** a private couple/dynamic planner (tracking, chat, tasks, optional AI assist) on a home server, NAS, or VPS they control.

You bring your own domain/HTTPS (recommended for notifications and PWA install) and optional LLM API keys.

---

## Requirements

- **Python 3.12+** (native install), **or** Docker / Docker Compose
- A modern browser (Chrome/Edge/Firefox/Safari)
- HTTPS in production for push notifications and a proper PWA install (localhost is fine for local testing)

---

## Quick start (native — no Docker)

```bash
git clone https://github.com/ubetra-beep/ubetra.git
cd ubetra
cp .env.example .env
# edit .env — at least set UBETRA_SECRET_KEY

python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.lock
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**

### Windows helpers

After the venv exists once:

- `run.bat` — localhost only  
- `run.ps1` — LAN-reachable (`0.0.0.0:8000`) for phones on the same Wi‑Fi  

---

## Quick start (Docker)

### Build from this repo

```bash
git clone https://github.com/ubetra-beep/ubetra.git
cd ubetra
cp .env.example .env
# edit .env — set UBETRA_SECRET_KEY (and optional AI / SMTP vars)

docker compose up -d --build
```

App: **http://127.0.0.1:8000**  
Data persists in the `ubetra-data` Docker volume.

Optional: set `UBETRA_HOST_PORT=18000` in the environment (or a local `docker-compose.override.yml`) if port 8000 is already taken.

### Pull a published image (when available)

After the GHCR publish workflow is enabled:

```bash
export UBETRA_IMAGE=ghcr.io/ubetra-beep/ubetra:0.75
docker compose up -d
```

Until then, use **build from this repo** above. The workflow file lives at [`docs/docker-publish.yml`](docs/docker-publish.yml) — copy it to `.github/workflows/` once the GitHub CLI token has the `workflow` scope.

---

## Configuration

Copy `.env.example` → `.env`. Important variables:

| Variable | Purpose |
|----------|---------|
| `UBETRA_SECRET_KEY` | Session signing — **change this** |
| `UBETRA_PUBLIC_APP_URL` | Public HTTPS URL of your install |
| `UBETRA_GEMINI_API_KEY` | Optional server-default Gemini key |
| `UBETRA_MFA_REQUIRED` | Require email OTP (`true`/`false`) |
| `UBETRA_ALLOW_PUBLIC_REGISTER` | Open registration (`true`/`false`) |
| `UBETRA_SMTP_*` | SMTP for MFA codes |

Users can also paste their own Gemini/OpenAI keys in **Settings**. Couples can share one API key per dynamic.

### HTTPS reverse proxy

See [`deploy/caddy/ubetra.Caddyfile.snippet`](deploy/caddy/ubetra.Caddyfile.snippet) for a minimal Caddy example. Nginx/Traefik work the same way: proxy to port `8000`.

Push notifications and “Install app” need a **secure context** (HTTPS or localhost). Plain `http://192.168…` will not allow web push.

---

## Project layout

```
ubetra/
  backend/app/     FastAPI API + SQLite
  backend/seed/    Catalog seed data
  frontend/        Static PWA (HTML/CSS/JS — no build step)
  wiki/            In-repo copy of the user guide, screenshots, and process flows
  deploy/caddy/    Example reverse-proxy snippet
  VERSION          Current semver
```

---

## Status

This is a **beta**. The current version is `1.19`. Features and APIs may change before a declared `1.0.0`.

Until a partner joins, the person setting up a dynamic can edit app and AI settings and switch Dominant / Submissive. After pairing, the keyholder can allow or restrict the submissive’s settings access. **Marbles** is an optional Playtime game and stays off until **Game on**.

---

## License

UBETRA is licensed under the [GNU General Public License v3.0](LICENSE) (GPL-3.0-only). You can run, study, change, and share it, including for your own self-hosted server. Changes you distribute must stay under GPL-3.0.

This is not a hosted service. Do not expect the maintainer to run a public multi-tenant cloud for you.

Tips welcome: **[ko-fi.com/ubetradev](https://ko-fi.com/ubetradev)**
