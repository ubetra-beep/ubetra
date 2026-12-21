# Media library and RedGIFs collector

Optional Playtime feature. Off until you turn on **Media library** in Application features.

## What you get

- Library files live in `vault/redgifs/<creator>/` with a `.info.json` sidecar per video.
- Search and filter by tag/niche, creator, and text. Instructor reads the same tag index.
- Collect from RedGIFs with the optional sidecar (creator, URL, or tag/niche).
- When a dynamic is paired, the submissive sees a short preview (about 1.5 seconds) until the keyholder grants full playback. Unpaired setup keeps full access.

AI search and niche suggestions use the AI key already saved in UBETRA Settings. There is no separate collector key.

## Default install (one container)

```bash
docker compose up -d
```

This starts only `ubetra`. Collection stays off.

## Enable the collector sidecar

1. Set a vault path and a shared token in `.env`:

```bash
UBETRA_VAULT_HOST=/path/to/vault
UBETRA_REDGIFS_HOST=/path/to/vault/redgifs
UBETRA_COLLECTOR_URL=http://media-collector:7070
UBETRA_COLLECTOR_TOKEN=replace-with-a-long-random-string
```

2. Start the optional profile:

```bash
docker compose --profile media up -d --build
```

The sidecar listens on port 7070 **inside** the Compose network only. Do not publish that port. UBETRA authenticates users, then proxies collector calls with `UBETRA_COLLECTOR_TOKEN`.

VPN is optional. Put the host behind your own VPN if you want; the plugin does not require Gluetun, Jackett, Deluge, or Suwayomi.

## Playback grant

The keyholder can grant or revoke full video playback from the Media library page. The backend enforces the limit: a restricted submissive cannot fetch the full file.

## Path safety

Creator and file names cannot contain `/`, `\\`, or `..`. Requests that try to leave `vault/redgifs/` are rejected.
