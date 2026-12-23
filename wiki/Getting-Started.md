# Getting Started

## Requirements

- Self-host with **Python 3.12+** or **Docker**
- Modern browser (Chrome / Edge / Firefox / Safari)
- **HTTPS** (or localhost) for push notifications and a proper “Install app” PWA

Full install steps: [README](https://github.com/ubetra-beep/ubetra#readme).

## First visit

1. Open your install URL (e.g. `http://127.0.0.1:8000` or your HTTPS domain).
2. **Create account** or **Sign in**.

![Login](images/00-login.png)

![Create account](images/01-register-wikidom.png)

Registration asks for:

- **Email** — used to sign in  
- **Username** — display name in the dynamic (a Dom/keyholder can rename a Sub later)  
- **Password**

If the server has MFA enabled (`UBETRA_MFA_REQUIRED`), you’ll enter an email one-time code next.

## After login

If setup is incomplete, you land on **Onboarding**. The short path is [How to](How-to). Otherwise you return to your last screen or the active dynamic.

Until a partner joins, you can finish app and AI settings from **Settings**, including **Advanced AI routing**, and you can switch **Dominant** / **Submissive**. See [Settings](Settings).

## Install as an app (PWA)

Use **Install app** in the header (Chrome/Edge). Prefer “Install app” / “Install page as app” over a plain home-screen shortcut if you want a real app window without the browser chrome.

Push notifications need a **secure context** (HTTPS or localhost). Plain `http://192.168…` will not allow web push.

## Android app

Settings can **Download Android app** when the server has published an APK (`mobile/dist`). The APK wraps the PWA with native FCM push and **Health Connect** for sleep/cycle. Play Protect may warn on sideload — that’s expected for a self-hosted signing key.

## Tip the developer

UBETRA is free. Tips: [ko-fi.com/ubetradev](https://ko-fi.com/ubetradev).
