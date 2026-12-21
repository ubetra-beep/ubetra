# RedGIFs collector sidecar

Internal FastAPI service used by the UBETRA Media library plugin.

- Downloads RedGIFs only (yt-dlp) into `/vault/redgifs/<creator>/`
- Writes `.info.json` tag sidecars
- Requires `COLLECTOR_TOKEN` on every API call except `/api/health`
- Does not store AI keys; UBETRA may forward the configured key per request
- Start with `docker compose --profile media up -d`

See [`../media/README.md`](../media/README.md).
